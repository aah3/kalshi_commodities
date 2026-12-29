"""Hedged option selling on made-up quotes. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import options as op, strategy_vol_hedged as vh
from tests.test_perps_options import FRIDAYS, chain

YEAR_VOL = 0.05 / np.sqrt(28 / 365)


def test_smile_recovers_volatility():
    s = vh.smile(chain(FRIDAYS[0], 100.4).assign(day=FRIDAYS[0]), FRIDAYS)
    near = s[(s["expiry"] == FRIDAYS[4]) & s["strike"].between(92, 109)]
    assert near["iv"].to_numpy() == pytest.approx(YEAR_VOL, rel=0.03)
    assert (near.loc[near["strike"] < 100, "right"] == "P").all() and near["forward"].iloc[0] == pytest.approx(100.4, abs=0.02)


def sold(path, vol, legs):
    """Average hedged result a share when the ETF follows ``path`` and options are priced at ``vol``."""
    weeks = list(FRIDAYS[:5])
    sale = op.Sale("X", weeks[0], weeks[4], weeks[4], legs, 100.0, 0.0, 0.0)
    vols = {w: (path[w], {k: vol for _, k, _ in legs}) for w in weeks}
    gain, cost = vh.hedge(sale, vols, path / 100, path, weeks)
    k, side, call = (np.array(x) for x in ([a[1] for a in legs], [a[2] for a in legs], [a[0] == "C" for a in legs]))
    credit = -(side * op.black(100.0, k, np.full(len(k), vol * np.sqrt(28 / 365)), call)[0]).sum()
    end = -sum(s * op.worth(r, x, path.iloc[-1]) for r, x, s in legs)
    return credit - end + sum(gain.values()), sum(cost.values())


def test_hedge_earns_only_the_gap_between_implied_and_real_volatility():
    days = pd.bdate_range(FRIDAYS[0], FRIDAYS[4])
    rng = np.random.default_rng(1)
    legs = [("C", 100.0, -1), ("P", 100.0, -1)]
    same, dear = [], []
    for _ in range(600):
        step = np.diff([(d - days[0]).days for d in days]) / 365
        path = pd.Series(100 * np.exp(np.r_[0, np.cumsum(rng.normal(-0.02 * step, 0.2 * np.sqrt(step)))]), index=days)
        a, cost = sold(path, 0.2, legs)
        same.append(a)
        dear.append(sold(path, 0.25, legs)[0])
        assert 0 < cost < 0.1
    assert abs(np.mean(same)) < 4 * np.std(same) / np.sqrt(600)
    assert np.std(same) < 1.4  # unhedged it is about 3.3
    assert np.mean(dear) == pytest.approx(2 * 0.3989 * 100 * 0.05 * np.sqrt(28 / 365), rel=0.12)


def test_hedge_sign():
    days = pd.bdate_range(FRIDAYS[0], FRIDAYS[4])
    path = pd.Series(np.linspace(100, 120, len(days)), index=days)
    made, _ = sold(path, 0.2, [("C", 100.0, -1)])
    assert abs(made) < 2  # without the hedge it loses about 18


def test_scores_use_only_earlier_weeks_and_one_pick_an_etf():
    days = pd.date_range("2015-01-02", periods=60, freq="W-FRI")
    rng = np.random.default_rng(0)
    f = pd.DataFrame([{"day": d, "market": m, "bucket": b, "iv": rng.random(), "dear": 1 + rng.random()}
                      for d in days for m in vh.ALL for b in vh.BUCKETS])
    full = vh.score(f)
    early = vh.score(f[f["day"] <= days[40]])
    a = full[full["day"] <= days[40]].set_index(["day", "market", "bucket"])["unusual"].sort_index()
    pd.testing.assert_series_equal(a, early.set_index(["day", "market", "bucket"])["unusual"].sort_index())
    p = vh.pick(full, "iv")
    assert (p.groupby("day").size() == 3).all() and not p.duplicated(["day", "market"]).any()
    assert p[p["day"] == days[0]]["iv"].max() == f[f["day"] == days[0]]["iv"].max()


def test_fair_volatility_ignores_today():
    x = pd.Series(np.exp(np.cumsum(np.random.default_rng(0).normal(0, 0.01, 400))), index=pd.bdate_range("2015-01-01", periods=400))
    y = x.copy()
    y.iloc[-1] *= 2
    assert vh.fair(x).iloc[-1] == vh.fair(y).iloc[-1] == pytest.approx(0.16, abs=0.03)


def test_account_adds_up():
    marks = [{"day": d, "mid": 2.0, "paid": 2.1, "hedge": 0.5, "hedge_cost": 0.01} for d in vh.first.calendar()[1:5]]
    s = {"market": "SPY", "bucket": "straddle", "day": vh.first.calendar()[0], "close": marks[-1]["day"], "legs": [("C", 100.0, -1)],
         "spot": 100.0, "credit_mid": 3.0, "credit": 2.9, "marks": marks}
    result, trades = vh.simulate([s], 1.0, 1)
    made = 3.0 - 2.0 + 2.0 - 0.1 - 0.1 - 2 * op.FEE - 0.04
    assert trades["result_pct"].iloc[0] == pytest.approx(made)
    assert result.equity.iloc[-1] - 1e4 == pytest.approx(1e4 / op.WEEKS_OPEN / 100 * made)
