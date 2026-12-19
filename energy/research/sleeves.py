"""Causal sleeve signals for costed research. Never sends orders."""

from __future__ import annotations

from decimal import Decimal
from statistics import pstdev
from typing import Any

from energy.research.costs import CostModel, D

_ZERO = Decimal("0")
SHOCK_DOLLARS = Decimal("3")


def is_shock(prev: Decimal | None, cur: Decimal) -> bool:
    if prev is None:
        return False
    return abs(cur - prev) >= SHOCK_DOLLARS


def momentum_target(
    closes: list[Decimal],
    *,
    unit: Decimal,
    shock: bool,
    fast: int = 5,
    slow: int = 20,
    spread: Decimal | None = None,
) -> tuple[Decimal, str]:
    if len(closes) <= slow:
        return _ZERO, "warmup"
    confirming = spread is not None and spread >= Decimal("8")
    if not shock and not confirming:
        return _ZERO, "quiet_flat"
    ret_slow = closes[-1] / closes[-1 - slow] - Decimal("1")
    ret_fast = closes[-1] / closes[-1 - fast] - Decimal("1")
    if ret_slow > 0 and ret_fast > 0:
        direction = Decimal("1")
        reason = "momentum_long"
    elif ret_slow < 0 and ret_fast < 0:
        direction = Decimal("-1")
        reason = "momentum_short"
    else:
        return _ZERO, "momentum_unconfirmed"
    if shock:
        if len(closes) < 3:
            return _ZERO, "shock_wait_confirmation"
        d1 = closes[-1] - closes[-2]
        d2 = closes[-2] - closes[-3]
        if d1 == 0 or d2 == 0 or (d1 > 0) != (direction > 0) or (d2 > 0) != (direction > 0):
            return _ZERO, "shock_confirmation_only"
        return direction * unit * Decimal("0.35"), "shock_momentum_haircut"
    return direction * unit, "spread_confirmed_momentum"


def spread_target(
    brent: list[Decimal],
    wti: list[Decimal],
    *,
    unit: Decimal,
    halt_remaining: int,
    lookback: int = 20,
    z_enter: Decimal = Decimal("2"),
) -> tuple[Decimal, str, int]:
    if halt_remaining > 0:
        return _ZERO, "structural_break_halt", halt_remaining
    if len(brent) <= lookback or len(wti) <= lookback:
        return _ZERO, "warmup", 0
    spreads = [b - w for b, w in zip(brent[-lookback:], wti[-lookback:])]
    mu = sum(spreads) / Decimal(len(spreads))
    sigma = D(pstdev([float(x) for x in spreads]))
    if sigma == 0:
        return _ZERO, "spread_zero_vol", 0
    z = (spreads[-1] - mu) / sigma
    if z >= z_enter:
        return -unit, "spread_short_rich_brent", 0
    if z <= -z_enter:
        return unit, "spread_long_cheap_brent", 0
    return _ZERO, "spread_inside_band", 0


def spread_break(prev_spread: Decimal | None, spread: Decimal, *, shock: bool) -> bool:
    if prev_spread is None:
        return False
    jump = abs(spread - prev_spread)
    if jump >= SHOCK_DOLLARS:
        return True
    return shock and jump >= Decimal("2")


def curve_carry_target(
    slopes: list[Decimal] | None,
    *,
    unit: Decimal,
    threshold: Decimal = Decimal("0.25"),
) -> tuple[Decimal, str]:
    if not slopes:
        return _ZERO, "curve_unavailable"
    slope = slopes[-1]
    if slope >= threshold:
        return unit, "backwardation_long"
    if slope <= -threshold:
        return -unit, "contango_short"
    return _ZERO, "curve_flat"


def funding_target(
    rate: Decimal | None,
    mark: Decimal | None,
    *,
    unit: Decimal,
    costs: CostModel,
    edge_multiple: Decimal = Decimal("2"),
) -> tuple[Decimal, str]:
    if rate is None or mark is None or mark <= 0:
        return _ZERO, "funding_unavailable"
    edge = abs(rate * mark) * unit
    hurdle = edge_multiple * costs.round_trip_cost(mark, unit)
    if edge <= hurdle:
        return _ZERO, "funding_below_cost_multiple"
    if rate > 0:
        return -unit, "funding_short_receive"
    if rate < 0:
        return unit, "funding_long_receive"
    return _ZERO, "funding_zero"


def hourly_momentum_target(
    closes: list[Decimal],
    *,
    unit: Decimal,
    shock: bool,
    spread: Decimal | None = None,
) -> tuple[Decimal, str]:
    return momentum_target(closes, unit=unit, shock=shock, fast=6, slow=24, spread=spread)


def sleeve_catalog() -> dict[str, dict[str, Any]]:
    return {
        "flat": {"horizon": "any"},
        "buy_and_hold": {"horizon": "position"},
        "slow_momentum": {"horizon": "swing"},
        "hourly_momentum": {"horizon": "intraday"},
        "curve_carry": {"horizon": "position"},
        "brent_wti_spread": {"horizon": "swing"},
        "funding_carry": {"horizon": "intraday"},
    }
