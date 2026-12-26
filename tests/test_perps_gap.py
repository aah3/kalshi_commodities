"""Gold gap snapback rule on made-up prices. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import strategy_gap
from perps.backtest import Config, Market, run
from perps.gap import decide, drift
from perps.stats import assert_causal, trade_table

T0 = pd.Timestamp("2026-10-05 00:00", tz="UTC")
MINUTE = pd.Timedelta(minutes=1)


def series(values):
    return pd.Series(np.array(values, dtype=float), index=T0 + MINUTE * np.arange(1, len(values) + 1))


def wants(values, **kw):
    out = decide(series(values), **kw)
    return [(int((t - T0) / MINUTE), w) for t, w in out.items()]


def test_buys_when_low_sells_when_high_and_leaves_at_normal():
    assert wants([0, -8.1, -8.2, -3, 0.1, 5, 9, 9, -0.1]) == [(3, 1), (5, 0), (7, -1), (9, 0)]


def test_flips_when_the_gap_jumps_to_the_other_side():
    assert wants([-9, 9, 0]) == [(1, 1), (2, -1), (3, 0)]


def test_a_timed_out_trade_waits_for_the_gap_to_close():
    three = pd.Timedelta(minutes=3)
    assert wants([-9, -9, -9, -9, -9, -1, -9, 0.5, -9], max_hold=three) == [(1, 1), (4, 0), (9, 1)]


def test_a_timed_out_trade_may_reverse_at_once():
    assert wants([-9] * 4 + [9, 0], max_hold=pd.Timedelta(minutes=3)) == [(1, 1), (4, 0), (5, -1), (6, 0)]


def noisy(n=4000, seed=1):
    rng = np.random.default_rng(seed)
    ref = series(4000 * np.exp(np.cumsum(rng.normal(0, 2e-4, n))))
    noise = np.zeros(n)
    for i in range(1, n):
        noise[i] = 0.97 * noise[i - 1] + rng.normal(0, 1.5)
    return ref, ref * (1 + (5 + noise) / 1e4)


def test_normal_gap_needs_half_a_day_and_absorbs_a_steady_gap():
    ref, kalshi = noisy()
    table = drift(kalshi, ref)
    assert table["drift"].isna().sum() == 719
    assert table["normal"].iloc[-1] == pytest.approx(5, abs=2)


def test_prices_in_different_units_are_refused():
    ref, kalshi = noisy(1000)
    with pytest.raises(ValueError, match="same amount"):
        drift(kalshi / 1000, ref)


def test_missing_minutes_are_left_out():
    ref, kalshi = noisy(1000)
    kalshi.iloc[900] = np.nan
    assert kalshi.index[900] not in drift(kalshi, ref).index


def test_signal_does_not_look_ahead():
    ref, kalshi = noisy()

    def rule(frame):
        return decide(drift(frame["k"], frame["r"])["drift"]).to_frame("side")

    assert_causal(rule, pd.DataFrame({"k": kalshi, "r": ref}))


def test_a_planted_snapback_is_found_and_split_correctly():
    ref, kalshi = noisy()
    close = kalshi.to_numpy()
    bars = pd.DataFrame({"start": kalshi.index - MINUTE, "end": kalshi.index})
    opens = np.r_[close[0], close[:-1]]
    for name, mid in (("open", opens), ("close", close)):
        bars[f"bid_{name}"], bars[f"ask_{name}"] = mid * (1 - 3e-5), mid * (1 + 3e-5)
    bars["close"], bars["low"], bars["high"] = close, close, close
    market = {strategy_gap.TICKER: Market(bars, 0.72, 0.05)}
    table = drift(kalshi, ref)
    result = run(market, strategy_gap.orders(decide(table["drift"])), Config())
    trades = strategy_gap.who_moved(trade_table(result), table)
    done = trades[trades["closed"] < bars["end"].iloc[-1]]
    assert len(done) > 5
    # Opens repeat the last close here, so the two ways of measuring must agree.
    assert np.allclose(done["gap_closed_bp"] + done["binance_bp"], done["gross_bp"], atol=0.02)
    assert done["gap_closed_bp"].mean() > 7


def test_coin_flips_average_to_the_costs():
    trades = pd.DataFrame({"gross_bp": [10.0, -4, 6, 8], "funding_bp": [0.0, 1, 0, 0], "cost_bp": [3.0] * 4})
    assert strategy_gap.coin_flips(trades).mean() == pytest.approx(-3, abs=0.2)
