"""Sizing unit tests — Decimal only, per-ticker edge cases."""

from decimal import Decimal

import pytest

from margin.client import MarketFacts, MarketSchedule
from margin.sizing import (
    SizingError,
    format_fp_count,
    order_quantum,
    size_from_notional,
    size_from_underlying,
    units_per_api_contract,
)


def _facts(
    ticker: str,
    *,
    contract_size: str,
    reporting: str,
    fractional: bool,
    minimum: str,
    multiplier: str = "1.000000",
    tick: str = "0.0001",
    ref: str | None = "0.7700",
) -> MarketFacts:
    return MarketFacts(
        ticker=ticker,
        contract_size=contract_size,
        underlying_multiplier=multiplier,
        tick_size=tick,
        fractional_trading_enabled=fractional,
        status="active",
        schedule=MarketSchedule(is_open=True, next_open_ts=None, next_close_ts=1),
        minimum_quantity=minimum,
        reporting_contract_size=reporting,
        reference_price=Decimal(ref) if ref else None,
        leverage_estimate=Decimal("5"),
    )


WTI = _facts(
    "KXWTIFUTURE",
    contract_size="0.010000",
    reporting="100.000000",
    fractional=False,
    minimum="1.00",
)
HH = _facts(
    "KXHHGASFUTURE",
    contract_size="0.100000",
    reporting="1000.000000",
    fractional=False,
    minimum="1.00",
    ref="-0.3500",  # negative underlying / price possible
)
RBOB = _facts(
    "KXRBOBFUTURE",
    contract_size="1.000000",
    reporting="10000.000000",
    fractional=True,
    minimum="0.01",
    ref="2.1000",
)


def test_wti_api_vs_reporting_contract():
    """1 API contract = 0.01 barrel; reporting contract = 100 barrels."""
    assert units_per_api_contract(WTI) == Decimal("0.01")
    assert order_quantum(WTI) == Decimal("1")
    # 1 barrel → 100 API contracts
    result = size_from_underlying(WTI, "1")
    assert result.ok
    assert result.contracts == Decimal("100")
    assert result.underlying_units == Decimal("1")
    # 0.01 barrel → 1 API contract (minimum)
    tiny = size_from_underlying(WTI, "0.01")
    assert tiny.ok
    assert tiny.contracts == Decimal("1")
    # below one quantum of underlying → reject
    below = size_from_underlying(WTI, "0.005")
    assert not below.ok
    assert below.contracts == Decimal("0")


def test_wti_notional_uses_dollars_per_api_contract():
    # $77 notional at $0.77/contract → 100 contracts = 1 barrel
    result = size_from_notional(WTI, "77", price_per_contract="0.77")
    assert result.ok
    assert result.contracts == Decimal("100")


def test_henry_hub_quantum_and_negative_price():
    assert units_per_api_contract(HH) == Decimal("0.1")
    # 1.0 MMBtu → 10 contracts
    result = size_from_underlying(HH, "1.0")
    assert result.ok
    assert result.contracts == Decimal("10")
    # 0.1 MMBtu → 1 contract (minimum)
    one = size_from_underlying(HH, "0.1")
    assert one.ok and one.contracts == Decimal("1")
    # notional with negative reference price uses abs
    notion = size_from_notional(HH, "3.50")  # uses ref -0.35 → 10 contracts
    assert notion.ok
    assert notion.contracts == Decimal("10")


def test_rbob_fractional_quantum():
    assert order_quantum(RBOB) == Decimal("0.01")
    # 0.015 gallons → 0.01 contracts after round-down? units_per=1, so 0.015 → round to 0.01
    result = size_from_underlying(RBOB, "0.015")
    assert result.ok
    assert result.contracts == Decimal("0.01")
    below = size_from_underlying(RBOB, "0.009")
    assert not below.ok


def test_round_down_partial_quantum():
    # WTI whole contracts: 150.7 raw from notional should floor to 150
    result = size_from_notional(WTI, Decimal("115.5"), price_per_contract="0.77")
    # 115.5 / 0.77 ≈ 150.0 exactly? 0.77*150=115.5
    assert result.contracts == Decimal("150")
    result2 = size_from_notional(WTI, "115.4", price_per_contract="0.77")
    # 115.4/0.77 ≈ 149.87 → 149
    assert result2.ok
    assert result2.contracts == Decimal("149")


def test_format_fp_count():
    assert format_fp_count(Decimal("10")) == "10.00"
    assert format_fp_count(Decimal("0.01")) == "0.01"


def test_missing_contract_size_raises():
    bad = _facts(
        "X",
        contract_size="0",
        reporting="1",
        fractional=True,
        minimum="0.01",
    )
    with pytest.raises(SizingError):
        units_per_api_contract(bad)
