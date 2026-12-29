"""Volatility shocks on made-up prices. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import vol_shock as v


def series(changes):
    days = pd.date_range("2010-01-01", periods=len(changes), freq="B", tz="UTC")
    return pd.Series(100 * np.exp(np.cumsum(changes)), days)


def pair(n=400, seed=0):
    rng = np.random.default_rng(seed)
    return rng.normal(0, 0.01, n), rng.normal(0, 0.04, n)


def test_shock_needs_both_legs_and_is_not_repeated_within_ten_days():
    r, dv = (x * 0.1 for x in pair())
    for t in (100, 105, 200):
        r[t], dv[t] = -0.05, 0.3
    r[300] = -0.05  # volatility quiet
    dv[350] = 0.3  # price quiet
    found = v.shocks(series(r), series(dv))
    assert {100, 200} <= set(found) and not {105, 300, 350} & set(found)
    assert 300 in v.quiet_falls(series(r), series(dv))


def test_shock_uses_nothing_later():
    r, dv = pair(seed=3)
    full = v.shocks(series(r), series(dv))
    cut = v.shocks(series(r[:250]), series(dv[:250]))
    assert len(full) and list(cut) == [t for t in full if t < 250]


def test_turned_waits_for_a_third_of_the_highest_rise():
    vol = pd.Series(np.exp([0, 0, 0.3, 0.6, 0.5, 0.39, 0.1] + [0.1] * 30))
    assert list(v.turned(vol, np.array([2]))) == [5]  # a third of 0.6 is given back at 0.4
    assert len(v.turned(pd.Series(np.exp(np.r_[0, np.full(40, 0.3)])), np.array([1]))) == 0


def test_ahead_and_recovery():
    p = pd.Series([100.0, 90, 95, 101, 80, 80, 80])
    assert v.ahead(p, 2)[1] == pytest.approx(101 / 90 - 1)
    days = v.recovery(p.to_numpy(), np.array([1, 3]), np.log(np.array([100 / 90, 1.2])), 3)
    assert days[0] == 2 and np.isinf(days[1])


def test_luck_test_finds_a_planted_rebound_and_nothing_in_noise():
    r, dv = pair(4000, 5)
    at = np.arange(100, 3900, 80)
    planted = r.copy()
    planted[at + 1] += 0.02
    shifts = np.r_[0, np.random.default_rng(1).integers(252, 3700, 500)]
    vol = pd.Series(16.0, series(r).index)
    z = []
    for x in (r, planted):
        s = v.event_stat(v.per_risk(series(x), vol, 1).to_numpy(), at, shifts)
        z.append((s[0] - s[1:].mean()) / s[1:].std())
    assert abs(z[0]) < 2.5 and z[1] > 5  # a slide of 80 days lands on the planted days again


def test_rank_stat_unshifted_matches_plain_rank_correlation():
    x, y = pair(500, 7)
    y = np.where(np.arange(500) > 480, np.nan, y + x)
    want = pd.Series(x[:481]).corr(pd.Series(y[:481]), method="spearman")
    assert v.rank_stat(y, x, np.array([0]))[0] == pytest.approx(want, abs=0.01)


def test_half_life():
    rng, x = np.random.default_rng(2), [0.0]
    for e in rng.normal(0, 0.05, 40000):
        x.append(0.97 * x[-1] + e)
    assert v.half_life(pd.Series(20 * np.exp(x))) == pytest.approx(np.log(0.5) / np.log(0.97), rel=0.15)
