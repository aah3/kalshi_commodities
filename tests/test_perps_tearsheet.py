"""The statistics table, on curves whose answers are known."""

import numpy as np
import pandas as pd
import pytest

from perps import tearsheet
from perps.backtest import Config, Market, bars_from_prices, run
from perps.tearsheet import Reading, longest_under_peak, markdown, statistics, time_in_market


def utc(text):
    return pd.Timestamp(text, tz="UTC")


def result(taker_bp=0.0):
    """Long at 100, out at 110; short at 110, out at 121. Half the account each time."""
    price = np.r_[[100.0] * 5, [110.0] * 5, [121.0] * 5]
    start = pd.date_range("2026-01-01", periods=15, freq="D", tz="UTC")
    bars = bars_from_prices(pd.DataFrame({"start": start, "end": start + pd.Timedelta(days=1), "open": price,
                                          "close": price, "low": price, "high": price}), 0.0)
    orders = pd.DataFrame({"X": [0.5, 0.0, -0.5, 0.0]}, index=start[[1, 6, 8, 12]])
    return run({"X": Market(bars, taker_bp, 0.05)}, orders, Config())


def test_trades_and_returns_match_hand_sums():
    s = statistics(Reading("x", result()))
    assert s["trades"] == 2 and s["win_rate"] == 0.5
    assert s["average_win_bp"] == pytest.approx(1000 / 1.0, rel=0.1)
    assert s["total_return"] == pytest.approx(1.05 * 0.95 - 1)
    assert s["net_dollars"] == pytest.approx(-25)
    assert s["worst_fall"] == pytest.approx(-0.05)
    # In for 5 of 15 days, then 4 of 15.
    assert s["time_in_market"] == pytest.approx(9 / 15)


def test_costs_are_a_share_of_the_account():
    s = statistics(Reading("x", result(taker_bp=10)))
    years = 15 / 365.25
    assert s["trading_costs_a_year"] == pytest.approx(s["turnover_a_year"] * 0.001)
    assert s["turnover_a_year"] == pytest.approx((0.5 + 0.55 / 1.05 + 0.5 + 0.55) / years, rel=0.05)


def test_start_leaves_out_what_came_before():
    s = statistics(Reading("x", result(), start=utc("2026-01-08")))
    assert s["trades"] == 1 and s["win_rate"] == 0
    assert s["total_return"] == pytest.approx(-0.05)


def test_paired_legs_have_no_win_rate_and_the_row_is_dropped():
    table = pd.DataFrame([statistics(Reading("x", result(), paired=True))])
    assert np.isnan(table["win_rate"][0]) and "Winning trades" not in markdown(table)
    assert "| Net P&L on $10,000 | -$25 |" in markdown(table)


def test_time_below_a_peak_runs_to_the_end_if_never_regained():
    days = pd.date_range("2026-01-01", periods=8, freq="D", tz="UTC")
    assert longest_under_peak(pd.Series([1, 2, 1, 2, 3, 2, 2, 2.0], days)) == 3
    assert longest_under_peak(pd.Series([1, 2, 1, 1, 1, 3, 4, 5.0], days)) == 4


def test_overlapping_positions_count_once():
    trades = pd.DataFrame({"opened": [utc("2026-01-01"), utc("2026-01-02")],
                           "closed": [utc("2026-01-04"), utc("2026-01-03")]})
    assert time_in_market(trades, utc("2026-01-01"), utc("2026-01-07")) == pytest.approx(0.5)


def test_save_writes_a_table_and_a_chart(tmp_path, monkeypatch):
    monkeypatch.setattr(tearsheet, "TABLES", tmp_path)
    monkeypatch.setattr(tearsheet, "CHARTS", tmp_path)
    monkeypatch.setattr(tearsheet, "PAGES", tmp_path)
    r = result()
    tearsheet.save("demo", "Demo", [Reading("x", r, lines={"Other": r.equity * 1.1})])
    assert (tmp_path / "demo_stats.csv").exists() and (tmp_path / "demo.png").stat().st_size > 10_000
    assert "| Sharpe |" in (tmp_path / "demo-statistics.md").read_text()
