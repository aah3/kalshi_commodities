import numpy as np
import pandas as pd
import pytest

from perps import announce
from perps.backtest import Market, bars_from_prices, run
from perps.clean import KLINE_COLUMNS, binance_klines
from perps.stats import trade_table
from perps.strategy_announcements import random_windows


def fund(days):
    close = np.linspace(100, 100 + len(days) - 1, len(days))
    return announce.close_to_close(pd.DataFrame({"date": pd.DatetimeIndex(days), "high": close, "low": close, "close": close}))


def test_calendar_has_every_scheduled_event_once():
    table = announce.calendar()
    assert not table.duplicated(["date", "event"]).any()
    assert (table["date"].dt.dayofweek < 5).all()
    count = table.groupby([table["date"].dt.year, "event"]).size().unstack().loc[2005:2026]
    assert (count["fomc"].drop(2020) == 8).all() and count.at[2020, "fomc"] == 7  # March 2020 was cancelled
    assert (count["cpi"].drop(2025) == 12).all() and count.at[2025, "cpi"] == 11  # October 2025 never published


def test_fed_window_follows_eastern_time_across_a_clock_change():
    winter, summer = announce.fed_window(pd.Timestamp("2026-01-28")), announce.fed_window(pd.Timestamp("2026-07-29"))
    assert [t.hour for t in winter] == [19, 18] and [t.hour for t in summer] == [18, 17]
    assert winter[1] - winter[0] == pd.Timedelta(hours=23, minutes=55)


def test_news_on_a_market_holiday_belongs_to_the_next_fund_day():
    days = fund(["2020-04-08", "2020-04-09", "2020-04-13", "2020-04-14"])  # Good Friday report on the 10th
    assert announce.news_days(days, ["2020-04-10"]).tolist() == [False, True, False]


def test_news_outside_the_prices_is_ignored():
    days = fund(["2020-04-08", "2020-04-09", "2020-04-13"])
    assert not announce.news_days(days, ["2020-04-08", "2020-04-14"]).any()


def test_day_rule_earns_the_close_to_close_move_less_costs_by_hand():
    days = fund(["2024-01-08", "2024-01-09", "2024-01-10", "2024-01-11", "2024-01-12"])
    held = announce.news_days(days, ["2024-01-10", "2024-01-11"])
    paid = pd.DataFrame({"time": days["end"], "rate": 0.0002})
    market = Market(bars_from_prices(days, 2.0), 0.5, 0.01, paid)
    trade, = trade_table(run({announce.GOLD: market}, announce.day_targets(days["start"], held))).itertuples()
    # 101 to 103 at mid: two days held as one trade, two funding payments.
    assert trade.gross_bp == pytest.approx(10_000 / 101 * 2 / trade.size * 1e4, rel=1e-6)
    assert trade.funding_bp > 0 and trade.funding_bp == pytest.approx(4.0, rel=0.05)
    assert trade.cost_bp == pytest.approx(3.0, rel=0.05)


def test_random_windows_match_each_years_count_and_leave_out_the_news():
    days = pd.date_range("2024-01-01", periods=600)
    move = np.where(days.year == 2024, 10.0, 20.0)
    news = np.zeros(600, dtype=bool)
    news[[5, 400, 401]] = True
    move[news] = 1e6
    out = random_windows(pd.DataFrame({"day": days, "news": news, "move_bp": move}))
    assert np.allclose(out, (10 + 20 + 20) / 3)


def test_microsecond_files_give_the_same_times(monkeypatch):
    rows = [[1_735_689_600_000 * k, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 0] for k in (1, 1000)]
    monkeypatch.setattr("perps.clean._zip_csv", lambda body: pd.DataFrame([body], columns=KLINE_COLUMNS))
    a, b = (binance_klines([r], 5)["end"].iloc[0] for r in rows)
    assert a == b == pd.Timestamp("2025-01-01 00:05", tz="UTC")
