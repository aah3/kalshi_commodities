import numpy as np
import pandas as pd
import pytest

from perps import strategy_supply_gap as strategy
from perps import supply_gap as sg

MONTHS = pd.period_range("2010-01", "2020-06", freq="M")
DAYS = pd.bdate_range("2010-01-04", "2020-05-29")


def market(seed: int, drift: pd.Series | None = None) -> sg.Futures:
    """Contracts for every delivery month sharing one random price; ``drift`` moves it month by month."""
    rng = np.random.default_rng(seed)
    moves = rng.normal(0, 0.01, len(DAYS))
    if drift is not None:
        moves += drift.reindex(DAYS.to_period("M")).fillna(0).to_numpy()
    level = 50 * np.exp(np.cumsum(moves))
    contracts = pd.period_range("2010-02", "2021-12", freq="M")
    last = pd.Series({c: c.start_time.normalize() + pd.Timedelta(days=14) for c in contracts})
    settle = pd.DataFrame({c: np.where(DAYS <= last[c], level * (1 + 0.001 * i), np.nan) for i, c in enumerate(contracts)}, index=DAYS)
    settle.columns = pd.PeriodIndex(settle.columns, freq="M")
    return sg.Futures(settle, last)


def views(seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame(rng.normal(size=(len(MONTHS), len(sg.MARKETS))), MONTHS, sg.MARKETS)


@pytest.fixture(scope="module")
def planted() -> strategy.Data:
    ours = views(1)
    book = {m: market(i, ours[m].shift(1) * 0.0015) for i, m in enumerate(sg.MARKETS)}
    return strategy.load(book, (ours, {}))


@pytest.fixture(scope="module")
def empty() -> strategy.Data:
    return strategy.load({m: market(i) for i, m in enumerate(sg.MARKETS)}, (views(2), {}))


def test_delivery_month_from_symbol():
    assert sg.delivery("ZCH5", pd.Timestamp("2014-06-02")) == ("ZC", pd.Period("2015-03", "M"))
    assert sg.delivery("CLZ0", pd.Timestamp("2019-12-02")) == ("CL", pd.Period("2020-12", "M"))
    assert sg.delivery("CLF20", pd.Timestamp("2019-12-02")) == ("CL", pd.Period("2020-01", "M"))


def test_standardize_uses_only_earlier_months():
    values = pd.DataFrame({"a": np.arange(60.0)})
    changed = values.copy()
    changed.iloc[50:] = 999
    assert sg.standardize(values).iloc[:50].equals(sg.standardize(changed).iloc[:50])
    assert sg.standardize(values)["a"].first_valid_index() == sg.HISTORY


def test_crop_revision_compares_the_same_season():
    rows = []
    for report, season, stocks in [("2014-04", "2013", 10), ("2014-05", "2013", 10), ("2014-05", "2014", 20), ("2014-06", "2014", 10)]:
        rows += [{"report": pd.Period(report, "M"), "series": "x", "season": season, "item": i, "value": v}
                 for i, v in {"stocks": stocks, "use": 100, "output": 90, "opening": 20}.items()]
    parts = sg.crop_parts(pd.DataFrame(rows))
    assert parts.at[pd.Period("2014-05", "M"), "revision"] == 0  # first report of a new season
    assert parts.at[pd.Period("2014-06", "M"), "revision"] == pytest.approx(np.log(2))  # stocks halved: tighter


def test_near_contract_has_time_left_and_far_is_a_year_on():
    f, day = market(0), pd.Timestamp("2015-01-30")
    near = f.near(day)
    assert near == pd.Period("2015-04", "M")
    assert f.far(day, near) == pd.Period("2016-04", "M")


def test_sides_cap_oil():
    score = pd.Series(np.arange(13.0, 0, -1), index=["CL", "BZ", "RB", "HO", *[m for m in sg.MARKETS if m not in sg.OIL]])
    side = sg.sides(score)
    assert side[side > 0].index.tolist() == ["CL", "BZ", "NG", "ZC"]
    assert (side < 0).sum() == 4


def test_gap_does_not_follow_the_market_score():
    ours, theirs = views(3), views(4)
    left = sg.gap(ours + theirs, theirs)
    assert left.corrwith(theirs, axis=1).abs().max() < 1e-9


def test_equity_adds_up(planted):
    result = strategy.simulate(planted, strategy.targets(planted, "gap", 3))
    parts = result.parts()
    assert parts["net"] == pytest.approx(parts["price_moves"] - parts["fees"] - parts["spread"])


def test_a_later_price_does_not_change_an_earlier_book(planted):
    cut = pd.Timestamp("2018-01-31")
    book = {m: sg.Futures(f.settle.copy(), f.last_day) for m, f in planted.futures.items()}
    for f in book.values():
        f.settle.loc[f.settle.index > cut] *= 1.3
    other = strategy.load(book, (views(1), {}))
    a, b = (strategy.targets(d, "gap", 3).loc[:cut] for d in (planted, other))
    pd.testing.assert_frame_equal(a, b)


def test_finds_a_planted_edge_and_nothing_in_noise(planted, empty):
    found, noise = (strategy.sharpe_range(strategy.simulate(d, strategy.targets(d, "gap", 1), cost=0.0).equity) for d in (planted, empty))
    # No costs: these made-up prices are far from the real price steps.
    assert found[1] > 1
    assert noise[1] < 0 < noise[2]
