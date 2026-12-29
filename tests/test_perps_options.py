"""Option selling on made-up quotes. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import options as op, strategy_vol_selling as sv

FRIDAYS = pd.date_range("2020-01-03", periods=30, freq="W-FRI")


def chain(day, spot, sd=0.05, half=0.01, expiries=None):
    rows = []
    for e in expiries if expiries is not None else FRIDAYS:
        if e < day:
            continue
        k = np.arange(60.0, 141.0)
        s = max(sd * np.sqrt(max((e - day).days, 0) / 28), 1e-4)
        for right in "CP":
            p = op.black(spot, k, np.full(len(k), s), np.full(len(k), right == "C"))[0]
            rows.append(pd.DataFrame({"expiry": e, "right": right, "strike": k, "bid": np.maximum(p - half, 0).round(4), "ask": p + half}))
    return pd.concat(rows, ignore_index=True)


def test_parse_osi_name():
    row = op.parse(pd.Series(["USO   200605C00026500"])).iloc[0]
    assert tuple(row) == ("USO", pd.Timestamp("2020-06-05"), "C", 26.5)


def test_expiry_nearest_thirty_days_and_saturday_dates():
    day = FRIDAYS[0]
    assert op.expiry_for(day, FRIDAYS.to_numpy(), FRIDAYS)[0] == day + pd.Timedelta(days=28)
    saturday = day + pd.Timedelta(days=29)
    assert op.expiry_for(day, np.array([saturday]), FRIDAYS) == (saturday, day + pd.Timedelta(days=28))
    assert op.expiry_for(day, np.array([day + pd.Timedelta(days=26)]), FRIDAYS) is None  # a Wednesday


def test_forward_and_delta():
    t = op.table(chain(FRIDAYS[0], 100.4), FRIDAYS[4])
    assert op.forward(t) == pytest.approx(100.4, abs=0.02)
    k = np.array([95.0, 105.0])
    call = np.array([False, True])
    price, delta = op.black(100, k, np.array([0.05, 0.05]), call)
    assert op.deltas(100, k, price, call) == pytest.approx(delta, abs=1e-4)


def test_straddle_and_condor_legs_and_costs():
    c = chain(FRIDAYS[0], 100.0)
    s = op.sell("straddle", "X", FRIDAYS[0], c, FRIDAYS)
    assert s.legs == [("C", 100.0, -1), ("P", 100.0, -1)] and s.mid - s.credit == pytest.approx(0.02, abs=1e-3)
    i = op.sell("condor", "X", FRIDAYS[0], c, FRIDAYS)
    strikes = {(r, side): k for r, k, side in i.legs}
    assert strikes["P", 1] < strikes["P", -1] < 100 < strikes["C", -1] < strikes["C", 1]
    assert 0 < i.credit < i.mid


def test_closing_value():
    c = chain(FRIDAYS[0], 100.0)
    s = op.sell("straddle", "X", FRIDAYS[0], c, FRIDAYS)
    end = op.table(chain(s.close, 90.0), s.expiry)
    mid, paid, bad = op.value(s, end, 90.0, True)
    assert mid == pytest.approx(10, abs=0.02) and paid == pytest.approx(10.01, abs=0.02) and bad == 0
    mid, paid, bad = op.value(s, pd.DataFrame(), 90.0, True)
    assert paid == pytest.approx(10.09) and bad == 1  # no quote: worth plus a penalty


def test_condor_loss_is_capped():
    i = op.sell("condor", "X", FRIDAYS[0], chain(FRIDAYS[0], 100.0), FRIDAYS)
    k = {(r, side): x for r, x, side in i.legs}
    paid = op.value(i, op.table(chain(i.close, 65.0), i.expiry), 65.0, True)[1]
    assert paid == pytest.approx(k["P", -1] - k["P", 1], abs=0.05)


def test_bad_quote_is_skipped():
    c = chain(FRIDAYS[0], 100.0)
    c["bid"] = c["ask"] * 0.3
    assert op.sell("straddle", "X", FRIDAYS[0], c, FRIDAYS) in ("bad quote", "no strikes")


def test_account_adds_up(monkeypatch):
    monkeypatch.setattr(sv, "calendar", lambda: FRIDAYS)
    s = {"market": "X", "day": FRIDAYS[0], "close": FRIDAYS[2], "spot": 100.0, "credit_mid": 4.0, "credit": 3.9,
         "marks": [{"day": FRIDAYS[1], "mid": 6.0, "paid": 6.1}, {"day": FRIDAYS[2], "mid": 1.0, "paid": 1.1}]}
    result, trades = sv.simulate("straddle", [s], 1)
    units = 10_000 / op.WEEKS_OPEN / 100
    fee = 2 * op.FEE
    e = result.equity
    assert e.iloc[0] == pytest.approx(10_000 - units * (0.1 + fee))
    assert e.iloc[1] == pytest.approx(10_000 + units * (3.9 - fee - 6.0))
    assert e.iloc[-1] == pytest.approx(10_000 + units * (3.9 - 1.1 - 2 * fee))
    assert trades["result_pct"].iloc[0] == pytest.approx(3.9 - 1.1 - 2 * fee)


def test_short_days():
    assert sv.moment(pd.Timestamp("2020-11-27")).hour == 17 and sv.moment(pd.Timestamp("2020-07-10")).hour == 19
