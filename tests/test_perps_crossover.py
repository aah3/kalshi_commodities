"""Crossover and RSI signals on made-up prices. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import crossover


def prices(seed=3, n=900):
    end = pd.bdate_range("2015-01-01", periods=n, tz="UTC") + pd.Timedelta(hours=21)
    return pd.Series(100 * np.exp(np.random.default_rng(seed).normal(0, 0.02, n).cumsum()), end)


def test_rsi_by_hand_and_at_the_edges():
    close = pd.Series([10.0, 11, 10, 12, 11])
    # Averages over 2 days: up 0.5, down 0.5; then up 1.25, down 0.25; then up 0.625, down 0.625.
    assert crossover.rsi(close, 2).round(4).tolist()[2:] == [50.0, 83.3333, 50.0]
    assert crossover.rsi(close, 2).isna().tolist() == [True, True, False, False, False]
    assert crossover.rsi(pd.Series(np.arange(1.0, 30))).iloc[-1] == 100
    assert crossover.rsi(pd.Series(np.ones(30))).iloc[-1] == 50


def test_no_position_before_the_first_crossing():
    rising = pd.Series(np.arange(100.0, 300))
    assert crossover.crossed(rising).eq(0).all()
    turned = pd.concat([rising, pd.Series(np.arange(299.0, 199, -1))], ignore_index=True)
    side = crossover.crossed(turned)
    assert set(side) == {0.0, -1.0} and side.iloc[-1] == -1


def test_baseline_is_always_in_after_the_first_crossing():
    close = prices()
    side = crossover.position(close, "M")
    after = side[side.ne(0).cummax()]
    assert after.ne(0).all()
    gap = close.rolling(20).mean() - close.rolling(50).mean()
    assert (np.sign(gap[after.index]) == after).all()


@pytest.mark.parametrize("rule", ["C", "L", "P"])
def test_rsi_only_delays_an_entry(rule):
    close = prices()
    base, side, strength = crossover.position(close, "M"), crossover.position(close, rule), crossover.rsi(close)
    assert ((side == base) | (side == 0)).all()
    opened = side.ne(0) & side.ne(side.shift())
    mine = 50 + side * (strength - 50)
    assert {"C": mine > 50, "L": mine < 70, "P": mine < 50}[rule][opened].all()
    # Once open, it closes only when the averages cross.
    closed = side.eq(0) & side.shift().ne(0) & side.shift().notna()
    assert base.ne(base.shift())[closed].all()


def test_waiting_a_fixed_number_of_days():
    base, late = crossover.position(prices(), "M"), crossover.position(prices(), "M", late=5)
    leg = base.ne(base.shift()).cumsum()
    day = base.groupby(leg).cumcount()
    assert late[day < 5].eq(0).all() and late[day >= 5].eq(base[day >= 5]).all()


def test_no_signal_changes_when_later_prices_are_removed():
    close = prices()
    for rule in crossover.RULES:
        pd.testing.assert_series_equal(crossover.position(close, rule)[:600], crossover.position(close[:600], rule))


def test_orders_only_on_a_change_and_risk_split_over_ready_markets():
    a, b = prices(1), prices(2)[400:]
    days = {k: pd.DataFrame({"end": s.index, "close": s.to_numpy()}) for k, s in {"A": a, "B": b}.items()}
    sides = {k: crossover.position(s, "M") for k, s in {"A": a, "B": b}.items()}
    table = crossover.targets(sides, days)
    assert table["A"].notna().sum() == (sides["A"] != sides["A"].shift(fill_value=0)).sum()
    vol = np.log(a).diff().rolling(60).std() * np.sqrt(252)
    first, last = table["A"].first_valid_index(), table["A"].last_valid_index()
    assert abs(table.at[first, "A"]) == pytest.approx(0.4 / vol[first])
    assert abs(table.at[last, "A"]) == pytest.approx(0.4 / vol[last] / 2)
