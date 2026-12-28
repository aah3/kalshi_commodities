import numpy as np
import pytest
from scipy.optimize import approx_fprime

from perps import gpr


def walk(n=160, seed=0):
    return 60 + np.cumsum(np.random.default_rng(seed).normal(0, 1, n))


def test_lagged_rows_use_only_earlier_prices():
    x, y = gpr.lagged(np.arange(10.0), 3)
    assert x[0].tolist() == [2, 1, 0] and y[0] == 3
    assert (x[:, 0] == y - 1).all() and len(y) == 7


@pytest.mark.parametrize("kernel", gpr.KERNELS)
@pytest.mark.parametrize("own", [False, True])
def test_slope_of_the_likelihood_is_right(kernel, own, monkeypatch):
    seen = {}

    def grab(fun, start, **kwargs):
        seen["fun"] = fun
        return type("Best", (), {"x": start, "fun": 0.0})

    monkeypatch.setattr(gpr, "minimize", grab)
    x, y = gpr.lagged(walk(60), 3)
    config = {"kernel": kernel, "own_scales": own, "basis": "linear", "standardize": True}
    theta = gpr.fit(x, y, config).theta + 0.1
    numeric = approx_fprime(theta, lambda t: seen["fun"](t)[0], 1e-6)
    assert seen["fun"](theta)[1] == pytest.approx(numeric, rel=1e-3, abs=1e-3)


def test_matches_the_textbook_formula():
    x, y = gpr.lagged(walk(50) - 60, 2)
    m = gpr.fit(x, y, {"kernel": "squared exponential", "own_scales": False, "basis": "none", "standardize": False})
    scale, height, noise = np.exp(m.theta)
    def k(a, b):
        return height**2 * np.exp(-((a[:, None] - b[None])**2).sum(2) / (2 * scale**2))
    by_hand = k(x[:5] + 0.3, x) @ np.linalg.solve(k(x, x) + noise**2 * np.eye(len(y)), y)
    assert m.predict(x[:5] + 0.3) == pytest.approx(by_hand, rel=1e-4)


def test_standardizing_changes_nothing_with_a_scale_for_each_input():
    x, y = gpr.lagged(walk(120), 3)
    base = {"kernel": "matern 5/2", "own_scales": True, "basis": "linear"}
    a, b = (gpr.fit(x, y, base | {"standardize": s}) for s in (False, True))
    assert a.likelihood == pytest.approx(b.likelihood, abs=0.01)
    assert a.predict(x) == pytest.approx(b.predict(x), abs=0.02)


def test_noise_is_not_hidden_in_the_kernel():
    """The first version added a share of the kernel's height to the noise, which drowned it."""
    x, y = gpr.lagged(walk(150), 2)
    m = gpr.fit(x, y, {"kernel": "matern 5/2", "own_scales": False, "basis": "none", "standardize": False})
    scale, height, noise = np.exp(m.theta)
    r = np.sqrt(5) * np.sqrt(((x[:, None] - x[None])**2).sum(2)) / scale
    k = height**2 * (1 + r + r**2 / 3) * np.exp(-r) + noise**2 * np.eye(len(y))
    by_hand = -0.5 * y @ np.linalg.solve(k, y) - 0.5 * np.linalg.slogdet(k)[1] - len(y) / 2 * np.log(2 * np.pi)
    assert m.likelihood == pytest.approx(by_hand, rel=1e-6)


def test_finds_a_pattern_that_is_there():
    rng, p = np.random.default_rng(1), [0.0, 0.0]
    for _ in range(700):
        p.append(0.6 * p[-1] - 0.5 * p[-2] + 2 * np.sin(p[-1]) + rng.normal(0, 0.3))
    x, y = gpr.lagged(np.array(p), 2)
    _, models = gpr.forward_folds(x[:500], y[:500], {"kernel": "matern 5/2", "own_scales": True, "basis": "constant", "standardize": True})
    guess = gpr.average(models[5:], x[500:])
    assert np.sqrt(np.mean((guess - y[500:])**2)) < 0.4 < np.std(y[500:])


def test_folds_never_train_on_what_they_are_judged_on(monkeypatch):
    sizes = []
    real = gpr.fit
    monkeypatch.setattr(gpr, "fit", lambda x, y, c, s: sizes.append(len(y)) or real(x, y, c, s))
    x, y = gpr.lagged(walk(120), 2)
    gpr.forward_folds(x, y, {"kernel": "exponential", "own_scales": False, "basis": "none", "standardize": False})
    assert len(sizes) == 10 and sizes == sorted(sizes) and sizes[-1] < len(y)


def scored(guess, actual, last):
    from perps import study_gpr

    days = np.arange("2022-04-06", "2024-01-01", dtype="datetime64[D]")[:len(actual)]
    import pandas as pd

    return study_gpr.compare(guess, pd.DataFrame({"actual": actual, "last": last, "same_before": last}, pd.DatetimeIndex(days)))


def test_no_change_and_perfect_forecasts_score_as_they_should():
    p = walk(401)
    same = scored(p[:-1], p[1:], p[:-1])
    assert same["error_removed"] == 0 and same["dm"] == 0 and "direction_right" not in same
    perfect = scored(p[1:], p[1:], p[:-1])
    assert perfect["error_removed"] == 1 and perfect["direction_right"] == 1 and perfect["dm_chance"] < 1e-6


def test_noise_added_to_no_change_is_not_called_better():
    p, rng = walk(401, 3), np.random.default_rng(4)
    row = scored(p[:-1] + rng.normal(0, 0.3, 400), p[1:], p[:-1])
    assert row["error_removed"] < 0 and row["dm_chance"] > 0.5
