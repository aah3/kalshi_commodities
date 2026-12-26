"""Strategy 5's rule on made-up prices. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import reopen
from perps.backtest import Market, run
from perps.stats import trade_table

SUNDAY = pd.Timestamp("2026-10-18")
OPEN = pd.Timestamp("2026-10-18 22:00", tz="UTC")  # 6 PM ET in summer time


def quotes(mids, start=OPEN, half=0.05):
    starts = pd.date_range(start, periods=len(mids), freq="min")
    mids = np.array(mids, dtype=float)
    return pd.DataFrame({"start": starts, "end": starts + reopen.MINUTE, "bid_open": mids - half,
                         "ask_open": mids + half, "bid_close": mids - half, "ask_close": mids + half,
                         "close": mids, "low": mids, "high": mids})


def binance(friday, sunday, later):
    ends = [pd.Timestamp("2026-10-16 21:00", tz="UTC"), OPEN, OPEN + reopen.MINUTE]
    return pd.DataFrame({"end": ends, "close": [friday, sunday, later]})


def test_signal_stops_at_six_and_trade_starts_a_minute_later():
    moves = reopen.weekend_moves(binance(80, 82, 10), pd.DatetimeIndex([SUNDAY]))
    assert moves["move"].iloc[0] == pytest.approx(0.025)
    assert moves["decided"].iloc[0] == OPEN + reopen.MINUTE


def test_winter_reopen_is_an_hour_later_in_utc():
    assert reopen.eastern(pd.Timestamp("2026-11-01"), 18).hour == 23
    assert reopen.eastern(SUNDAY, 18) == OPEN


def test_good_friday_uses_thursday():
    ends = pd.to_datetime(["2026-04-02 21:00", "2026-04-03 21:00", "2026-04-05 22:00"], utc=True)
    prices = pd.DataFrame({"end": ends, "close": [100.0, 50.0, 110.0]})
    assert reopen.weekend_moves(prices, pd.DatetimeIndex(["2026-04-05"]))["move"].iloc[0] == pytest.approx(0.1)


def test_waits_for_a_quote_then_holds_sixty_minutes():
    bars = quotes(np.linspace(100, 102, 120))
    bars.loc[:4, ["bid_open", "ask_open"]] = np.nan
    moves = reopen.weekend_moves(binance(80, 82, 82), pd.DatetimeIndex([SUNDAY]))
    table = reopen.targets("X", bars, moves, np.sign(moves["move"]))
    assert list(table.index) == [OPEN + 5 * reopen.MINUTE, OPEN + 65 * reopen.MINUTE]
    trade = trade_table(run({"X": Market(bars, 2.4, 0.05)}, table)).iloc[0]
    entry, leave = bars["close"][5], bars["close"][65]
    assert trade["gross_bp"] == pytest.approx((leave / entry - 1) * 1e4 * entry / max(entry, leave), rel=0.03)
    assert trade["net_bp"] < trade["gross_bp"]


def test_skips_a_weekend_with_no_quote_by_half_past():
    bars = quotes(np.full(120, 100.0))
    bars.loc[:30, "bid_open"] = np.nan
    moves = reopen.weekend_moves(binance(80, 82, 82), pd.DatetimeIndex([SUNDAY]))
    assert reopen.targets("X", bars, moves, np.sign(moves["move"])).empty
