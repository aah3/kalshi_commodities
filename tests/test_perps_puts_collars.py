"""Puts and collars on made-up quotes. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import options as op, strategy_puts_collars as pc, strategy_vol_hedged as vh
from tests.test_perps_options import FRIDAYS, chain

DAYS = pc.first.calendar()


def test_strikes():
    c = chain(FRIDAYS[0], 100.0)
    t = op.table(c, FRIDAYS[4])
    s = vh.smile(c.assign(day=FRIDAYS[0]), FRIDAYS)
    s = s[s["expiry"] == FRIDAYS[4]]
    assert pc.legs_for("put", t, 100.2, s) == [("P", 100.0, -1)]
    (p, low, buy), (q, high, sell) = pc.legs_for("collar", t, 100.0, s)
    assert (p, buy, q, sell) == ("P", 1, "C", -1) and 95 <= low <= 98 and 102 <= high <= 105


def test_spike_is_seen_only_from_the_next_day_and_for_five_days():
    hit = pd.Series(False, index=pd.bdate_range("2020-01-01", periods=20))
    hit.iloc[8] = True
    assert not pc.after_spike(hit, hit.index[8]) and pc.after_spike(hit, hit.index[9])
    assert pc.after_spike(hit, hit.index[13]) and not pc.after_spike(hit, hit.index[14])


def test_one_package_at_a_time():
    s = [{"day": DAYS[i], "close": DAYS[i + 4], "market": "SPY", "spike": i != 5} for i in range(10)]
    assert [x["day"] for x in pc.only_spikes(s)] == [DAYS[0], DAYS[4], DAYS[8]]


def flat(kind, legs, credit, end):
    return {"market": "SPY", "bucket": kind, "kind": kind, "day": DAYS[0], "close": DAYS[2], "legs": legs, "spot": 100.0, "credit_mid": credit,
            "credit": credit - 0.05, "marks": [{"day": d, "mid": end, "paid": end + 0.05, "hedge": 0.0, "hedge_cost": 0.0} for d in DAYS[1:3]]}


def test_accounts_add_up():
    prices = pd.DataFrame(100.0, index=DAYS, columns=list(pc.MARKETS))
    put = flat("put", [("P", 100.0, -1)], 3.0, 1.0)
    result, _ = pc.simulate([put], 1.0, None, prices)
    assert result.equity.iloc[-1] - 1e4 == pytest.approx(1e4 / 3 / 100 * (2.0 - 0.1 - 2 * op.FEE))
    moves = pd.DataFrame(0.0, index=DAYS, columns=prices.columns)
    moves.loc[DAYS[1]] = 0.01
    free, _ = pc.simulate([put], 1.0, moves, prices, 0.0)
    assert free.equity.iloc[1] == pytest.approx(1e4 + 100 + 1e4 / 3 / 100 * 2.0)


def test_same_risk_holding():
    rng = np.random.default_rng(0)
    i = pd.date_range("2015-01-02", periods=300, freq="W-FRI", tz="UTC")
    etf = pd.Series(rng.normal(0.002, 0.02, 300), index=i)
    size, hold = pc.same_risk(etf / 2, etf)
    assert size == pytest.approx(0.5) and hold.to_numpy() == pytest.approx((etf / 2).to_numpy())
