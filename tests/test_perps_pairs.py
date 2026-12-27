"""Cointegration and copula signals, on made-up prices."""

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from perps import pairs, strategy_pairs
from perps.backtest import Market, bars_from_prices, run
from perps.stats import assert_causal


def stamps(n):
    return pd.bdate_range("2020-01-01", periods=n, tz="UTC") + pd.Timedelta(hours=21)


def linked(n=900, seed=1, hedge=0.5, half_life=10):
    """Two markets tied together: log(a) = hedge x log(b) + a gap that fades."""
    rng = np.random.default_rng(seed)
    b = np.cumsum(rng.normal(0, 0.02, n))
    gap, keep = np.zeros(n), 0.5 ** (1 / half_life)
    for i in range(1, n):
        gap[i] = keep * gap[i - 1] + rng.normal(0, 0.01)
    return pd.DataFrame({"a": np.exp(hedge * b + gap), "b": np.exp(b)}, index=stamps(n))


def test_link_finds_the_hedge_ratio():
    link = pairs.fit_link(linked().iloc[:500])
    assert link.tradable and link.hedge == pytest.approx(0.5, abs=0.05)


def test_unrelated_markets_are_mostly_left_alone():
    rng = np.random.default_rng(3)
    walks = [pd.DataFrame(np.exp(np.cumsum(rng.normal(0, 0.02, (252, 2)), axis=0))) for _ in range(100)]
    assert sum(pairs.fit_link(w).pvalue < pairs.SIGNIFICANCE for w in walks) <= 12


@pytest.mark.parametrize("family,params", [("Student t", (0.7, 5.0)), ("Clayton", (2.0,)), ("rotated Clayton", (2.0,)),
                                           ("Gumbel", (2.0,)), ("rotated Gumbel", (2.0,))])
def test_conditional_chance_matches_the_density(family, params):
    # P(U <= 0.4 | V = v) is the density summed over u from 0 to 0.4.
    step = 1e-5
    u = np.arange(step / 2, 0.4, step)
    for v in (0.2, 0.8):
        if family == "Student t":
            density = np.exp(pairs._t_density(u, np.full_like(u, v), *params))
        else:
            log_density, _, _, rotated = pairs.ONE_NUMBER[family]
            density = np.exp(log_density(1 - u, np.full_like(u, 1 - v), *params) if rotated
                             else log_density(u, np.full_like(u, v), *params))
        assert pairs.given(family, params, np.array([0.4]), np.array([v]))[0] == pytest.approx(density.sum() * step, abs=2e-3)


def test_copula_fit_recovers_a_student_t():
    xy = stats.multivariate_t([0, 0], [[1, 0.8], [0.8, 1]], df=4, seed=0).rvs(3000)
    family, (rho, nu) = pairs.fit_copula(*stats.t.cdf(xy, 4).T)
    assert family == "Student t"
    assert rho == pytest.approx(0.8, abs=0.03) and 3 < nu < 6


def test_copula_fit_recovers_a_clayton():
    rng = np.random.default_rng(0)
    v, w = rng.uniform(size=(2, 3000))
    u = ((w ** (-2 / 3) - 1) * v**-2 + 1) ** -0.5  # Clayton with parameter 2
    family, (a,) = pairs.fit_copula(u, v)
    assert family == "Clayton" and a == pytest.approx(2, abs=0.2)


def test_indexes_open_together_and_close_together():
    first = np.array([0.4, 0.6, 0.6, 0.2, -0.1, -0.1, -0.6])
    second = np.array([-0.6, -0.4, -0.6, 0.1, -0.1, 0.1, 0.6])
    assert pairs.index_side(first, second).tolist() == [0, 0, -1, -1, -1, 0, 1]


def test_the_dear_market_is_sold():
    n = 420
    rng = np.random.default_rng(5)
    base = np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    noise = np.exp(rng.normal(0, 0.003, n))
    # From month 13 the first market climbs steadily against the second.
    lift = np.exp(np.clip(np.arange(n) - 270, 0, None) * 0.004)
    prices = pd.DataFrame({"a": base * noise * lift, "b": base}, index=stamps(n))
    for method in pairs.METHODS:
        side = pairs.book(method, prices.iloc[:262], prices.iloc[262:390])[0]
        assert side.min() == -1 and side[40] == -1


@pytest.mark.parametrize("method", pairs.METHODS)
def test_signals_do_not_peek(method):
    prices = linked(560, seed=2)
    assert_causal(lambda f: pairs.weights(method, f)[0], prices, cuts=4)


@pytest.mark.parametrize("method", pairs.METHODS)
def test_a_pair_that_really_comes_back_makes_money(method):
    prices = linked(1300, seed=4, half_life=8)
    table = pairs.targets({"p": pairs.weights(method, prices)[0]})
    end = prices.index
    markets = {}
    for m in prices:
        c = prices[m].to_numpy()
        days = pd.DataFrame({"start": end - pd.Timedelta(days=1), "end": end, "open": c, "low": c, "high": c, "close": c})
        markets[m] = Market(bars_from_prices(days, 2.0), 1.0, 0.05)
    assert run(markets, table).equity.iloc[-1] > 10_500


def test_money_is_split_over_running_pairs_and_shared_legs_net():
    index = stamps(4)
    one = pd.DataFrame({"a": [0.5, 0.5, 0.0, 0.0], "b": [-0.5, -0.5, 0.0, 0.0]}, index=index)
    two = pd.DataFrame({"c": [0.5, 0.5], "b": [-0.5, 0.5]}, index=index[2:])
    out = pairs.targets({"one": one, "two": two})
    assert out.loc[index[0]].to_dict() == pytest.approx({"a": 0.5, "b": -0.5, "c": 0.0})
    assert index[1] not in out.index  # nothing changed, no order
    assert out.loc[index[2]].to_dict() == pytest.approx({"a": 0.0, "b": -0.25, "c": 0.25})
    assert out.loc[index[3], "b"] == pytest.approx(0.25) and np.isnan(out.loc[index[3], "c"])


def test_quoted_price_follows_the_contract_held():
    days = stamps(5)
    settle = pd.DataFrame({7: [10.0, 11, 12, 13, 14], 8: [20.0, 21, 22, 23, 24]}, index=days)
    # Contract 7 chosen on the first day, 8 on the third; each is bought a day later.
    out = pairs.quoted(settle, pd.Series([7, 8], index=days[[0, 2]]))
    assert out.tolist() == [11, 12, 23, 24] and out.index[0] == days[1]


def test_quoted_rule_learns_from_everything_before():
    prices = linked(1000, seed=7)
    fits = pairs.weights("Q", prices)[1]
    assert fits["begin"].iloc[0] == "2023-01"
    month = prices.index.tz_localize(None).to_period("M")
    assert fits["hedge"].iloc[1] == pytest.approx(pairs.fit_link(prices[month < pd.Period("2023-02")]).hedge)


def test_random_side_flips_both_legs():
    weight = pairs.weights("I", linked(900, seed=6))[0]
    flipped = pairs.random_side(weight, 1)
    ratio = (flipped / weight.where(weight != 0)).dropna()
    assert (ratio["a"] == ratio["b"]).all() and set(ratio["a"].round(9)) == {-1.0, 1.0}


def test_trades_are_counted_flat_to_flat():
    index = stamps(6)
    weight = pd.DataFrame({"a": [0, 0.5, 0.5, 0, -0.5, -0.5], "b": [0, -0.5, -0.5, 0, 0.5, 0.5]}, index=index)
    equity = pd.Series([100.0, 100, 110, 121, 121, 133.1], index=index)
    out = strategy_pairs.trades("p", equity, weight)
    assert len(out) == 2 and out["still_open"].tolist() == [False, True]
    assert out["return"].iloc[0] == pytest.approx(0.21)
