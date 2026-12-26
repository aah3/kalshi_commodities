"""Strategies 4 and 6 on made-up quotes, and the purchase limit."""

import numpy as np
import pandas as pd
import pytest

from perps import intraday, strategy_intraday, windows
from perps.reopen import eastern


def quotes(prices: dict) -> intraday.Quotes:
    """One contract, id 7, a penny wide. ``prices``: eastern (day, hour, minute) to middle."""
    rows = pd.DataFrame([{"id": 7, "time": eastern(pd.Timestamp(d), h, m), "bid": p - 0.005, "ask": p + 0.005}
                         for (d, h, m), p in prices.items()]).sort_values("time")
    spans = pd.DataFrame([{"from": pd.Timestamp("2000-01-01"), "until": pd.Timestamp("2100-01-01"), "id": 7, "contract": 0}])
    return intraday.Quotes(rows, spans, pd.Series({0: pd.Timestamp("2099-01-01"), 1: pd.Timestamp("2099-02-01")}))


def test_gas_is_short_nine_to_eleven_eastern_in_both_seasons():
    days = pd.DatetimeIndex(["2022-02-03", "2022-08-04"])  # winter and summer time
    q = quotes({(d, h, 0): p for d in ("2022-02-03", "2022-08-04") for h, p in ((9, 100), (10, 105), (11, 99))})
    t = intraday.gas_trades(q, days)
    assert t["opened"].dt.hour.tolist() == [14, 13]
    assert (t["side"] == -1).all() and (t["entry"] == 100).all() and (t["exit"] == 99).all()


def test_gas_skips_moved_reports_and_other_days():
    days = pd.date_range("2025-01-06", "2025-01-17", freq="B").append(
        pd.DatetimeIndex(["2025-11-13", "2025-11-20", "2025-11-27"]))
    q = quotes({(f"{d:%Y-%m-%d}", h, 0): 100 for d in days for h in (9, 11)})
    # 9 January was a day of mourning, Veterans Day moved 13 November, and the 27th was Thanksgiving.
    assert intraday.gas_trades(q, days)["day"].dt.strftime("%m-%d").tolist() == ["01-16", "11-20"]


def test_a_quote_more_than_five_minutes_late_is_no_quote():
    q = quotes({("2022-02-03", 9, 5): 100, ("2022-02-03", 11, 0): 99})
    assert intraday.gas_trades(q, pd.DatetimeIndex(["2022-02-03"])).empty
    q = quotes({("2022-02-03", 9, 4): 100, ("2022-02-03", 11, 0): 99})
    assert len(intraday.gas_trades(q, pd.DatetimeIndex(["2022-02-03"]))) == 1


def test_oil_uses_the_half_hour_its_day_calls_for():
    days = pd.DatetimeIndex(["2022-02-01", "2022-02-02", "2022-02-03"])  # Tuesday to Thursday
    q = quotes({("2022-02-01", 16, 0): 100,
                ("2022-02-02", 10, 0): 103, ("2022-02-02", 10, 30): 102, ("2022-02-02", 11, 0): 101,
                ("2022-02-02", 15, 30): 100, ("2022-02-02", 16, 0): 99,
                ("2022-02-03", 10, 0): 98, ("2022-02-03", 15, 30): 100, ("2022-02-03", 16, 0): 101})
    w, o = intraday.oil_trades(q, days, True), intraday.oil_trades(q, days, False)
    assert w["day"].dt.day.tolist() == [2] and w["side"].tolist() == [-1]  # 102 to 101, though up overnight
    assert o["day"].dt.day.tolist() == [3] and o["side"].tolist() == [-1]  # 99 to 98


def test_oil_skips_a_week_with_a_monday_holiday():
    days = pd.date_range("2022-02-18", "2022-03-02", freq="B")  # Presidents' Day is the 21st
    q = quotes({(f"{d:%Y-%m-%d}", h, m): 100 + h + m for d in days
                for h, m in ((10, 0), (10, 30), (11, 0), (15, 30), (16, 0))})
    assert intraday.oil_trades(q, days, True)["day"].dt.strftime("%m-%d").tolist() == ["03-02"]


def test_account_pays_the_costs_in_the_rule():
    t = pd.DataFrame([{"day": pd.Timestamp("2022-02-03"), "opened": eastern(pd.Timestamp("2022-02-03"), 9),
                       "closed": eastern(pd.Timestamp("2022-02-03"), 11), "entry": 100.0, "exit": 99.0, "side": -1.0}])
    for name, cost in (("Gas, report day", 16.2), ("Oil W, report days", 8.5)):
        row = strategy_intraday.trade_table(strategy_intraday.account(name, t)).iloc[0]
        assert row["gross_bp"] == pytest.approx(100, rel=1e-3)
        assert row["cost_bp"] == pytest.approx(cost, rel=1e-2)
        assert row["net_bp"] == pytest.approx(100 - cost, rel=1e-2)


def test_every_trade_is_one_times_the_account_whatever_the_price_did_since():
    rows = [{"day": d, "opened": eastern(d, 9), "closed": eastern(d, 11), "entry": p, "exit": p, "side": -1.0}
            for d, p in ((pd.Timestamp("2022-02-03"), 100.0), (pd.Timestamp("2022-02-10"), 60.0))]
    result = strategy_intraday.account("Gas, report day", pd.DataFrame(rows), 1e-9)
    assert strategy_intraday.trade_table(result)["size"].tolist() == pytest.approx([10_000, 10_000], rel=1e-6)


class Reply:
    def __init__(self, text):
        self.text, self.content = text, text.encode()


def test_buying_stops_at_the_limit_and_never_buys_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(windows, "RAW", tmp_path)
    monkeypatch.setattr(windows, "LEDGER", tmp_path / "ledger.csv")
    monkeypatch.setattr(windows, "LAST", "2010-07-15")  # six Thursdays
    bought = []

    def call(method, path, **kwargs):
        if path == "metadata.get_cost":
            return Reply("0.1")
        bought.append(kwargs["data"]["start"])
        return Reply("ts_recv\n")

    monkeypatch.setattr(windows.databento, "call", call)
    windows.buy(["gas"], 0.35)
    assert len(bought) == 3
    windows.buy(["gas"], 0.35)
    assert len(bought) == 3
    windows.buy(["gas"], 1.0)
    assert len(bought) == len(set(bought)) == 6
    assert windows.spent() == pytest.approx(0.6)


def test_random_quotes_earn_nothing_before_costs():
    rng = np.random.default_rng(1)
    days = pd.date_range("2015-01-01", "2020-12-31", freq="B")
    q = quotes({(f"{d:%Y-%m-%d}", h, m): p for d in days for (h, m), p in
                zip(((10, 0), (10, 30), (11, 0), (15, 30), (16, 0)), 100 + rng.normal(0, 0.5, 5).cumsum(), strict=True)})
    t = intraday.oil_trades(q, days, False)
    row = strategy_intraday.describe("Oil O, other days", t)
    assert abs(row["gross_bp"]) < 5 and row["low95"] < row["net_bp"] < 0
