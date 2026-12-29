"""Selling volatility on made-up prices. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import study_vol_selling as s


def days(n):
    return pd.date_range("2010-01-01", periods=n, freq="B", tz="UTC")


def test_straddle_keeps_the_premium_when_nothing_moves_and_loses_the_move():
    p, v = pd.Series(100.0, days(60)), pd.Series(20.0, days(60))
    flat = s.straddle(p, v)
    assert flat["kept"].iloc[0] == pytest.approx(0.9 * 0.79788 * 0.2 * np.sqrt(21 / 252), rel=1e-4)
    p.iloc[21:] = 80.0
    assert s.straddle(p, v)["kept"].iloc[0] == pytest.approx(flat["kept"].iloc[0] - 0.2)
    assert s.straddle(p, v)["kept"].iloc[-21:].isna().all()


def test_fairly_priced_straddle_earns_nothing():
    r = np.random.default_rng(0).normal(0, 0.2 / np.sqrt(252), 200_000)
    p = pd.Series(np.exp(np.cumsum(r - r.mean())), pd.RangeIndex(len(r)))
    k = s.straddle(p, pd.Series(20.0, p.index), 1.0)
    assert k["kept"].mean() == pytest.approx(0, abs=0.0015)


def test_later_vol_looks_only_ahead():
    r = np.r_[np.zeros(30), np.tile([0.01, -0.01], 30)]
    p = pd.Series(np.exp(np.cumsum(r)), days(90))
    v = s.later_vol(p)
    assert v.iloc[5] == pytest.approx(0) and v.iloc[29] == pytest.approx(0.01 * np.sqrt(252) * 100)
