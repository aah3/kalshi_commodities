"""Gold against silver signals, on made-up prices."""

import numpy as np
import pandas as pd
import pytest

from perps import ratio, trend
from perps.backtest import run
from perps.stats import assert_causal


def stamps(n):
    return pd.bdate_range("2020-01-01", periods=n, tz="UTC") + pd.Timedelta(hours=21)


def prices(gold, silver):
    return pd.DataFrame({ratio.GOLD: gold, ratio.SILVER: silver}, index=stamps(len(gold)))


def walk(n, seed):
    return np.exp(np.cumsum(np.random.default_rng(seed).normal(0, 0.02, n)))


def test_a_gap_is_faded_until_it_is_gone():
    gap = np.array([1.0, 2.0, 3.0, 0.5, -0.1, -2.5, -1.0, 0.0, 1.0])
    assert ratio.follow(gap, np.full(9, 2.0)).tolist() == [0, -1, -1, -1, 0, 1, 1, 0, 0]


def test_a_gap_that_jumps_across_turns_the_bet_round():
    assert ratio.follow(np.array([2.5, -2.5]), np.full(2, 2.0)).tolist() == [-1, 1]


def test_dear_gold_is_sold_against_silver():
    gold = np.r_[np.tile([1.0, 1.01], 130), 1.2]
    side = ratio.ratio_side(prices(gold, np.ones(261)))
    row = ratio.targets(side).iloc[-1]
    assert side.iloc[-1] == -1
    assert row[ratio.GOLD] == -0.5 and row[ratio.SILVER] == 0.5


def test_pairs_rule_by_hand():
    # Quiet for 18 months, then gold jumps 20% and stays: every portfolio formed
    # before the jump sells gold, and each is closed when its six months are up.
    n = 520
    gold = np.tile([1.0, 1.01], n // 2)
    index = stamps(n)
    jump = index >= pd.Timestamp("2021-09-01", tz="UTC")
    side = ratio.pairs_side(prices(np.where(jump, 1.2, gold), np.ones(n)))
    assert side.index[0] == index[index >= pd.Timestamp("2021-06-01", tz="UTC")][0]
    assert (side[side.index < pd.Timestamp("2021-09-01", tz="UTC")] == 0).all()
    assert side[side.index >= pd.Timestamp("2021-09-01", tz="UTC")].iloc[0] == pytest.approx(-1)
    # October's portfolio has the jump inside its formation year, so its bar is higher.
    assert (side.abs() <= 1 + 1e-9).all()


@pytest.mark.parametrize("rule", ratio.RULES)
def test_signals_do_not_peek(rule):
    frame = prices(walk(900, 1), walk(900, 2))
    assert_causal(lambda f: ratio.targets(ratio.side_for(rule, f)), frame, cuts=6)


def test_random_direction_flips_both_legs_together():
    side = pd.Series([0, 1, 1, 0, -1, -1, 0.5, 0], index=stamps(8), dtype=float)
    for seed in range(5):
        other = ratio.random_side(side, seed)
        assert other.abs().equals(side.abs())
        table = ratio.targets(other)
        assert (table.sum(axis=1) == 0).all()


def test_trades_add_up_to_the_account():
    n = 1500
    frame = prices(walk(n, 3), walk(n, 4))
    side = ratio.ratio_side(frame)
    table = ratio.targets(side)
    markets = {}
    for t in frame:
        close = frame[t].to_numpy()
        opened = np.r_[close[0], close[:-1]]
        end = frame.index
        bars = pd.DataFrame({"start": end - pd.Timedelta(days=1), "end": end, "bid_open": opened, "ask_open": opened,
                             "bid_close": close, "ask_close": close, "close": close, "low": close, "high": close})
        markets[t] = trend.Market(bars, 1.0, 0.05)
    equity = run(markets, table).equity
    bets = ratio.trades(equity, side)
    assert len(bets) > 2
    assert (1 + bets["return"]).prod() == pytest.approx(equity.iloc[-1] / equity.iloc[0], rel=2e-3)
