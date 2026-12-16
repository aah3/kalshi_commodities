"""
Research margin / liquidation model closer to Kalshi risk parameters.

Uses recorded ``risk_parameters`` (liq threshold, queue threshold, IM multipliers)
and Phase 3 ``liquidation_distance`` helpers. Still an approximation — not a
full exchange SPAN engine.

Cross-check (when credentials exist): compare sim IM / liq buffer notes against
live ``GET /margin/risk`` + positions. Without keys, assumptions are mocked/
documented below.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from margin.decimal_util import to_decimal
from margin.risk_checks import liquidation_distance
from recording.reader import iter_records
from research.types import RiskConfig

_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")


MARGIN_ASSUMPTIONS = (
    "IM ≈ |contracts × mark| / leverage_estimate when leverage_estimate known;",
    "else IM ≈ |notional| × (1 / implied_leverage) with implied_leverage = 1 / "
    "(queue_threshold / initial_margin_multiplier) fallback, or risk.im_rate × IM multiplier.",
    "Queue threshold default 0.91 and IM multiplier 1.3 from public risk_parameters probe.",
    "Liquidation buffer uses exchange liquidation_mark_price when present; else synthetic "
    "distance from mark using im_rate (research only).",
    "Henry Hub mark ≤ 0: margin notional uses abs(mark); liq % skipped when |mark|==0.",
    "VERIFY LIVE: two-leg offsets, exact IM formula vs /margin/risk.",
)


@dataclass(frozen=True)
class RiskParametersSnapshot:
    liquidation_margin_ratio_threshold: Decimal
    queue_entry_margin_ratio_threshold: Decimal
    initial_margin_multiplier: Decimal  # for the active ticker
    source: str


def default_risk_parameters(ticker: str = "KXWTIFUTURE") -> RiskParametersSnapshot:
    return RiskParametersSnapshot(
        liquidation_margin_ratio_threshold=_ONE,
        queue_entry_margin_ratio_threshold=Decimal("0.91"),
        initial_margin_multiplier=Decimal("1.3"),
        source="scm_default_probe",
    )


def parse_risk_parameters_payload(
    payload: dict[str, Any],
    *,
    ticker: str,
) -> RiskParametersSnapshot | None:
    if not isinstance(payload, dict):
        return None
    liq = to_decimal(payload.get("liquidation_margin_ratio_threshold"))
    queue = to_decimal(payload.get("queue_entry_margin_ratio_threshold"))
    mult_map = (
        payload.get("initial_margin_multiplier_energy")
        or payload.get("initial_margin_multiplier_full")
        or payload.get("initial_margin_multiplier")
        or {}
    )
    mult = None
    if isinstance(mult_map, dict):
        mult = to_decimal(mult_map.get(ticker))
        if mult is None and mult_map:
            # Any energy-like value
            for k, v in mult_map.items():
                if "FUTURE" in str(k).upper() or k == ticker:
                    mult = to_decimal(v)
                    break
            if mult is None:
                # first numeric
                for v in mult_map.values():
                    mult = to_decimal(v)
                    if mult is not None:
                        break
    if liq is None and queue is None and mult is None:
        return None
    base = default_risk_parameters(ticker)
    return RiskParametersSnapshot(
        liquidation_margin_ratio_threshold=liq or base.liquidation_margin_ratio_threshold,
        queue_entry_margin_ratio_threshold=queue or base.queue_entry_margin_ratio_threshold,
        initial_margin_multiplier=mult or base.initial_margin_multiplier,
        source="recorded_jsonl",
    )


def load_risk_parameters_from_data_dir(
    data_dir: str | Path,
    *,
    ticker: str,
) -> RiskParametersSnapshot | None:
    latest: dict[str, Any] | None = None
    for rec in iter_records(data_dir, record_types=["risk_parameters"], sort=True):
        payload = rec.get("payload")
        if isinstance(payload, dict):
            latest = payload
    if latest is None:
        return None
    return parse_risk_parameters_payload(latest, ticker=ticker)


def risk_config_from_snapshot(
    snap: RiskParametersSnapshot,
    *,
    base: RiskConfig | None = None,
    leverage_estimate: Decimal | None = None,
) -> RiskConfig:
    """Map risk_parameters (+ optional market leverage_estimate) into RiskConfig."""
    cfg = base or RiskConfig()
    im_rate = cfg.im_rate
    if leverage_estimate is not None and leverage_estimate > _ZERO:
        im_rate = _ONE / leverage_estimate
    else:
        # Approximate maintenance≈notional/lev; IM = MM × multiplier.
        # Without leverage, keep parametric im_rate but attach multiplier.
        im_rate = cfg.im_rate
    return RiskConfig(
        initial_margin_multiplier=snap.initial_margin_multiplier,
        queue_margin_ratio_threshold=snap.queue_entry_margin_ratio_threshold,
        max_margin_usage=cfg.max_margin_usage,
        min_liquidation_buffer_pct=cfg.min_liquidation_buffer_pct,
        im_rate=im_rate,
        liquidation_margin_ratio_threshold=snap.liquidation_margin_ratio_threshold,
        leverage_estimate=leverage_estimate,
    )


def estimate_initial_margin(
    *,
    contracts: Decimal,
    mark: Decimal | None,
    risk: RiskConfig,
) -> tuple[Decimal, str]:
    """Return (IM dollars, basis string). Uses abs(mark) for HH ≤ 0."""
    if mark is None:
        return _ZERO, "mark unknown"
    notional = abs(contracts) * abs(mark)
    if risk.leverage_estimate is not None and risk.leverage_estimate > _ZERO:
        im = notional / risk.leverage_estimate
        return im, f"notional/leverage_estimate ({notional}/{risk.leverage_estimate})"
    im = notional * risk.im_rate * risk.initial_margin_multiplier
    return im, f"notional×im_rate×IM_mult ({notional}×{risk.im_rate}×{risk.initial_margin_multiplier})"


def estimate_liquidation_price(
    *,
    position: Decimal,
    mark: Decimal,
    entry: Decimal | None,
    risk: RiskConfig,
    exchange_liq: Decimal | None = None,
) -> Decimal | None:
    if exchange_liq is not None:
        return exchange_liq
    if position == _ZERO:
        return None
    if mark == _ZERO:
        return None
    # Synthetic: distance ≈ mark × im_rate (research approximation).
    dist = abs(mark) * risk.im_rate
    if position > 0:
        return mark - dist
    return mark + dist


def liquidation_buffer_pct(
    *,
    position: Decimal,
    mark: Decimal | None,
    liquidation_price: Decimal | None,
    min_distance_pct: Decimal | None = None,
) -> tuple[Decimal | None, bool, str]:
    """
    Use Phase 3 liquidation_distance; safe when mark ≤ 0.

    Returns (pct, ok, detail).
    """
    if position == _ZERO:
        return None, True, "flat"
    if mark is None:
        return None, False, "mark missing"
    if mark == _ZERO:
        # HH edge: cannot form % of mark.
        return None, False, "mark_zero — liq % undefined (HH)"
    dist = liquidation_distance(
        mark_price=mark,
        entry_price=None,
        liquidation_price=liquidation_price,
        min_distance_pct=min_distance_pct,
    )
    return dist.distance_from_mark_pct, dist.ok, dist.detail


async def cross_check_live_margin_risk(credentials: Any, *, ticker: str) -> str:
    """
    Compare research assumptions against live GET /margin/risk + positions.

    Read-only — never places orders. Returns a multi-line note for CLI/report.
    """
    lines = [f"live margin risk cross-check ticker={ticker}"]
    try:
        from margin.client import MarginClient

        async with MarginClient(credentials=credentials) as client:
            risk = await client.get_risk()
            positions = await client.get_positions(ticker=ticker)
            risk_params = await client.get_risk_parameters()
            lines.append(
                f"  /margin/risk: account_leverage={risk.account_leverage} "
                f"total_notional={risk.total_position_notional} "
                f"total_mm={risk.total_maintenance_margin}"
            )
            matched = [p for p in positions if p.market_ticker == ticker]
            if not matched:
                # Also scan risk.positions embedded in risk summary.
                matched = [p for p in risk.positions if p.market_ticker == ticker]
            if not matched:
                lines.append(f"  positions: none open for {ticker}")
            else:
                for p in matched:
                    lines.append(
                        f"  position qty={p.position} mark={p.mark_price} "
                        f"liq={p.estimated_liquidation_price} margin_used={p.margin_used}"
                    )
                    if p.mark_price is not None and p.estimated_liquidation_price is not None:
                        qty = p.position if p.position is not None else _ONE
                        pct, ok, detail = liquidation_buffer_pct(
                            position=qty if qty != _ZERO else _ONE,
                            mark=p.mark_price,
                            liquidation_price=p.estimated_liquidation_price,
                        )
                        lines.append(f"  research liq buffer: pct={pct} ok={ok} ({detail})")
            lines.append(
                f"  risk_parameters: liq_thr={risk_params.liquidation_margin_ratio_threshold} "
                f"queue={risk_params.queue_entry_margin_ratio_threshold}"
            )
            lines.append("  note: research IM still approximates; see MARGIN_ASSUMPTIONS")
    except Exception as exc:  # noqa: BLE001 — live check is best-effort
        lines.append(f"  failed: {exc}")
        lines.append("  falling back to documented mock assumptions (MARGIN_ASSUMPTIONS)")
    return "\n".join(lines)
