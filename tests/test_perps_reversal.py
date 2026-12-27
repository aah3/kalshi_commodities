import numpy as np
import pytest

from perps import reversal
from perps.reversal import Series


def made(returns, slot=None, **kwargs):
    n = len(returns)
    slot = np.arange(n) if slot is None else slot
    time = np.datetime64("2020-01-01", "ns") + slot * np.timedelta64(1, "h")
    return Series("x", "energy", slot, time, np.exp(np.cumsum(returns)), 50, **kwargs)


def noise(n, seed=0):
    return np.random.default_rng(seed).normal(0, 0.01, n)


def test_finds_reversal_and_momentum_of_known_size():
    e = noise(60_000)
    assert reversal.measure(made(e[1:] - 0.5 * e[:-1]), [1])[0] == pytest.approx(0.4, abs=0.02)
    assert reversal.measure(made(e[1:] + 0.5 * e[:-1]), [1])[0] == pytest.approx(-0.4, abs=0.02)


def test_skipping_a_bar_removes_bid_ask_bounce():
    bounce = np.random.default_rng(1).choice([-1, 1], 60_001) * 0.01
    s = made(noise(60_000) + np.diff(bounce))
    assert reversal.measure(s, [1])[0] > 0.2
    assert abs(reversal.measure(s, [1], skip=1)[0]) < 0.02


def test_windows_touching_a_gap_are_dropped():
    path = np.array([0, 1, 0, np.nan, 5, 6, 5.5, 7, 6], dtype=np.float32)
    past, ahead = np.array([1, 1, -0.5, 1.5]), np.array([-1, -0.5, 1.5, -1])
    assert reversal.given_back(path, 1) == pytest.approx(-np.corrcoef(past, ahead)[0, 1])


def test_random_walk_is_rarely_called_out_and_real_reversal_is():
    def lowest(returns):
        s, cal = made(returns), None
        cal = s.time
        null = reversal.measure(s, [1, 5, 20], reversal.flips(cal, range(200)))
        return reversal.chances(reversal.measure(s, [1, 5, 20]), null)[2].min()

    assert sum(lowest(noise(1500, seed)) < 0.05 for seed in range(20)) <= 4
    e = noise(3001, 5)
    assert lowest(e[1:] - 0.5 * e[:-1]) < 0.01


def test_volatility_uses_only_the_past():
    r = noise(500)
    changed = r.copy()
    changed[400:] *= 9
    np.testing.assert_allclose(made(r).scaled()[:400], made(changed).scaled()[:400])


def test_bets_gain_when_the_next_move_reverses():
    r = np.zeros(200)
    r[100], r[102] = 0.02, -0.01
    r[:100] = noise(100) * 0.01
    s = made(r, round_trip=8.0)
    b = reversal.bets(s, 1, 1).set_index("slot")
    assert b.at[100, "gross"] == pytest.approx(-(np.exp(-0.01) - 1) * 1e4)
    assert b.at[100, "cost"] == 8.0


def test_contract_change_is_not_a_return():
    s = made(noise(100), fresh=np.arange(100) == 60)
    assert s.steps()[60] == 0 and s.scaled()[60] == 0
