"""Gold overnight against daytime, on made-up prices."""

import numpy as np
import pandas as pd
import pytest

from perps import overnight
from perps.backtest import Config, Market, bars_from_prices, run


def fund():
    # Thursday, Friday, Monday. Up 1% on each night, down 0.5% on each day.
    dates = pd.to_datetime(["2020-01-02", "2020-01-03", "2020-01-06"])
    close = np.array([100.0, 100.0 * 1.01 * 0.995, 100.0 * (1.01 * 0.995) ** 2])
    open_ = close / 0.995
    return pd.DataFrame({"date": dates, "open": open_, "high": open_ * 1.001, "low": close * 0.999, "close": close})


def trade(rule, spread=0.0, fee=0.0, paid=None):
    half = overnight.halves(fund())
    market = Market(bars_from_prices(overnight.candles(half), spread), fee, 0.05, paid)
    return run({overnight.GOLD: market}, overnight.targets(rule, half.index), Config())


def test_night_and_day_are_split():
    half = overnight.halves(fund())
    assert half["night"].tolist() == pytest.approx([1.01, 1.01])
    assert half["day"].tolist() == pytest.approx([0.995, 0.995])
    assert half["days"].tolist() == [1, 3]


def test_interest_comes_off_the_night_for_every_calendar_day():
    bill = pd.DataFrame({"date": pd.to_datetime(["2020-01-01"]), "close": [3.65]})
    half = overnight.halves(fund(), bill)
    assert half["night"].tolist() == pytest.approx([1.01 - 0.0001, 1.01 - 0.0003])


def test_overnight_only_by_hand():
    assert trade("N").equity.iloc[-1] == pytest.approx(10_000 * 1.01**2)


def test_both_halves_by_hand():
    assert trade("B").equity.iloc[-1] == pytest.approx(10_000 * (1.01 * 1.005) ** 2)


def test_costs_match_the_frozen_figure():
    # Two nights at 3.4 bp each; both halves cost twice that, less the first and last half flips.
    result = trade("N", spread=1.96, fee=0.72)
    share = (result.fills["fee"] + result.fills["spread"]).sum() / 10_000 * 1e4
    assert share == pytest.approx(2 * 3.4, rel=0.02)
    assert len(result.fills) == 4


def test_overnight_pays_funding_only_on_days_without_trading():
    half = overnight.halves(fund())
    paid = overnight.payments_against(half, 0.001)
    assert len(paid) == 4  # Friday, Saturday, Sunday, Monday
    night = trade("N", paid=paid).payments
    assert len(night) == 2 and (night["paid"] > 0).all()
    assert len(trade("B", paid=paid).payments) == 4


def test_clock_times_follow_new_york():
    dates = pd.to_datetime(["2026-10-30", "2026-11-02", "2026-11-03"])  # the clocks change on 1 November
    table = overnight.clock_targets("B", dates)[overnight.GOLD]
    assert [str(t)[:16] for t in table.index] == ["2026-10-30 20:00", "2026-11-02 14:30", "2026-11-02 21:00", "2026-11-03 14:30"]
    assert table.tolist() == [1.0, -1.0, 1.0, 0.0]
