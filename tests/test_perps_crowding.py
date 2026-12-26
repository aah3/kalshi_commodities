"""Signals against crowded crypto, on made-up funding."""

import numpy as np
import pandas as pd
import pytest

from perps import crowding
from perps.backtest import Market, bars_from_prices, run
from perps.stats import assert_causal, trade_table

EIGHT = pd.Timedelta(hours=8)


def rates(values):
    return pd.Series(values, index=pd.date_range("2020-01-01", periods=len(values), freq="8h", tz="UTC"), dtype=float)


def noise(n, seed=0):
    return np.random.default_rng(seed).normal(0, 1e-4, n)


def test_rank_counts_ties_as_half_and_leaves_itself_out():
    r = crowding.rank(rates([1, 2, 2, 3, 2]), pd.Timedelta(days=9), 4)
    assert r.iloc[:4].isna().all()
    assert r.iloc[4] == pytest.approx((1 + 2 / 2) / 4)


def test_rank_forgets_old_values():
    r = crowding.rank(rates([9, 9, 1, 1, 5]), 2 * EIGHT, 2)
    assert r.iloc[4] == 1.0  # only the two ones are still in the window


def test_high_funding_is_sold_for_24_hours():
    x = np.tile([0.0, 1.0, 2.0, 3.0, 4.0], 100)
    x[400:] = 2.0
    x[450], x[470] = 9.0, -9.0
    side = crowding.day_side(rates(x)).to_numpy()[450 - 300 :]
    assert side[:4].tolist() == [-1, -1, -1, 0]
    assert side[20:24].tolist() == [1, 1, 1, 0]


def test_a_new_extreme_takes_over():
    x = np.tile([0.0, 1.0, 2.0, 3.0, 4.0], 100)
    x[400:] = 2.0
    x[450], x[451] = 9.0, -9.0
    side = crowding.day_side(rates(x)).to_numpy()[450 - 300 :]
    assert side[:5].tolist() == [-1, 1, 1, 1, 0]


def test_a_crowded_week_is_sold_until_normal():
    x = noise(1500)
    x[1300:1340] += 0.01
    side = crowding.week_side(rates(x))
    during = side[(side.index >= rates(x).index[1305]) & (side.index <= rates(x).index[1339])]
    assert (during == -1).all()
    # Out once the crowded week has left the average and it falls to the middle.
    after = side[side.index > rates(x).index[1361]]
    assert (after == 0).any()


@pytest.mark.parametrize("rule", crowding.RULES)
def test_signals_do_not_peek(rule):
    frame = pd.DataFrame({t: rates(noise(2400, i)) for i, t in enumerate(crowding.MARKETS)})
    assert_causal(lambda f: crowding.sides(rule, dict(f.items())), frame, cuts=4)


def test_orders_wait_an_hour_and_touch_only_the_coin_that_changed():
    side = pd.DataFrame({"A": [0.0, 1, 1, 0], "B": [0.0, 0, -1, -1]}, index=rates(range(4)).index)
    orders = crowding.targets(side)
    assert orders.index.tolist() == (side.index + pd.Timedelta(hours=1)).tolist()
    assert orders["A"].iloc[1] == 0.5 and np.isnan(orders["B"].iloc[1])
    assert np.isnan(orders["A"].iloc[2]) and orders["B"].iloc[2] == -0.5


def test_a_planted_edge_is_found_and_costs_are_right():
    n = 1000
    x = noise(n, 3)
    side = crowding.day_side(rates(x))
    hours = pd.date_range("2020-01-01", periods=n * 8, freq="h", tz="UTC")
    held = side.reindex(hours - pd.Timedelta(hours=1), method="ffill").fillna(0).to_numpy()
    close = 100 * np.exp(np.cumsum(held * 1e-4))
    opens = np.r_[100, close[:-1]]
    prices = pd.DataFrame({"start": hours, "end": hours + pd.Timedelta(hours=1), "open": opens, "close": close,
                           "low": np.minimum(opens, close), "high": np.maximum(opens, close)})
    market = Market(bars_from_prices(prices, 2.0), 12, 0.1)
    trades = trade_table(run({"A": market}, crowding.targets(side.to_frame("A"))))
    assert len(trades) > 50
    assert (trades["gross_bp"] > 0).all()  # a newer extreme can end a trade early
    assert trades["gross_bp"].median() == pytest.approx(24, abs=0.1)  # 24 hours at 1 bp an hour
    assert trades["cost_bp"].between(25, 27).all()
