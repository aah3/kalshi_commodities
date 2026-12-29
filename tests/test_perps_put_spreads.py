"""Put spreads on made-up quotes. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import options as op, strategy_put_spreads as ps, strategy_vol_hedged as vh
from tests.test_perps_options import FRIDAYS, chain

DAYS = ps.first.calendar()


def test_strikes():
    s = vh.smile(chain(FRIDAYS[0], 100.0).assign(day=FRIDAYS[0]), FRIDAYS)
    s = s[(s["expiry"] == FRIDAYS[4]) & (s["right"] == "P")]
    sold, bought = ps.strikes_for(s)
    assert 95 <= sold <= 98 and 92 <= bought <= 95
    assert ps.strikes_for(s[s["strike"] > 99]) is None


def test_settlement():
    assert ps.settle(100, 95, 100.0, -0.1) == (0.0, 0.0, "lapsed")
    assert ps.settle(100, 95, 90.0, 0.1) == (5, 0.0, "full loss")
    paid, cost, how = ps.settle(100, 95, 98.0, -0.05)  # shares fall further before they can be sold
    assert (paid, cost, how) == (pytest.approx(100 - 98 * 0.95), 0.01, "assigned")


def sale(paid, how="lapsed"):
    return {"market": "SPY", "weeks": 2, "day": DAYS[0], "close": DAYS[2], "sold": 100.0, "bought": 95.0, "spot": 104.0, "credit": 1.0, "cross": 0.1,
            "marks": {DAYS[1]: 2.0}, "paid": paid, "share_cost": 0.0, "how": how, "vol": 15.0, "etf": 0.0, "tilt": 0.15}


def test_loss_is_capped_at_the_share_put_at_risk():
    for fill in ps.FILLS.values():
        result, trades = ps.simulate([sale(5.0, "full loss")], 2, fill)
        assert result.equity.iloc[-1] == pytest.approx(1e4 * (1 - ps.AT_RISK / 3 / 2))
        assert trades["result"].iloc[0] == pytest.approx(-1)


def test_win_keeps_the_credit_less_costs():
    result, _ = ps.simulate([sale(0.0)], 2, 1.0)
    got = 1.0 - 0.1 - 2 * op.FEE
    assert result.equity.iloc[-1] - 1e4 == pytest.approx(1e4 * ps.AT_RISK / 6 * got / (5 - got))
    middle, _ = ps.simulate([sale(0.0)], 2, 0.0)
    assert middle.equity.iloc[1] - 1e4 == pytest.approx(1e4 * ps.AT_RISK / 6 / (5 - 1 + 2 * op.FEE) * (1 - 2 * op.FEE - 2.0))


def test_volatility_groups_and_range():
    s = [{**sale(0.0), "day": d, "market": m, "vol": v} for m in ("SPY", "QQQ") for d, v in zip(DAYS[:100], np.random.default_rng(0).permutation(100))]
    t = ps.by_vol(s)
    g = t[t["volatility"] != "all"]
    assert (g["trades"] == 40).all() and g["vix_from"].tolist() == [0, 20, 40, 60, 80]
    days, widths = pd.Series(pd.date_range("2013-01-04", periods=400, freq="W-FRI")), []
    for seed in range(30):
        x = pd.Series(np.random.default_rng(seed).normal(1, 1, 400))
        low, high = ps.quarter_range(x, days, draws=500)
        assert low < x.mean() < high
        widths.append(high - low)
    assert np.mean(widths) == pytest.approx(0.196, rel=0.1)
