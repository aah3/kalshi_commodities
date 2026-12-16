"""
Fee schedule resolution for research fills.

Source priority:
  1. Explicit CLI / FillModelConfig overrides
  2. Recorded ``fee_tiers`` JSONL (from authenticated recorder polls)
  3. Authenticated ``GET /margin/fee_tiers`` when a client is provided
  4. Parametric Energy SCM tier-0 defaults (Help Center / CFTC exhibit):
     taker 0.0080% / maker 0.0040% of notional

Account-effective tiers are **VERIFY LIVE** via fee_tiers; defaults are public schedule.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from margin.decimal_util import to_decimal
from recording.reader import iter_records

FeeSource = Literal["cli_override", "recorded_jsonl", "rest_fee_tiers", "scm_default"]

# Published Energy SCM tier-0 (strategy doc §1.6) — fractions of notional.
DEFAULT_TAKER_FEE_RATE = Decimal("0.000080")  # 0.0080%
DEFAULT_MAKER_FEE_RATE = Decimal("0.000040")  # 0.0040%


@dataclass(frozen=True)
class FeeSchedule:
    taker_fee_rate: Decimal
    maker_fee_rate: Decimal
    source: FeeSource
    detail: str = ""

    def rate_for(self, aggressiveness: str) -> Decimal:
        if aggressiveness == "maker":
            return self.maker_fee_rate
        return self.taker_fee_rate


def default_fee_schedule() -> FeeSchedule:
    return FeeSchedule(
        taker_fee_rate=DEFAULT_TAKER_FEE_RATE,
        maker_fee_rate=DEFAULT_MAKER_FEE_RATE,
        source="scm_default",
        detail="Energy SCM tier-0 public schedule (strategy doc); not account-effective",
    )


def parse_fee_tiers_payload(payload: dict[str, Any]) -> FeeSchedule | None:
    """
    Best-effort parse of ``/margin/fee_tiers`` (shape may vary).

    Accepts common patterns:
      - {taker_fee_rate, maker_fee_rate} or fee_bps fields
      - {tiers:[{tier, taker_..., maker_...}, ...]} → use lowest tier / first
      - nested fee_schedule / rates objects
    """
    if not isinstance(payload, dict):
        return None

    candidates: list[dict[str, Any]] = [payload]
    for key in ("fee_tiers", "tiers", "fee_schedule", "rates", "schedule"):
        nested = payload.get(key)
        if isinstance(nested, list) and nested and isinstance(nested[0], dict):
            candidates.append(nested[0])
        elif isinstance(nested, dict):
            candidates.append(nested)

    for block in candidates:
        taker = _extract_rate(block, ("taker_fee_rate", "taker_rate", "taker_fee", "taker"))
        maker = _extract_rate(block, ("maker_fee_rate", "maker_rate", "maker_fee", "maker"))
        if taker is None:
            taker = _bps_to_rate(block.get("taker_fee_bps") or block.get("taker_bps"))
        if maker is None:
            maker = _bps_to_rate(block.get("maker_fee_bps") or block.get("maker_bps"))
        if taker is not None and maker is not None:
            return FeeSchedule(
                taker_fee_rate=taker,
                maker_fee_rate=maker,
                source="rest_fee_tiers",
                detail=f"parsed keys from fee_tiers payload ({sorted(block.keys())[:8]})",
            )
        if taker is not None:
            return FeeSchedule(
                taker_fee_rate=taker,
                maker_fee_rate=taker / Decimal("2"),
                source="rest_fee_tiers",
                detail="taker from fee_tiers; maker≈taker/2 fallback",
            )
    return None


def load_fee_schedule_from_data_dir(data_dir: str | Path) -> FeeSchedule | None:
    """Latest recorded fee_tiers JSONL, if any."""
    latest: dict[str, Any] | None = None
    for rec in iter_records(data_dir, record_types=["fee_tiers"], sort=True):
        payload = rec.get("payload")
        if isinstance(payload, dict):
            latest = payload
    if latest is None:
        return None
    parsed = parse_fee_tiers_payload(latest)
    if parsed is None:
        return None
    return FeeSchedule(
        taker_fee_rate=parsed.taker_fee_rate,
        maker_fee_rate=parsed.maker_fee_rate,
        source="recorded_jsonl",
        detail=parsed.detail or "from recorded fee_tiers JSONL",
    )


async def load_fee_schedule_from_rest(client: Any) -> FeeSchedule | None:
    """Authenticated GET /margin/fee_tiers when credentials work."""
    try:
        from margin.market_data import get_fee_tiers

        raw = await get_fee_tiers(client)
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    return parse_fee_tiers_payload(raw)


def resolve_fee_schedule(
    *,
    data_dir: str | Path | None = None,
    taker_override: Decimal | None = None,
    maker_override: Decimal | None = None,
    recorded: FeeSchedule | None = None,
) -> FeeSchedule:
    """
    Resolve fees with documented source.

    CLI overrides win; else recorded; else SCM default.
    """
    if taker_override is not None or maker_override is not None:
        base = recorded or (load_fee_schedule_from_data_dir(data_dir) if data_dir else None) or default_fee_schedule()
        return FeeSchedule(
            taker_fee_rate=taker_override if taker_override is not None else base.taker_fee_rate,
            maker_fee_rate=maker_override if maker_override is not None else base.maker_fee_rate,
            source="cli_override",
            detail=f"override on top of {base.source}",
        )
    if recorded is not None:
        return recorded
    if data_dir is not None:
        loaded = load_fee_schedule_from_data_dir(data_dir)
        if loaded is not None:
            return loaded
    return default_fee_schedule()


def _extract_rate(block: dict[str, Any], keys: tuple[str, ...]) -> Decimal | None:
    for key in keys:
        if key not in block:
            continue
        val = to_decimal(block[key])
        if val is None:
            continue
        # If value looks like percent (e.g. 0.0080 meaning 0.0080%), leave as-is when << 1.
        # If value looks like bps integer (>= 1), convert.
        if abs(val) >= Decimal("1"):
            return val / Decimal("10000")
        return val
    return None


def _bps_to_rate(raw: Any) -> Decimal | None:
    val = to_decimal(raw)
    if val is None:
        return None
    return val / Decimal("10000")
