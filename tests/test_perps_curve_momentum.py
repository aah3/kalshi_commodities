import numpy as np
import pandas as pd
import pytest

from perps import curve_momentum as cm, strategy_curve_momentum as strategy, strategy_supply_gap as gap, supply_gap as sg

DAYS = pd.bdate_range("2010-06-07", "2020-05-29")


def market(seed: int, edge: float = 0.0, every: int = 1) -> sg.Futures:
    """Random prices. A slowly changing pull lifts each contract more the nearer it is, by ``edge`` a day."""
    rng = np.random.default_rng(seed)
    level = np.log(50) + np.cumsum(rng.normal(0, 0.01, len(DAYS)))
    pull = np.repeat(rng.normal(size=len(DAYS) // 500 + 1), 500)[: len(DAYS)] * edge
    contracts = pd.period_range("2010-08", "2021-12", freq="M")[::every]
    last = pd.Series({c: c.start_time.normalize() + pd.Timedelta(days=14) for c in contracts})
    months = DAYS.year * 12 + DAYS.month
    settle = {}
    for c in contracts:
        left = np.clip(c.year * 12 + c.month - months, 1, None)
        own = np.cumsum(pull / left) + rng.normal(0, 0.0005, len(DAYS)).cumsum()
        settle[c] = np.where(DAYS <= last[c], np.exp(level + own), np.nan)
    table = pd.DataFrame(settle, index=DAYS)
    table.columns = pd.PeriodIndex(table.columns, freq="M")
    return sg.Futures(table, last)


def book(edge: float = 0.0, start: int = 0) -> dict[str, sg.Futures]:
    return {m: market(start + i, edge) for i, m in enumerate(sg.MARKETS)}


def test_pair_outlives_the_coming_month():
    assert cm.pair(market(0), pd.Timestamp("2015-01-30")) == (pd.Period("2015-03", "M"), pd.Period("2015-04", "M"))


def test_pair_with_a_contract_every_third_month():
    first, second = cm.pair(market(0, every=3), pd.Timestamp("2015-01-30"))
    assert first >= pd.Period("2015-03", "M") and (second - first).n == 3


def test_score_matches_a_hand_calculation():
    f = market(3)
    ends = sg.month_ends(f.settle.index)
    ends = ends[(ends >= "2013-12-01") & (ends < "2015-01-01")]
    one = two = 1.0
    for a, b in zip(ends, ends[1:]):
        near, following = cm.pair(f, a)
        one, two = one * f.settle.at[b, near] / f.settle.at[a, near], two * f.settle.at[b, following] / f.settle.at[a, following]
    got = cm.scores(cm.monthly(f)).loc[pd.Period("2014-12", "M")]
    assert got["curve"] == pytest.approx(one - two)
    assert got["momentum"] == pytest.approx(one - 1)


def test_shares_are_neutral_and_two_times_the_account():
    side = cm.sides(pd.Series(np.arange(13.0), sg.MARKETS))
    for spread in (False, True):
        w = cm.shares(side, spread)
        assert w.sum() == pytest.approx(0) and w.abs().sum() == pytest.approx(2)
    assert w["HE"] > 0 > w["HE+"]


def test_a_later_price_does_not_change_an_earlier_book():
    cut, changed = pd.Timestamp("2018-01-31"), book()
    for i, f in enumerate(changed.values()):
        f.settle.loc[f.settle.index > cut] *= 1 + 0.1 * i
    a, b = (strategy.targets(strategy.load(x), "curve", "B").loc[:cut] for x in (book(), changed))
    pd.testing.assert_frame_equal(a, b)


@pytest.fixture(scope="module")
def noise() -> strategy.Data:
    return strategy.load(book())


def test_equity_adds_up_and_costs_hurt(noise):
    wanted = strategy.targets(noise, "curve", "B")
    result, free = strategy.simulate(noise, wanted), strategy.simulate(noise, wanted, 0.0)
    parts = result.parts()
    assert parts["net"] == pytest.approx(parts["price_moves"] - parts["fees"] - parts["spread"])
    assert result.equity.iloc[-1] < free.equity.iloc[-1]


def test_finds_a_planted_edge():
    data = strategy.load(book(edge=0.002))
    for reading in strategy.READINGS:
        assert gap.sharpe_range(strategy.simulate(data, strategy.targets(data, "curve", reading), 0.0).equity)[1] > 0


def test_monthly_shortcut_agrees_and_noise_shows_nothing(noise, monkeypatch):
    monkeypatch.setattr(strategy, "RANDOM_BOOKS", 40)
    moves = strategy.monthly_returns(noise)
    for reading in strategy.READINGS:
        true, drawn = strategy.random_sharpes(noise, reading, moves)
        full = gap.sharpe_range(strategy.simulate(noise, strategy.targets(noise, "curve", reading), 0.0).equity)[0]
        assert true == pytest.approx(full, abs=0.15)
        assert abs(np.median(drawn)) < 0.2
