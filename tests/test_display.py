"""Display helper tests."""

from margin.client import MarketFacts, MarketSchedule
from margin.display import format_market_row, format_ts


def test_format_ts_none():
    assert format_ts(None) == "—"


def test_format_ts_et():
    # 2023-11-14 22:13:20 UTC → America/New_York (EST)
    text = format_ts(1_700_000_000)
    assert "2023-11-14" in text
    assert "EST" in text or "EDT" in text


def test_format_market_row():
    facts = MarketFacts(
        ticker="KXWTIFUTURE",
        contract_size="100.000000",
        underlying_multiplier="1.000000",
        tick_size="0.0100",
        fractional_trading_enabled=True,
        status="active",
        schedule=MarketSchedule(is_open=True, next_open_ts=None, next_close_ts=1_700_000_000),
    )
    row = format_market_row(facts)
    assert "KXWTIFUTURE" in row
    assert "contract_size=100.000000" in row
    assert "schedule.open_now=yes" in row
