"""Tick-size rounding tests."""

from decimal import Decimal

from margin.client import MarketFacts, MarketSchedule
from margin.pricing import format_fp_dollars, normalize_side, round_limit_price


def test_normalize_side():
    assert normalize_side("buy") == "bid"
    assert normalize_side("SELL") == "ask"


def test_bid_rounds_down_ask_rounds_up():
    tick = Decimal("0.0001")
    bid = round_limit_price("0.77005", tick, "buy")
    assert bid.ok and bid.rounded_price == Decimal("0.7700")
    ask = round_limit_price("0.77005", tick, "sell")
    assert ask.ok and ask.rounded_price == Decimal("0.7701")


def test_negative_price_rounding():
    tick = Decimal("0.0001")
    # bid rounds toward -∞
    bid = round_limit_price("-0.35005", tick, "bid")
    assert bid.rounded_price == Decimal("-0.3501")
    # ask rounds toward +∞
    ask = round_limit_price("-0.35005", tick, "ask")
    assert ask.rounded_price == Decimal("-0.3500")


def test_already_on_tick():
    r = round_limit_price("0.7700", "0.0001", "buy")
    assert r.rounded_price == Decimal("0.7700")


def test_format_fp_dollars():
    assert format_fp_dollars(Decimal("0.77")) == "0.7700"
    assert format_fp_dollars(Decimal("-0.35")) == "-0.3500"
