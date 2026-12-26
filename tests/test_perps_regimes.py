"""The Markov switching model, on made-up changes with known regimes."""

import numpy as np
import pandas as pd
import pytest

from perps import regimes
from perps.strategy_ovx_markov import contrast, follow_sides, follow_targets


def made_up(n=3000, seed=0, stay=(0.98, 0.94), spread=(2.0, 7.0), mean=(-0.3, 0.8)):
    rng = np.random.default_rng(seed)
    state, states = 0, []
    for _ in range(n):
        state = state if rng.random() < stay[state] else 1 - state
        states.append(state)
    states = np.array(states)
    index = pd.bdate_range("2010-01-01", periods=n, tz="UTC") + pd.Timedelta(hours=21)
    return pd.Series(rng.normal(np.take(mean, states), np.take(spread, states)), index=index), states


def test_recovers_the_regimes_it_was_made_from():
    x, states = made_up()
    model = regimes.fit(x.to_numpy(), None)
    assert model.spread[0] == pytest.approx([2.0, 7.0], rel=0.1)
    assert model.stay[0] == pytest.approx([0.98, 0.94], abs=0.02)
    stressed = regimes.filtered(x.to_numpy(), model, None)[0] > 0.5
    assert (stressed == states).mean() > 0.9


def test_one_crash_day_does_not_take_over_the_fat_tailed_model():
    x, _ = made_up()
    shocked = x.copy()
    shocked.iloc[1500] = 100.0
    before, after = (regimes.fit(s.to_numpy()).spread[0, 1] for s in (x, shocked))
    assert after == pytest.approx(before, rel=0.1)


def test_live_chance_never_uses_later_days():
    x, _ = made_up(900)
    full = regimes.live(x, window=400)
    for cut in (600, 750):
        part = regimes.live(x.iloc[:cut], window=400)
        pd.testing.assert_frame_equal(part, full.loc[: part.index[-1]])
    assert full.index[0] > x.index[399]


def test_contrast_finds_a_planted_gap_and_not_a_missing_one():
    index = pd.date_range("2012-01-01", periods=3000, tz="UTC")
    rng = np.random.default_rng(1)
    stress = pd.Series(rng.random(3000) < 0.4, index=index)
    noise = pd.Series(rng.normal(0, 0.01, 3000), index=index)
    found = contrast(noise + 0.002 * stress, stress)
    assert found["gap_low95"] > 0 and found["gap"] == pytest.approx(20, abs=8)
    nothing = contrast(noise, stress)
    assert nothing["gap_low95"] < 0 < nothing["gap_high95"]


def test_spikes_only_is_flat_on_calm_days_and_follows_each_market():
    end = pd.bdate_range("2020-01-01", periods=120, tz="UTC") + pd.Timedelta(hours=21)
    steps = np.tile([0.012, -0.008], 60)

    def frame(sign):
        close = np.exp(np.cumsum(sign * steps))
        return pd.DataFrame({"start": end - pd.Timedelta(days=1), "end": end, "open": close, "high": close,
                             "low": close, "close": close})

    days = {"KXWTIFUTURE": frame(1), "KXBRENTFUTURE": frame(-1)}
    stress = pd.Series(np.arange(120) >= 100, index=end)
    sides = follow_sides("spikes only", stress, days)
    assert (sides.iloc[30:100] == 0).all(axis=None)
    assert sides.iloc[-1].tolist() == [1, -1]
    weights = follow_targets(sides, days).ffill()
    assert weights.iloc[-1, 0] > 0 > weights.iloc[-1, 1]
    assert (follow_sides("always", stress, days).iloc[50] == [1, -1]).all()
