"""Grain option names, expiries and hedged sales, on made-up prices. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import grain_options as go, options as op, strategy_grain_vol as gv

DAYS = pd.bdate_range("2014-01-02", "2015-12-31")
STRIKES = np.arange(300.0, 701.0, 10)


def chain(day, expiry, f, vol, half=0.0):
    rows = []
    sd = np.full(len(STRIKES), vol * np.sqrt((expiry - day).days / 365))
    for right in "CP":
        mid = op.black(f, STRIKES, sd, np.full(len(STRIKES), right == "C"))[0]
        rows.append(pd.DataFrame({"day": day, "expiry": expiry, "right": right, "strike": STRIKES, "bid": mid - half, "ask": mid + half}))
    return pd.concat(rows)


def looker(price, expiry, vol, half=0.0):
    def look(day):
        t = op.table(chain(day, expiry, price[day], vol, half), expiry)
        return t, price[day], dict.fromkeys(STRIKES, vol)
    return look


def test_official_expiry_dates():
    assert go.expiry(pd.Period("2014-07"), DAYS) == pd.Timestamp("2014-06-20")
    assert go.expiry(pd.Period("2014-11"), DAYS) == pd.Timestamp("2014-10-24")
    assert go.expiry(pd.Period("2015-09"), DAYS) == pd.Timestamp("2015-08-21")


def test_names_and_underlying():
    p = go.parse(pd.Series(["OZCN4 C0450", "OZSF0 P1050"]), pd.Timestamp("2013-12-06"))
    assert list(p["month"].astype(str)) == ["2014-07", "2020-01"] and list(p["strike"]) == [450.0, 1050.0] and list(p["market"]) == ["ZC", "ZS"]
    assert go.underlying("ZC", pd.Period("2014-10")) == "2014-12" and go.underlying("ZS", pd.Period("2014-12")) == "2015-01"


def test_expiry_result_matches_by_hand_without_moves():
    day, expiry = pd.Timestamp("2014-05-23"), pd.Timestamp("2014-06-20")
    flat = pd.Series(500.0, DAYS)
    dates = [pd.Timestamp("2014-05-30"), expiry]
    look = looker(flat, expiry, 0.3, 0.5)
    legs = gv.legs_of("straddle", look(day)[0], None, 500.0)
    assert legs == [("C", 500.0, -1.0), ("P", 500.0, -1.0)]
    out = gv.follow(legs, day, 500.0, expiry, expiry, dates, look, flat)
    credit = 2 * op.black(500.0, np.array([500.0]), np.array([0.3 * np.sqrt(28 / 365)]), np.array([True]))[0][0]
    assert out["gain"][-1] == pytest.approx(credit)  # nothing moved, so the whole credit is kept
    assert out["cost"][0] >= 2 * (0.5 + gv.FEE)


def test_hedge_removes_direction_and_pays_the_volatility_gap():
    """Sold at 40% while the market moves at 20% for 20 sessions of 28 days: 1 - 0.2 / 0.4 * sqrt(20/252 * 365/28) of the credit is kept."""
    rng, results = np.random.default_rng(1), []
    day, expiry = pd.Timestamp("2014-05-23"), pd.Timestamp("2014-06-20")
    for _ in range(300):
        price = pd.Series(500.0 * np.exp(np.cumsum(rng.normal(0.0, 0.2 / np.sqrt(252), len(DAYS)))), DAYS)
        price *= 500 / price[day]
        look = looker(price, expiry, 0.4)
        results.append(gv.follow([("C", 500.0, -1.0), ("P", 500.0, -1.0)], day, 500.0, expiry, expiry, [expiry], look, price)["gain"][-1])
    credit = 2 * op.black(500.0, np.array([500.0]), np.array([0.4 * np.sqrt(28 / 365)]), np.array([True]))[0][0]
    assert np.mean(results) == pytest.approx(credit * 0.491, rel=0.06)
    assert np.std(results) < credit / 3


def test_report_trade_buys_back_at_the_ask():
    before, day, expiry = pd.Timestamp("2014-06-10"), pd.Timestamp("2014-06-11"), pd.Timestamp("2014-06-20")
    flat = pd.Series(500.0, DAYS)
    look = looker(flat, expiry, 0.3, 0.5)
    out = gv.follow([("C", 500.0, -1.0), ("P", 500.0, -1.0)], before, 500.0, expiry, day, [day], look, flat)
    p = [2 * op.black(500.0, np.array([500.0]), np.array([0.3 * np.sqrt(n / 365)]), np.array([True]))[0][0] for n in (10, 9)]
    assert out["gain"] == [pytest.approx(p[0] - p[1])]
    assert out["cost"][0] == pytest.approx(4 * (0.5 + gv.FEE), abs=0.1)


def test_strip_and_wings():
    day, expiry = pd.Timestamp("2014-05-23"), pd.Timestamp("2014-06-20")
    q = chain(day, expiry, 500.0, 0.3, 0.05).query("bid > 0")
    from perps.strategy_vol_hedged import smile
    s, t = smile(q, DAYS), op.table(q, expiry)
    strip = gv.legs_of("strip", t, s, 500.0)
    assert sum(n for _, _, n in strip) == pytest.approx(-2) and {r for r, _, _ in strip} == {"C", "P"}
    safe = gv.legs_of("protected", t, s, 500.0)
    assert [n for _, _, n in safe] == [-1, -1, 1, 1] and safe[2][1] > 500 > safe[3][1]


def test_account_size():
    t = pd.DataFrame([{"kind": "straddle", "spot": 100.0, "gain": [1.0, 3.0], "cost": [0.5, 0.5], "dates": list(DAYS[1:3])}])
    r = gv.account(t, 1.0, DAYS[:3])
    assert r.tolist() == pytest.approx([0, 0.5 / 100 / op.WEEKS_OPEN * 0.5, 0.5 / 100 / op.WEEKS_OPEN * 2.0])
