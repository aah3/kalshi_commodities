"""The OVX strategy's signals, on made-up prices."""

import numpy as np
import pandas as pd
import pytest

from perps import fear, trend
from perps.stats import assert_causal, best_of_many


def stamps(n):
    return pd.bdate_range("2020-01-01", periods=n, tz="UTC") + pd.Timedelta(hours=21)


def walk(n, seed=0, size=0.02):
    return np.exp(np.cumsum(np.random.default_rng(seed).normal(0, size, n)))


def days(close):
    end = stamps(len(close))
    return pd.DataFrame({"start": end - pd.Timedelta(days=1), "end": end, "open": close,
                         "high": close, "low": close, "close": close})


def test_calm_is_long_and_fear_is_short_or_flat():
    index = pd.Series(np.r_[np.full(252, 30.0), 29.0, 31.0], index=stamps(254))
    uso = pd.Series(1.0, index=index.index)
    assert fear.sides("L", index, uso).tolist() == [1, 1, -1]
    assert fear.sides("F", index, uso).tolist() == [1, 1, 0]


def test_premium_is_implied_less_past_variance():
    moves = np.tile([0.01, -0.01], 30)
    uso = pd.Series(np.exp(np.cumsum(moves)), index=stamps(60))
    index = pd.Series(40.0, index=uso.index)
    expected = 0.16 - np.var(moves[-22:], ddof=1) * 252
    assert fear.premium(index, uso).iloc[-1] == pytest.approx(expected)


def test_rich_fear_premium_is_sold():
    index = pd.Series(np.r_[np.full(300, 30.0), 60.0], index=stamps(301))
    uso = pd.Series(walk(301, 1), index=index.index)
    assert fear.sides("P", index, uso).iloc[-1] == -1


def test_decisions_wait_for_the_period_to_end():
    daily = pd.Series(1.0, index=stamps(44))  # Wed 1 Jan to Mon 2 Mar 2020
    monthly = fear.decisions(daily, "monthly")
    assert [str(d.date()) for d in monthly.index] == ["2020-01-31", "2020-02-28"]
    weekly = fear.decisions(daily, "weekly")
    assert set(weekly.index.dayofweek) == {4} and str(weekly.index[-1].date()) == "2020-02-28"
    assert len(fear.decisions(daily, "daily")) == 44


def test_no_order_until_the_side_turns_or_the_size_is_off():
    close = np.exp(np.cumsum(np.tile([0.02, -0.02], 100)))
    side = pd.Series(np.r_[np.ones(100), -np.ones(100)], index=stamps(200))
    table = fear.targets(side, {"KXWTIFUTURE": days(close)})
    assert np.sign(table["KXWTIFUTURE"]).tolist() == [1, -1]


@pytest.mark.parametrize("rule", fear.RULES)
@pytest.mark.parametrize("frequency", fear.FREQUENCIES)
def test_signals_do_not_peek(rule, frequency):
    n = 600
    frame = pd.DataFrame({"ovx": 30 * walk(n, 5, 0.04), "uso": walk(n, 6)}, index=stamps(n))

    def signal(f):
        side = fear.decisions(fear.sides(rule, f["ovx"], f["uso"]), frequency)
        return fear.targets(side, {"KXWTIFUTURE": days(f["uso"].to_numpy())})

    assert_causal(signal, frame, cuts=5)


def test_rotation_keeps_the_same_sides():
    side = pd.Series([1.0, 1.0, -1.0, -1.0, 1.0], index=stamps(5))
    turned = fear.rotated(side, 3)
    assert sorted(turned) == sorted(side) and turned.index.equals(side.index)


def test_many_tries_make_a_lucky_result_less_surprising():
    index = pd.date_range("2020-01-01", periods=700, tz="UTC")
    noise = np.random.default_rng(2).normal(0, 0.01, (700, 10))
    noise -= noise.mean(axis=0)
    noise[:, 0] += 0.0008  # about two standard errors
    table = pd.DataFrame(noise, index=index)
    alone = best_of_many(table[[0]], tries=1)[0]
    among = best_of_many(table, tries=10)[0]
    assert alone < 0.06 < among
    assert best_of_many(table[[0]], tries=10)[0] == pytest.approx(min(10 * alone, 1))
