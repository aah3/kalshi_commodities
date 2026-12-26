"""Strategy 2's rule and accounting, on made-up prices."""

import json

import numpy as np
import pandas as pd
import pytest

from perps import hedged, strategy2
from perps.backtest import Config, Market, bars_from_prices, run
from perps.clean import yahoo_hourly_frame


def utc(text):
    return pd.Timestamp(text, tz="UTC")


def test_average_uses_only_the_last_14_days_and_includes_a_payment_made_right_then():
    times = pd.date_range("2026-01-01 19:30", periods=30, freq="D", tz="UTC")
    funding = pd.DataFrame({"time": times, "rate": np.arange(30) / 1e4})
    average = hedged.average_daily_funding(funding, times[[20]])
    assert average.iloc[0] == pytest.approx(np.arange(7, 21).mean())
    just_before = hedged.average_daily_funding(funding, times[[20]] - pd.Timedelta(seconds=1))
    assert just_before.iloc[0] == pytest.approx(np.arange(6, 20).mean())


def test_enters_at_the_hurdle_resets_on_a_big_move_and_leaves_below_zero():
    days = pd.date_range("2026-01-01", periods=8, freq="D", tz="UTC")
    average = pd.Series([0.9, 1.0, 0.1, 0.0, 0.5, -0.1, 0.9, 1.0], index=days)
    price = pd.Series([100, 100, 109, 110, 112, 112, 112, 112.0], index=days)
    actions = hedged.decide(average, price, hurdle_bp=30)
    assert actions.fillna(-1).tolist() == [-1, 1, -1, 1, -1, 0, -1, 1]
    assert hedged.held(actions).tolist() == [False, True, True, True, True, False, False, True]


def test_half_past_bars_line_up_and_refuse_a_late_opening_quote():
    start = pd.date_range("2026-01-01 14:30", periods=120, freq="min", tz="UTC")
    x = np.arange(120.0)
    minutes = pd.DataFrame({"start": start, "end": start + pd.Timedelta(minutes=1), "bid_open": x,
                            "ask_open": x + 1, "bid_close": x, "ask_close": x + 1, "close": x, "low": x, "high": x})
    bars = hedged.half_past_bars(minutes.drop(index=60))
    assert bars["start"].tolist() == [utc("2026-01-01 14:30"), utc("2026-01-01 15:30")]
    assert bars["bid_open"].iloc[0] == 0 and np.isnan(bars["bid_open"].iloc[1])
    assert bars["close"].tolist() == [59, 119] and bars["high"].tolist() == [59, 119]


def made_up(days=40, rate=0.0003, gap=0.0):
    """Perp and fund move together; the perp ends ``gap`` above the fund."""
    start = pd.date_range("2026-01-01 14:30", periods=days * 24, freq="h", tz="UTC")
    path = 100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.002, len(start))))
    extra = np.linspace(0, gap, len(start))
    def bars(p):
        return bars_from_prices(pd.DataFrame({"start": start, "end": start + pd.Timedelta(hours=1),
                                              "open": np.r_[p[0], p[:-1]], "close": p, "low": p, "high": p}), 0.0)
    funding = pd.DataFrame({"time": start[::24] + pd.Timedelta(hours=3), "rate": rate})
    return {"P": Market(bars(path * (1 + extra)), 0.0, 0.05, funding), "F": Market(bars(path), 0.0, 0.0)}


def test_a_perfect_hedge_earns_the_funding_and_nothing_else():
    markets = made_up()
    order = pd.DataFrame({"P": [-2 / 3], "F": [2 / 3]}, index=[utc("2026-01-01 14:30") + pd.Timedelta(days=1)])
    result = run(markets, order, Config())
    assert result.price_moves == pytest.approx(0, abs=0.01)
    bars, contracts = markets["P"].bars.set_index("start"), -result.fills["quantity"].iloc[0]
    marks = bars.loc[bars.index.hour == 17, "bid_open"].iloc[1:]
    assert len(marks) == 39
    assert -result.payments["paid"].sum() == pytest.approx(0.0003 * contracts * marks.sum(), rel=0.01)


def test_a_perp_that_ends_dearer_than_the_fund_loses_the_gap():
    order = pd.DataFrame({"P": [-2 / 3], "F": [2 / 3]}, index=[utc("2026-01-01 14:30") + pd.Timedelta(days=1)])
    markets = made_up(rate=0.0, gap=0.01)
    result = run(markets, order, Config())
    fund = markets["F"].bars
    opened = fund["bid_open"].iloc[24]
    # In at a gap of about 1/40 of 1%, out at 1%.
    lost = 10_000 * 2 / 3 * (0.01 * fund["close"].iloc[-1] / opened - 0.01 / 40)
    assert result.price_moves == pytest.approx(-lost, rel=0.02)


def test_survivable_rise_leaves_exactly_the_maintenance_margin():
    rise = hedged.survivable_rise(0.5, 0.158)
    price = 1 + rise
    assert (1.5 - price) / price == pytest.approx(0.158)
    drifted = hedged.survivable_rise(0.5, 0.158, 0.10)
    assert 1.1 * (1 + drifted) == pytest.approx(price)


def test_window_rises_start_at_half_past_two_and_span_the_weekend():
    ends = pd.date_range("2026-01-02 00:30", "2026-01-06 00:00", freq="h", tz="UTC")  # Friday on
    prices = pd.DataFrame({"end": ends, "close": 100.0, "high": 100.0})
    prices.loc[prices["end"] == utc("2026-01-02 19:30"), "high"] = 150  # before the decision
    prices.loc[prices["end"] == utc("2026-01-04 05:30"), "high"] = 120  # Sunday
    rises = hedged.window_rises(prices, pd.DatetimeIndex(["2026-01-02", "2026-01-05"]), 1)
    assert rises.tolist() == [pytest.approx(0.2)]


def test_interest_is_lost_only_while_in_the_trade(monkeypatch):
    monkeypatch.setattr(strategy2, "bill_rate", lambda times: np.full(len(times), 0.0365))
    times = pd.date_range("2026-01-01", periods=5, freq="D", tz="UTC")

    class Flat:
        equity = pd.Series(10_000.0, index=times)

    class Set:
        terms = hedged.TERMS["KXGOLDPERP"]

    on = pd.Series([False, True, True, False], index=times[:4])
    assert strategy2.above_bills(Set, Flat, on).tolist() == pytest.approx([10_000, 10_000, 9_999, 9_998, 9_998])
    # Interest from Kalshi reaches only the third of the account that sits there.
    paid = strategy2.above_bills(Set, Flat, on, 0.0365)
    assert paid.iloc[-1] == pytest.approx(10_000 - 2 * (1 - 1 / 3))


def test_hourly_fund_candles_drop_the_live_price_and_refuse_splits():
    stamps = [int(utc("2026-01-02 14:30").timestamp()), int(utc("2026-01-02 15:30").timestamp()),
              int(utc("2026-01-02 16:07:12").timestamp())]
    quote = {k: [1.0, 2.0, 3.0] for k in ("open", "high", "low", "close")}
    result = {"meta": {"symbol": "X"}, "timestamp": stamps, "indicators": {"quote": [quote]}}
    body = lambda r: json.dumps({"chart": {"result": [r]}}).encode()  # noqa: E731
    assert yahoo_hourly_frame(body(result))["close"].tolist() == [1.0, 2.0]
    with pytest.raises(ValueError, match="split"):
        yahoo_hourly_frame(body({**result, "events": {"splits": {}}}))


def test_kalshi_interest_starts_only_when_it_was_first_seen():
    times = pd.DatetimeIndex(["2026-08-04 18:30", "2026-08-05 18:30", "2026-10-19 18:30", "2026-10-20 18:30"], tz="UTC")
    assert strategy2.kalshi_rate(times).tolist() == [0.0, 0.0325, 0.0325, 0.0350]
