"""
margin/risk_checks.py

Pure pre-trade checks (no network, no order submission).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from margin.client import MarginBalance, MarginPosition, MarketFacts, MarketSchedule
from margin.decimal_util import to_decimal

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    name: str
    detail: str
    value: Decimal | float | bool | None = None


@dataclass(frozen=True)
class LiquidationDistance:
    ok: bool
    mark_price: Decimal | None
    entry_price: Decimal | None
    liquidation_price: Decimal | None
    distance_from_mark_usd: Decimal | None
    distance_from_mark_pct: Decimal | None
    distance_from_entry_usd: Decimal | None
    distance_from_entry_pct: Decimal | None
    detail: str


def check_market_open(schedule: MarketSchedule | None, *, status: str | None = None) -> CheckResult:
    if status is not None and status not in ("active",):
        return CheckResult(
            ok=False,
            name="market_open",
            detail=f"market status is {status!r}, expected 'active'",
            value=False,
        )
    if schedule is None:
        return CheckResult(ok=False, name="market_open", detail="schedule missing", value=False)
    if schedule.is_open is True:
        return CheckResult(ok=True, name="market_open", detail="market is open", value=True)
    if schedule.is_open is False:
        return CheckResult(ok=False, name="market_open", detail="market is closed", value=False)
    return CheckResult(
        ok=False,
        name="market_open",
        detail="schedule.is_open unknown",
        value=None,
    )


def check_market_open_from_facts(facts: MarketFacts) -> CheckResult:
    return check_market_open(facts.schedule, status=facts.status)


def liquidation_distance(
    *,
    mark_price: Decimal | str | None,
    entry_price: Decimal | str | None = None,
    liquidation_price: Decimal | str | None,
    min_distance_pct: Decimal | str | None = None,
) -> LiquidationDistance:
    """
    Distance from mark (and optionally entry) to estimated liquidation price.

    Percents are |ref − liq| / |ref| × 100. Dollars are |ref − liq|.
    Negative prices are supported (Henry Hub).
    """
    mark = to_decimal(mark_price)
    entry = to_decimal(entry_price)
    liq = to_decimal(liquidation_price)

    if liq is None:
        return LiquidationDistance(
            ok=False,
            mark_price=mark,
            entry_price=entry,
            liquidation_price=None,
            distance_from_mark_usd=None,
            distance_from_mark_pct=None,
            distance_from_entry_usd=None,
            distance_from_entry_pct=None,
            detail="estimated_liquidation_price unavailable",
        )
    if mark is None or mark == _ZERO:
        return LiquidationDistance(
            ok=False,
            mark_price=mark,
            entry_price=entry,
            liquidation_price=liq,
            distance_from_mark_usd=None,
            distance_from_mark_pct=None,
            distance_from_entry_usd=None,
            distance_from_entry_pct=None,
            detail="mark_price missing or zero",
        )

    d_mark = abs(mark - liq)
    pct_mark = (d_mark / abs(mark)) * _HUNDRED
    d_entry = abs(entry - liq) if entry is not None else None
    pct_entry = (d_entry / abs(entry)) * _HUNDRED if entry is not None and entry != _ZERO and d_entry is not None else None

    ok = True
    detail = (
        f"mark→liq ${d_mark} ({pct_mark}%)"
        + (f"; entry→liq ${d_entry} ({pct_entry}%)" if d_entry is not None else "")
    )
    floor = to_decimal(min_distance_pct)
    if floor is not None and pct_mark < floor:
        ok = False
        detail += f"; below min_distance_pct={floor}"

    return LiquidationDistance(
        ok=ok,
        mark_price=mark,
        entry_price=entry,
        liquidation_price=liq,
        distance_from_mark_usd=d_mark,
        distance_from_mark_pct=pct_mark,
        distance_from_entry_usd=d_entry,
        distance_from_entry_pct=pct_entry,
        detail=detail,
    )


def liquidation_distance_for_position(position: MarginPosition, *, min_distance_pct: Decimal | str | None = None) -> LiquidationDistance:
    return liquidation_distance(
        mark_price=position.mark_price,
        entry_price=position.entry_price,
        liquidation_price=position.estimated_liquidation_price,
        min_distance_pct=min_distance_pct,
    )


def check_margin_cash(
    balance: MarginBalance,
    *,
    contracts: Decimal,
    price: Decimal,
    leverage_estimate: Decimal | None = None,
    subaccount: int = 0,
) -> CheckResult:
    """
    Rough initial-margin sufficiency check.

    estimated_im = |contracts × price| / leverage_estimate
    (leverage_estimate ≈ 1 / margin_rate from Get Market). When leverage is
    missing, falls back to requiring available ≥ full notional (conservative).
    """
    notional = abs(contracts * price)
    if leverage_estimate is not None and leverage_estimate > _ZERO:
        required = notional / leverage_estimate
        basis = f"notional/leverage ({notional}/{leverage_estimate})"
    else:
        required = notional
        basis = "full notional (no leverage_estimate)"

    available = _available_for_subaccount(balance, subaccount)
    if available is None:
        return CheckResult(
            ok=False,
            name="margin_cash",
            detail=f"no available_balance for subaccount {subaccount}",
            value=None,
        )
    ok = available >= required
    return CheckResult(
        ok=ok,
        name="margin_cash",
        detail=(
            f"available={available} required≈{required} via {basis}"
            + ("" if ok else " — insufficient margin cash")
        ),
        value=available - required,
    )


def _available_for_subaccount(balance: MarginBalance, subaccount: int) -> Decimal | None:
    for sub in balance.subaccounts:
        if sub.subaccount == subaccount:
            return sub.available_balance
    if balance.settled_funds is not None and not balance.subaccounts:
        return balance.settled_funds
    return None


def run_pretrade_checks(
    *,
    facts: MarketFacts,
    balance: MarginBalance | None = None,
    contracts: Decimal | None = None,
    price: Decimal | None = None,
    positions: Iterable[MarginPosition] | None = None,
    min_liq_distance_pct: Decimal | str | None = None,
    subaccount: int = 0,
) -> list[CheckResult]:
    """Aggregate open / cash / liquidation checks into a list of CheckResult."""
    results: list[CheckResult] = [check_market_open_from_facts(facts)]

    if balance is not None and contracts is not None and price is not None:
        results.append(
            check_margin_cash(
                balance,
                contracts=contracts,
                price=price,
                leverage_estimate=facts.leverage_estimate,
                subaccount=subaccount,
            )
        )

    if positions is not None:
        for pos in positions:
            if pos.market_ticker != facts.ticker:
                continue
            dist = liquidation_distance_for_position(pos, min_distance_pct=min_liq_distance_pct)
            results.append(
                CheckResult(
                    ok=dist.ok,
                    name="liquidation_distance",
                    detail=f"{pos.market_ticker}: {dist.detail}",
                    value=dist.distance_from_mark_pct,
                )
            )
    return results
