"""The gasoline against crude signals, on made-up prices."""

import numpy as np
import pandas as pd
import pytest

from perps import gasoline
from perps.backtest import Market, bars_from_prices, run
from perps.stats import assert_causal


def prices(n=2600, seed=0, start="2010-01-01", gasoline_drift=None):
    end = pd.bdate_range(start, periods=n, tz="UTC") + pd.Timedelta(hours=21)
    moves = np.random.default_rng(seed).normal(0, 0.01, (n, 2))
    if gasoline_drift:
        moves[:, 0] += [gasoline_drift.get(m, 0.0) for m in end.month]
    return pd.DataFrame(np.exp(np.cumsum(moves, axis=0)), index=end, columns=[gasoline.GASOLINE, gasoline.WTI])


def held(side):
    """Calendar month in which each side is held."""
    months = (side.index.tz_localize(None).to_period("M") + 1).month
    return {int(m): set(side[months == m]) for m in sorted(set(months))}


def test_calendar_rules_hold_the_frozen_months():
    driving, teetor = (held(gasoline.sides(r, prices())) for r in "DT")
    assert {m for m, s in driving.items() if s == {1.0}} == {2, 3, 4}
    assert {m for m, s in driving.items() if s == {-1.0}} == {9, 10}
    assert {m for m, s in teetor.items() if s == {1.0}} == {11, 12}
    assert {m for m, s in teetor.items() if s == {-1.0}} == {5, 6}


def test_teetor_starts_after_publication():
    side = gasoline.sides("T", prices(start="2008-01-01"))
    assert str(side.index[0].date()) == "2009-02-27"


def test_past_years_need_five_and_find_a_planted_season():
    table = prices(gasoline_drift={3: 0.01, 9: -0.01})
    side = gasoline.sides("S", table)
    # January 2010 is partial, so the fifth full February is 2014 and the first call is for February 2015.
    assert str(side.index[0].date()) == "2015-01-30"
    months = held(side)
    assert months[3] == {1.0} and months[9] == {-1.0}


def test_legs_are_equal_opposite_and_capped():
    table = prices()
    weights = gasoline.targets(gasoline.sides("D", table), table)
    assert (weights.sum(axis=1).abs() < 1e-12).all()
    assert weights.abs().max().max() <= 1.0
    calm = gasoline.targets(pd.Series(1.0, index=table.index[[500]]), table)
    vol = (table.pct_change().iloc[:, 0] - table.pct_change().iloc[:, 1]).iloc[441:501].std() * np.sqrt(252)
    assert calm.iloc[0, 0] == pytest.approx(min(1.0, 0.20 / vol))


@pytest.mark.parametrize("rule", gasoline.RULES)
def test_signals_do_not_peek(rule):
    assert_causal(lambda f: gasoline.targets(gasoline.sides(rule, f), f), prices(), cuts=5)


def test_shifting_keeps_the_same_sides():
    side = gasoline.sides("D", prices())
    moved = gasoline.shifted(side, 1)
    assert sorted(moved) == sorted(side)
    assert moved.iloc[5] == side.iloc[4]


def test_a_rise_in_both_prices_earns_nothing():
    end = pd.bdate_range("2020-01-01", periods=10, tz="UTC") + pd.Timedelta(hours=21)
    close = np.r_[np.full(5, 100.0), np.full(5, 110.0)]
    day = pd.DataFrame({"start": end - pd.Timedelta(days=1), "end": end, "open": close, "high": close,
                        "low": close, "close": close})
    market = Market(bars_from_prices(day, 0.0), 0.0, 0.1)
    weights = pd.DataFrame({gasoline.GASOLINE: [1.0], gasoline.WTI: [-1.0]}, index=end[[1]])
    result = run({gasoline.GASOLINE: market, gasoline.WTI: market}, weights)
    assert result.equity.iloc[-1] == pytest.approx(10_000)
