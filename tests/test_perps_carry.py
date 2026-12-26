"""Strategy 3's contracts, signals and accounting, on made-up curves."""

import numpy as np
import pandas as pd
import pytest

from perps import carry
from perps.backtest import Config, run
from perps.stats import assert_causal


def made_up(months=30, step=-0.01, growth=0.0):
    """Contracts expire on the 20th. Each later month costs ``step`` more in log terms."""
    days = pd.bdate_range("2020-01-01", periods=months * 21)
    last_day = pd.Series({n: pd.Timestamp("2020-01-20") + pd.DateOffset(months=n) for n in range(months + 6)})
    settle = pd.DataFrame(index=days, columns=last_day.index, dtype=float)
    for n, last in last_day.items():
        settle[n] = 100 * np.exp(step * n + growth * np.arange(len(days)))
        settle.loc[days > last, n] = np.nan
    return settle, last_day


def test_near_contract_has_ten_trading_days_left():
    _, last_day = made_up()
    # From 31 January to 20 February is 14 trading days.
    assert carry.pair(pd.Timestamp("2020-01-31"), last_day) == (1, 2)
    # From 7 February it is 9, so the pair moves on.
    assert carry.pair(pd.Timestamp("2020-02-07"), last_day) == (2, 3)


def test_the_last_month_in_the_data_is_not_a_month_end():
    days = pd.bdate_range("2020-01-01", "2020-03-31")
    assert carry.month_ends(days).tolist() == [pd.Timestamp("2020-01-31"), pd.Timestamp("2020-02-28")]


def test_held_series_has_no_jump_at_a_roll():
    settle, last_day = made_up(growth=0.001)
    c = carry.build(settle, settle, settle, last_day)
    moves = c.days["close"].pct_change().dropna()
    assert moves.to_numpy() == pytest.approx(np.exp(0.001) - 1)  # contracts are 1% apart, yet never 1% here
    first = c.days["end"].iloc[0].tz_localize(None).normalize()
    assert first == pd.Timestamp("2020-02-03")  # bought the day after the first month-end
    rolls = c.days.loc[c.days["roll"], "end"].dt.tz_localize(None).dt.normalize()
    assert rolls.iloc[:2].tolist() == [pd.Timestamp("2020-03-02"), pd.Timestamp("2020-04-01")]
    assert c.decisions["slope"].iloc[0] == pytest.approx(0.01 / 29)  # 20 February to 20 March


def test_a_month_with_no_settlement_on_one_day_keeps_the_whole_move():
    settle, last_day = made_up(growth=0.001)
    settle.iloc[60] = np.nan
    c = carry.build(settle, settle, settle, last_day)
    assert c.gaps == 1
    assert c.days["close"].iloc[-1] / c.days["close"].iloc[0] == pytest.approx(
        np.exp(0.001 * (len(settle) - 1 - settle.index.get_loc(pd.Timestamp("2020-02-03")))))


def test_a_contract_that_expires_on_the_decision_day_ends_at_its_last_settlement():
    settle, last_day = made_up(growth=0.001)
    # The contract held in March stops on 31 March, the day the next one is chosen.
    last_day[3] = pd.Timestamp("2020-03-31")
    settle.loc[settle.index > last_day[3], 3] = np.nan
    c = carry.build(settle, settle, settle, last_day)
    close = c.days.set_index(c.days["end"].dt.tz_localize(None).dt.normalize())["close"]
    assert c.gaps == 0
    assert close["2020-04-01"] == close["2020-03-31"]
    assert close["2020-04-02"] / close["2020-04-01"] == pytest.approx(np.exp(0.001))


def test_sides():
    month_ends = pd.date_range("2015-01-31", periods=60, freq="ME", tz="UTC")
    slope = pd.Series(np.tile(np.arange(12.0), 5) - 5.5, month_ends)
    slope.iloc[36] += 1  # January of the fourth year is above the first three
    slope.iloc[37] -= 1
    side = carry.seasonal_side(slope)
    assert side.iloc[:36].isna().all()
    assert side.iloc[36:38].tolist() == [1, -1]
    assert carry.carry_side(slope).iloc[[0, 11]].tolist() == [-1, 1]


def test_the_seasonal_rule_does_not_peek():
    month_ends = pd.date_range("2015-01-31", periods=80, freq="ME", tz="UTC")
    frame = pd.DataFrame({"end": month_ends, "slope": np.random.default_rng(0).normal(size=80)})
    assert_causal(lambda f: carry.seasonal_side(f.set_index("end")["slope"]).dropna().to_frame("x"), frame)


@pytest.mark.parametrize("turn, legs", [(False, 2), (True, 2)])
def test_each_month_pays_two_legs_whether_or_not_it_turns(turn, legs, monkeypatch):
    monkeypatch.setattr(carry.load, "assumed_spread_bp", lambda t: 0.0)
    monkeypatch.setattr(carry.load, "maintenance", lambda t: 0.1)
    settle, last_day = made_up(months=8)
    c = carry.build(settle, settle, settle, last_day)
    marks = c.decisions.index
    side = pd.Series([1.0, -1.0 if turn else 1.0], index=marks[1:3])
    result = run({"KXWTIFUTURE": carry.market("KXWTIFUTURE", c, side)},
                 pd.DataFrame({"KXWTIFUTURE": side}), Config())
    second = result.fills[result.fills["time"] == c.days["start"][c.days["start"] >= marks[2]].iloc[0]]
    assert second["fee"].sum() == pytest.approx(legs * 10_000 * 2.4e-4, rel=0.01)


def test_the_kalshi_case_takes_the_unpaid_slope_from_either_side(monkeypatch):
    monkeypatch.setattr(carry.load, "assumed_spread_bp", lambda t: 0.0)
    monkeypatch.setattr(carry.load, "maintenance", lambda t: 0.1)
    settle, last_day = made_up(months=8)
    c = carry.build(settle, settle, settle, last_day)
    for side in (1.0, -1.0):
        order = pd.Series([side], index=c.decisions.index[1:2])
        result = run({"KXWTIFUTURE": carry.market("KXWTIFUTURE", c, order, kalshi_case=True)},
                     pd.DataFrame({"KXWTIFUTURE": order}), Config())
        days = (c.days["end"].iloc[-1] - c.days["start"][c.days["start"] >= order.index[0]].iloc[0]).days
        assert result.payments["paid"].sum() == pytest.approx(10_000 * 0.75 * 0.01 / 30.5 * days, rel=0.06)


def test_contract_numbers_follow_expiries_through_new_ids():
    def rank(ids, edges):
        return [{"d0": a, "d1": b, "s": str(i)} for i, a, b in zip(ids, edges, edges[1:], strict=False)]

    edges = [f"{2020 + m // 12}-{m % 12 + 1:02d}-21" for m in range(16)]
    symbology = {"result": {f"CL.c.{n}": rank(range(100 + n, 115 + n), edges) for n in range(4)}}
    spans, last_day = carry.contract_calendar(symbology, "CL")
    assert last_day[0] == pd.Timestamp("2020-02-20")
    assert (spans.groupby("contract")["id"].nunique() == 1).all()
    assert last_day[15] == pd.Timestamp("2021-05-20") - pd.DateOffset(months=0)


def test_the_final_settlement_wins_over_a_later_preliminary_one():
    rows = pd.DataFrame({"ts_recv": ["2024-01-02T20:00Z", "2024-01-03T01:00Z", "2024-01-03T02:00Z"],
                         "ts_ref": "2024-01-02T00:00:00Z", "instrument_id": 7, "price": [1.0, 2.0, 3.0],
                         "stat_type": 3, "stat_flags": [0, 1, 0]})
    assert carry.settlements(rows)["price"].tolist() == [2.0]
