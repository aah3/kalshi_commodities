import numpy as np
import pandas as pd
import pytest

from perps import hedgers as hg, strategy_hedgers as strategy, strategy_supply_gap as gap, supply_gap as sg

DAYS = pd.bdate_range("2010-06-07", "2018-11-30")
REPORTS = pd.date_range("2010-06-08", "2018-11-27", freq="W-TUE")


def made_up(edge: float = 0.0, seed: int = 0) -> tuple[dict[str, sg.Futures], pd.DataFrame]:
    """Random prices and positions. ``edge`` is what a one-sigma week of hedger buying adds over trading days 5 to 9."""
    rng = np.random.default_rng(seed)
    contracts = pd.period_range("2010-08", "2020-12", freq="M")
    last = pd.Series({c: c.start_time.normalize() + pd.Timedelta(days=14) for c in contracts})
    book, rows = {}, []
    for market in sg.MARKETS:
        buying = rng.normal(size=len(REPORTS))
        steps = rng.normal(0, 0.01, len(DAYS))
        for report, amount in zip(REPORTS, buying):
            at = DAYS.get_loc(report)
            steps[at + 5:at + 10] += edge * amount / 5
        level = 50 * np.exp(np.cumsum(steps))
        settle = pd.DataFrame({c: np.where(DAYS <= last[c], level, np.nan) for c in contracts}, index=DAYS)
        settle.columns = pd.PeriodIndex(settle.columns, freq="M")
        book[market] = sg.Futures(settle, last)
        net = np.cumsum(buying * 1000)
        rows.append(pd.DataFrame({"market": market, "report": REPORTS, "open_interest": 100_000.0, "hedgers_long": 50_000 + net,
                                  "hedgers_short": 50_000.0, "speculators_long": 50_000 - net, "speculators_short": 50_000.0}))
    return book, pd.concat(rows, ignore_index=True)


@pytest.fixture(scope="module")
def noise() -> strategy.Data:
    return strategy.load(*made_up())


def test_net_buying_is_the_change_over_last_weeks_open_interest():
    rows = pd.DataFrame({"market": "CL", "report": pd.to_datetime(["2020-01-07", "2020-01-14", "2020-01-28"]), "open_interest": [200, 500, 500],
                         "hedgers_long": [50, 80, 90], "hedgers_short": [40, 50, 50]})
    got = hg.net_buying(rows)["CL"]
    assert got.to_dict() == {pd.Timestamp("2020-01-14"): 0.1}  # the last one spans two weeks


def test_release_days():
    want = {"2022-03-08": "2022-03-11", "2021-06-15": "2021-06-21", "2015-06-30": "2015-07-06", "2014-12-23": "2014-12-30",
            "2020-12-21": "2020-12-28", "2025-01-07": "2025-01-13"}
    got = hg.releases(pd.DatetimeIndex(list(want)))
    assert [str(d.date()) for d in got] == list(want.values())


def test_fill_comes_after_the_release():
    reports = pd.DatetimeIndex(["2016-03-08", "2016-05-31"])
    got = hg.decisions(reports, DAYS)
    assert list(got) == [pd.Timestamp("2016-03-11"), pd.Timestamp("2016-06-06")]


def test_late_and_corrected_reports_are_skipped():
    assert not any(hg.usable(pd.Timestamp(d)) for d in ("2013-10-15", "2019-01-08", "2023-02-28", "2017-03-28"))
    assert hg.usable(pd.Timestamp("2013-11-05")) and hg.usable(pd.Timestamp("2023-03-21"))


def test_book_is_neutral_and_three_week_book_is_an_average(noise):
    a, b = strategy.targets(noise, "A"), strategy.targets(noise, "B")
    row = a.iloc[10]
    assert row.sum() == pytest.approx(0) and row.abs().sum() == pytest.approx(2)
    np.testing.assert_allclose(b.iloc[10], a.iloc[8:11].mean())


def test_later_prices_and_reports_do_not_change_an_earlier_book():
    cut = pd.Timestamp("2016-01-15")
    book, positions = made_up()
    before = strategy.targets(strategy.load(book, positions), "B").loc[:cut]
    for i, f in enumerate(book.values()):
        f.settle.loc[f.settle.index > cut] *= 1 + 0.1 * i
    positions.loc[positions["report"] > cut - pd.Timedelta(days=3), "hedgers_long"] *= np.random.default_rng(1).uniform(0.5, 2, (positions["report"] > cut - pd.Timedelta(days=3)).sum())
    pd.testing.assert_frame_equal(before, strategy.targets(strategy.load(book, positions), "B").loc[:cut])


def test_equity_adds_up_and_costs_hurt(noise):
    wanted = strategy.targets(noise, "A")
    result, free = strategy.simulate(noise, wanted), strategy.simulate(noise, wanted, 0.0)
    parts = result.parts()
    assert parts["net"] == pytest.approx(parts["price_moves"] - parts["fees"] - parts["spread"])
    assert result.equity.iloc[-1] < free.equity.iloc[-1]


def test_finds_a_planted_edge_in_the_right_days():
    data = strategy.load(*made_up(edge=0.004))
    for reading in strategy.READINGS:
        assert gap.sharpe_range(strategy.simulate(data, strategy.targets(data, reading), 0.0).equity)[1] > 0
    table = strategy.after_reports(data).query("years == 'All'").set_index("window")["t"]
    assert table["Days 5 to 10"] > 4 and abs(table["Days 1 to 4, before the report is out"]) < 3


def test_shortcut_agrees_and_noise_shows_nothing(noise, monkeypatch):
    monkeypatch.setattr(strategy, "RANDOM_BOOKS", 20)
    for reading in strategy.READINGS:
        true, drawn = strategy.random_sharpes(noise, reading)
        full = gap.sharpe_range(strategy.simulate(noise, strategy.targets(noise, reading), 0.0).equity)[0]
        assert true == pytest.approx(full, abs=0.2)
        assert abs(np.median(drawn)) < 0.3
