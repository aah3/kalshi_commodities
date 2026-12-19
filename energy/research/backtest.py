"""Daily and hourly costed backtester. Research only; never sends orders."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable

from energy.research.costs import CostModel, D
from energy.research.sleeves import (
    curve_carry_target,
    funding_target,
    hourly_momentum_target,
    is_shock,
    momentum_target,
    spread_break,
    spread_target,
)

_ZERO = Decimal("0")


@dataclass
class Bar:
    key: str
    brent: Decimal
    wti: Decimal | None = None
    curve_slope: Decimal | None = None
    funding_rate: Decimal | None = None
    funding_mark: Decimal | None = None
    hour: int | None = None


@dataclass
class BacktestResult:
    name: str
    net_pnl: Decimal = _ZERO
    gross_pnl: Decimal = _ZERO
    costs: Decimal = _ZERO
    trades: int = 0
    max_drawdown: Decimal = _ZERO
    weekend_gaps: list[dict[str, Any]] = field(default_factory=list)
    daily: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "net_pnl": str(self.net_pnl),
            "gross_pnl": str(self.gross_pnl),
            "costs": str(self.costs),
            "trades": self.trades,
            "max_drawdown": str(self.max_drawdown),
            "weekend_gaps": self.weekend_gaps,
            "worst_weekend_gap": str(_worst_gap(self.weekend_gaps)),
            "n_bars": len(self.daily),
            "notes": self.notes,
        }


SignalFn = Callable[[int, list[Bar], Decimal], tuple[Decimal, str]]


def bars_from_rows(
    brent_rows: list[dict[str, Any]],
    wti_rows: list[dict[str, Any]] | None = None,
    *,
    curve_rows: list[dict[str, Any]] | None = None,
    funding_rows: list[dict[str, Any]] | None = None,
) -> list[Bar]:
    wti = {str(r.get("date") or r.get("period"))[:10]: D(r["value"]) for r in (wti_rows or []) if r.get("value") is not None}
    curve = {str(r.get("date") or "")[:10]: D(r["slope"]) for r in (curve_rows or []) if r.get("slope") is not None}
    funding = {
        str(r.get("date") or r.get("funding_time") or "")[:10]: r
        for r in (funding_rows or [])
    }
    bars: list[Bar] = []
    for row in brent_rows:
        date = str(row.get("date") or row.get("ts") or "")[:10]
        hour = row.get("hour")
        key = str(row.get("ts") or (f"{date}T{int(hour):02d}" if hour is not None else date))
        if not date or row.get("value") is None:
            continue
        fund = funding.get(date) or {}
        bars.append(
            Bar(
                key=key,
                brent=D(row["value"]),
                wti=wti.get(date),
                curve_slope=curve.get(date),
                funding_rate=D(fund["funding_rate"]) if fund.get("funding_rate") not in (None, "") else None,
                funding_mark=D(fund["mark_price"]) if fund.get("mark_price") not in (None, "") else None,
                hour=None if hour is None else int(hour),
            )
        )
    bars.sort(key=lambda item: item.key)
    return bars


def run_sleeve(
    name: str,
    bars: list[Bar],
    *,
    costs: CostModel | None = None,
    friday_flatten: bool = True,
) -> BacktestResult:
    cfg = costs or CostModel()
    result = BacktestResult(name=name)
    if name == "curve_carry" and not any(bar.curve_slope is not None for bar in bars):
        result.notes.append("curve slope series missing; sleeve stays flat")
    if name == "funding_carry" and not any(bar.funding_rate is not None for bar in bars):
        result.notes.append("funding history missing; sleeve stays flat")
    if name == "hourly_momentum" and not any(bar.hour is not None for bar in bars):
        result.notes.append("hourly bars missing; sleeve stays flat")
    if name == "brent_wti_spread" and not any(bar.wti is not None for bar in bars):
        result.notes.append("WTI history missing; sleeve stays flat")

    position = _ZERO
    equity = _ZERO
    peak = _ZERO
    halt = 0
    prev: Bar | None = None
    brent_closes: list[Decimal] = []
    wti_closes: list[Decimal] = []
    slopes: list[Decimal] = []

    for i, bar in enumerate(bars):
        day_pnl = _ZERO
        if prev is not None:
            move = bar.brent - prev.brent
            if name == "brent_wti_spread" and prev.wti is not None and bar.wti is not None:
                move = (bar.brent - prev.brent) - (bar.wti - prev.wti)
            day_pnl = position * move
            if _is_weekend_gap(prev.key, bar.key) and position != 0:
                result.weekend_gaps.append(
                    {
                        "from": prev.key,
                        "to": bar.key,
                        "position": str(position),
                        "gap_pnl": str(day_pnl),
                    }
                )
        result.gross_pnl += day_pnl
        equity += day_pnl
        if name == "funding_carry" and position != 0 and bar.funding_rate is not None:
            payment = -position * bar.funding_rate * bar.brent
            result.gross_pnl += payment
            equity += payment
            day_pnl += payment

        brent_closes.append(bar.brent)
        if bar.wti is not None:
            wti_closes.append(bar.wti)
        if bar.curve_slope is not None:
            slopes.append(bar.curve_slope)

        shock = is_shock(prev.brent if prev else None, bar.brent)
        target, reason = _signal(
            name,
            bars[: i + 1],
            brent_closes,
            wti_closes,
            slopes,
            shock=shock,
            halt=halt,
            unit=cfg.unit_barrels,
            costs=cfg,
        )
        if name == "brent_wti_spread":
            prev_spread = None if prev is None or prev.wti is None or bar.wti is None else prev.brent - prev.wti
            spread = None if bar.wti is None else bar.brent - bar.wti
            if spread is not None and spread_break(prev_spread, spread, shock=shock):
                halt = 3
                target, reason = _ZERO, "structural_break_halt"
            elif halt > 0:
                halt = max(0, halt - 1)
                if target != 0:
                    target, reason = _ZERO, "structural_break_halt"
            elif shock and target != 0:
                target = target * Decimal("0.35")
                reason = "shock_spread_haircut"

        nxt = bars[i + 1] if i + 1 < len(bars) else None
        if friday_flatten and (_friday_flatten_due(bar) or _gap_ahead(bar, nxt)):
            target, reason = _ZERO, "friday_flatten"

        trade_cost = _ZERO
        if target != position:
            traded = abs(target - position)
            px = bar.brent
            trade_cost = cfg.trade_cost(traded, px)
            if name == "brent_wti_spread" and bar.wti is not None:
                trade_cost += cfg.trade_cost(traded, bar.wti)
            result.costs += trade_cost
            result.trades += 1
            equity -= trade_cost
            position = target

        result.net_pnl = equity
        peak = max(peak, equity)
        result.max_drawdown = min(result.max_drawdown, equity - peak)
        result.daily.append(
            {
                "key": bar.key,
                "position": str(position),
                "day_pnl": str(day_pnl - trade_cost),
                "equity": str(equity),
                "shock": shock,
                "reason": reason,
            }
        )
        prev = bar
    result.max_drawdown = abs(result.max_drawdown)
    return result


def run_hourly_momentum(
    bars: list[Bar],
    *,
    costs: CostModel | None = None,
    friday_flatten: bool = True,
) -> BacktestResult:
    return run_sleeve("hourly_momentum", bars, costs=costs, friday_flatten=friday_flatten)


def _signal(
    name: str,
    bars: list[Bar],
    brent: list[Decimal],
    wti: list[Decimal],
    slopes: list[Decimal],
    *,
    shock: bool,
    halt: int,
    unit: Decimal,
    costs: CostModel,
) -> tuple[Decimal, str]:
    if name == "flat":
        return _ZERO, "flat"
    if name == "buy_and_hold":
        return unit, "buy_and_hold"
    if name == "slow_momentum":
        spread = None if bars[-1].wti is None else bars[-1].brent - bars[-1].wti
        return momentum_target(brent, unit=unit, shock=shock, spread=spread)
    if name == "hourly_momentum":
        if bars[-1].hour is None:
            return _ZERO, "hourly_unavailable"
        spread = None if bars[-1].wti is None else bars[-1].brent - bars[-1].wti
        return hourly_momentum_target(brent, unit=unit, shock=shock, spread=spread)
    if name == "curve_carry":
        return curve_carry_target(slopes or None, unit=unit)
    if name == "brent_wti_spread":
        if len(wti) != len(brent):
            return _ZERO, "wti_unaligned"
        target, reason, _halt = spread_target(brent, wti, unit=unit, halt_remaining=halt)
        return target, reason
    if name == "funding_carry":
        bar = bars[-1]
        return funding_target(bar.funding_rate, bar.brent, unit=unit, costs=costs)
    return _ZERO, "unknown_sleeve"


def _is_friday(key: str) -> bool:
    try:
        return datetime.strptime(key[:10], "%Y-%m-%d").weekday() == 4
    except ValueError:
        return False


def _friday_flatten_due(bar: Bar) -> bool:
    if not _is_friday(bar.key):
        return False
    if bar.hour is None:
        return True
    return bar.hour >= 16


def _gap_ahead(bar: Bar, nxt: Bar | None) -> bool:
    if nxt is None:
        return False
    return _is_weekend_gap(bar.key, nxt.key)


def _is_weekend_gap(prev_key: str, key: str) -> bool:
    try:
        prev = datetime.strptime(prev_key[:10], "%Y-%m-%d")
        cur = datetime.strptime(key[:10], "%Y-%m-%d")
    except ValueError:
        return False
    return (cur - prev).days >= 3 or (prev.weekday() == 4 and cur.weekday() == 0)


def _worst_gap(gaps: list[dict[str, Any]]) -> Decimal:
    if not gaps:
        return _ZERO
    return min(D(item["gap_pnl"]) for item in gaps)
