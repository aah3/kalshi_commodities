"""Pretrade risk check unit tests."""

from decimal import Decimal

from margin.client import (
    MarginBalance,
    MarginPosition,
    MarketFacts,
    MarketSchedule,
    SubaccountBalance,
)
from margin.risk_checks import (
    check_margin_cash,
    check_market_open_from_facts,
    liquidation_distance,
)


def _open_facts() -> MarketFacts:
    return MarketFacts(
        ticker="KXWTIFUTURE",
        contract_size="0.01",
        underlying_multiplier="1",
        tick_size="0.0001",
        fractional_trading_enabled=False,
        status="active",
        schedule=MarketSchedule(is_open=True, next_open_ts=None, next_close_ts=1),
        leverage_estimate=Decimal("5"),
    )


def test_market_open_and_closed():
    facts = _open_facts()
    assert check_market_open_from_facts(facts).ok
    closed = MarketFacts(
        ticker="KXWTIFUTURE",
        contract_size="0.01",
        underlying_multiplier="1",
        tick_size="0.0001",
        fractional_trading_enabled=False,
        status="active",
        schedule=MarketSchedule(is_open=False, next_open_ts=1, next_close_ts=None),
    )
    assert not check_market_open_from_facts(closed).ok


def test_liquidation_distance_mark_and_entry():
    dist = liquidation_distance(
        mark_price="0.80",
        entry_price="0.70",
        liquidation_price="0.40",
        min_distance_pct="10",
    )
    assert dist.ok
    assert dist.distance_from_mark_usd == Decimal("0.40")
    assert dist.distance_from_mark_pct == Decimal("50")
    assert dist.distance_from_entry_usd == Decimal("0.30")

    tight = liquidation_distance(
        mark_price="0.80",
        liquidation_price="0.79",
        min_distance_pct="5",
    )
    assert not tight.ok


def test_liquidation_distance_negative_prices():
    dist = liquidation_distance(
        mark_price="-0.30",
        liquidation_price="-0.50",
    )
    assert dist.ok
    assert dist.distance_from_mark_usd == Decimal("0.20")


def test_margin_cash_with_leverage():
    bal = MarginBalance(
        settled_funds=Decimal("1000"),
        subaccounts=(
            SubaccountBalance(
                subaccount=0,
                subaccount_type="cross",
                position_value=Decimal("0"),
                account_equity=Decimal("1000"),
                maintenance_margin=Decimal("0"),
                initial_margin=Decimal("0"),
                resting_orders_margin=Decimal("0"),
                available_balance=Decimal("100"),
            ),
        ),
    )
    # notional 400 / lev 5 = 80 required; available 100 → ok
    ok = check_margin_cash(
        bal,
        contracts=Decimal("100"),
        price=Decimal("4"),
        leverage_estimate=Decimal("5"),
    )
    assert ok.ok
    # required 200 > available 100
    bad = check_margin_cash(
        bal,
        contracts=Decimal("100"),
        price=Decimal("4"),
        leverage_estimate=Decimal("2"),
    )
    assert not bad.ok
