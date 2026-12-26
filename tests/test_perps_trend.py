"""Strategy 1's signals, on made-up prices."""

import numpy as np
import pandas as pd
import pytest

from perps import trend
from perps.backtest import random_direction
from perps.stats import assert_causal


def days(close, freq="D", start="2020-01-01 21:00"):
    end = pd.date_range(start, periods=len(close), freq=freq, tz="UTC")
    close = np.asarray(close, dtype=float)
    return pd.DataFrame({"start": end - pd.Timedelta(days=1), "end": end, "open": close,
                         "high": close, "low": close, "close": close})


def noisy(n, seed=0, drift=0.0):
    return np.exp(np.cumsum(np.random.default_rng(seed).normal(drift, 0.02, n)))


def test_sign_averages_three_lookbacks_and_waits_for_a_year():
    close = np.r_[np.linspace(100, 200, 380), np.linspace(199, 170, 45)]
    sign = trend.trend_sign(days(close).set_index("end")["close"])
    assert sign.iloc[:365].isna().all()
    assert sign.iloc[379] == 1
    # Down over one month, up over twelve; three months ago was lower than 170 or not:
    three = np.sign(close[-1] - close[-1 - 91])
    assert sign.iloc[-1] == pytest.approx((-1 + three + 1) / 3)


def test_weights_give_each_market_equal_risk_on_fridays():
    data = {"KXBTCPERP": days(noisy(500, 1)), "KXETHPERP": days(noisy(500, 2) ** 2)}
    table = trend.trend_targets(data, long_only=True)
    assert set(table.index.dayofweek) == {4}
    vol = trend.yearly_vol(data["KXETHPERP"].set_index("end")["close"], 60)
    assert table["KXETHPERP"].iloc[-1] == pytest.approx(0.40 / vol[table.index[-1]] / 2)


def test_donchian_enters_on_a_new_high_and_leaves_at_the_middle():
    close = np.array([10, 9, 8, 9, 11, 12, 13, 12.5, 10.4, 10, 14.0])
    held = trend.donchian_position(close, 5)
    # In at 11 (five-day high).  At 13 the channel is 8 to 13, so the stop is 10.5.
    assert held.tolist() == [0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 1]


def test_donchian_is_long_or_flat_and_waits_for_the_longest_lookback():
    table = trend.donchian_targets({"KXBTCPERP": days(noisy(700, 3, 0.002))})
    assert table.index[0] == days(np.ones(700))["end"][360]
    assert (table.min() >= 0).all() and (table.max() <= 2).all()


@pytest.mark.parametrize("rule", [trend.trend_targets, trend.donchian_targets])
def test_signals_do_not_peek(rule):
    assert_causal(lambda f: rule({"KXBTCPERP": f}), days(noisy(900, 4)))


def test_random_direction_flips_whole_spells():
    table = pd.DataFrame({"X": [0.3, 0.2, 0.1, -0.1, -0.4]})
    out = random_direction(table, 0)
    assert out["X"].abs().tolist() == table["X"].abs().tolist()
    assert len(set(np.sign(out["X"][:3]))) == 1 and len(set(np.sign(out["X"][3:]))) == 1
