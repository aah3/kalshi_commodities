"""The backtester's three checks, then its individual rules. No network."""

import numpy as np
import pandas as pd
import pytest

from perps.backtest import (
    Config,
    Market,
    bars_from_prices,
    funding_against,
    limit_orders,
    random_direction,
    run,
)
from perps.futures import roll_contracts
from perps.stats import assert_causal, summary, trade_table, weekly_range

T0 = pd.Timestamp("2026-10-05 00:00", tz="UTC")
HOUR = pd.Timedelta(hours=1)


def bars(mids, half=0.01, low=None, high=None, start=T0, gap_after=None):
    """Hourly candles whose open and close mids are given as (open, close) pairs."""
    mids = np.array(mids, dtype=float)
    starts = pd.DatetimeIndex([start + i * HOUR for i in range(len(mids))])
    if gap_after is not None:
        starts = starts.where(np.arange(len(mids)) <= gap_after, starts + 48 * HOUR)
    o, c = mids[:, 0], mids[:, 1]
    return pd.DataFrame({
        "start": starts, "end": starts + HOUR,
        "bid_open": o - half, "ask_open": o + half, "bid_close": c - half, "ask_close": c + half,
        "low": np.minimum(o, c) if low is None else low,
        "high": np.maximum(o, c) if high is None else high, "close": c,
    })


def targets(rows, name="X"):
    return pd.DataFrame({name: [v for _, v in rows]}, index=[T0 + h * HOUR for h, _ in rows])


def funding(rows):
    return pd.DataFrame({"time": [T0 + h * HOUR for h, _, _ in rows],
                         "rate": [r for _, r, _ in rows], "mark": [m for _, _, m in rows]})


def walk(n, seed, step=0.002):
    rng = np.random.default_rng(seed)
    closes = np.exp(np.cumsum(rng.normal(0, step, n)))
    return np.column_stack([np.r_[1.0, closes[:-1]], closes])


# ---- Check 1: a trade worked out by hand -------------------------------------


def test_hand_calculated_trade_with_funding():
    # Decide at 01:00 on a 1.00 close: $1,000 buys 1,000 contracts.
    # Buy at the next candle's open ask, 1.01.  Fee 10 bp = 1.01.
    # Funding 02:00 at rate 0.00123 on a 1.02 mark: 0.0012546 a contract, cut to 0.0012 = 1.20.
    # Decide to leave at 03:00, sell at the open bid 1.04.  Fee 10 bp = 1.04.
    # Net = 1000 x (1.04 - 1.01) - 1.01 - 1.04 - 1.20 = 26.75
    data = bars([(1.0, 1.0), (1.0, 1.02), (1.02, 1.05), (1.05, 1.05)])
    market = Market(data, taker_bp=10, maintenance=0.1,
                    funding=funding([(2, 0.00123, 1.02)]), funding_tick=0.0001)
    result = run({"X": market}, targets([(1, 1.0), (3, 0.0)]), Config(capital=1000))
    assert result.fills["quantity"].tolist() == pytest.approx([1000, -1000])
    assert result.fills["price"].tolist() == pytest.approx([1.01, 1.04])
    assert result.fills["fee"].tolist() == pytest.approx([1.01, 1.04])
    assert result.payments["paid"].tolist() == pytest.approx([1.20])
    assert result.equity.iloc[-1] == pytest.approx(1026.75)


# ---- Check 2: random entry loses about its costs -----------------------------


def test_random_entry_loses_its_costs():
    n = 40_000
    data = bars(walk(n, 1), half=0.0)
    data = bars_from_prices(data.assign(open=data["bid_open"]), spread_bp=4)
    rng = np.random.default_rng(2)
    hours = np.arange(1, n - 2, 2)
    ends = pd.DatetimeIndex(data["end"])
    rows = pd.concat([
        pd.DataFrame({"X": rng.choice([-1.0, 1.0], len(hours))}, index=ends[hours - 1]),
        pd.DataFrame({"X": 0.0}, index=ends[hours])]).sort_index()
    result = run({"X": Market(data, taker_bp=10, maintenance=0.1)}, rows,
                 Config(capital=1000, slippage_bp=1))
    trades = trade_table(result)
    cost = 2 * 10 + 4 + 2 * 1
    low, high = weekly_range(trades, "opened", "net_bp")
    assert len(trades) == len(hours)
    assert low < -cost < high
    assert high < 0
    assert trades["cost_bp"].mean() == pytest.approx(cost, rel=0.01)


# ---- Check 3: a planted signal is found, and only when it is there -----------


def planted(edge_bp, late=0):
    n = 20_000
    rng = np.random.default_rng(3)
    signal = np.zeros(n)
    signal[np.arange(5, n - 5, 4)] = rng.choice([-1.0, 1.0], len(np.arange(5, n - 5, 4)))
    steps = rng.normal(0, 0.002, n)
    steps[1:] += signal[:-1] * edge_bp / 1e4  # known at the close, pays in the next hour
    closes = np.exp(np.cumsum(steps))
    data = bars(np.column_stack([np.r_[1.0, closes[:-1]], closes]), half=0.0)
    data = bars_from_prices(data.assign(open=data["bid_open"]), spread_bp=2)
    hit = np.flatnonzero(signal)
    ends = pd.DatetimeIndex(data["end"])
    rows = pd.concat([pd.DataFrame({"X": signal[hit]}, index=ends[hit + late]),
                      pd.DataFrame({"X": 0.0}, index=ends[hit + 1 + late])]).sort_index()
    return trade_table(run({"X": Market(data, taker_bp=5, maintenance=0.1)}, rows, Config()))


def test_planted_signal_is_found_net_of_costs():
    trades = planted(40)
    low, high = weekly_range(trades, "opened", "net_bp")
    assert low > 0 and low < 40 - 12 < high


def test_no_signal_and_a_late_signal_find_nothing():
    for trades in (planted(0), planted(40, late=1)):
        low, high = weekly_range(trades, "opened", "gross_bp")
        assert low < 0 < high


# ---- Rules -------------------------------------------------------------------


def test_position_opened_at_the_funding_time_does_not_pay():
    data = bars([(1, 1)] * 5)
    market = Market(data, 0, 0.1, funding([(1, 0.01, 1.0), (2, 0.01, 1.0), (4, 0.01, 1.0)]))
    result = run({"X": market}, targets([(1, 1.0), (4, 0.0)]), Config(capital=1000))
    assert result.payments["time"].tolist() == [T0 + 2 * HOUR, T0 + 4 * HOUR]


def test_short_receives_positive_funding_unless_it_is_stressed():
    data = bars([(1, 1)] * 4)
    paid = funding([(2, 0.001, 1.0)])
    for frame, sign in ((paid, -1), (funding_against(paid, 0.001), 1)):
        result = run({"X": Market(data, 0, 0.1, frame)}, targets([(1, -1.0)]), Config(capital=1000))
        assert result.payments["paid"].iloc[0] == pytest.approx(sign * 1.0)


def test_order_waits_for_a_quote_and_for_the_market_to_open():
    data = bars([(1, 1), (1, 1), (1, 1), (2, 2)], gap_after=2)
    data.loc[1, "ask_open"] = np.nan
    result = run({"X": Market(data, 0, 0.1)}, targets([(1, 1.0), (3, 0.0)]), Config(capital=1000))
    assert result.fills["time"].tolist() == [data["start"][2], data["start"][3]]
    assert result.fills["price"].iloc[1] == pytest.approx(1.99)


def test_leverage_is_capped_at_two():
    flat = bars([(1, 1)] * 4)
    book = {"X": Market(flat, 0, 0.1), "Y": Market(flat, 0, 0.1)}
    want = pd.DataFrame({"X": [3.0], "Y": [-3.0]}, index=[T0 + HOUR])
    result = run(book, want, Config(capital=1000))
    assert result.fills.query("reason == 'target'")["quantity"].abs().sum() == pytest.approx(2000)
    with pytest.raises(ValueError):
        Config(max_leverage=3)


def test_leverage_that_drifts_up_is_cut_back():
    data = bars([(1, 1), (1, 0.8), (0.8, 0.8), (0.8, 0.8)], half=0)
    result = run({"X": Market(data, 0, 0.1)}, targets([(1, 2.0)]), Config(capital=1000))
    trim = result.fills[result.fills["reason"] == "trim"].iloc[0]
    # Down 20% at 2x: equity 600, position 1,600.  Cut to 1,200.
    assert trim["quantity"] * 0.8 == pytest.approx(-400)


def test_liquidation_uses_the_low_inside_the_candle():
    data = bars([(1, 1), (1, 1), (1, 1)], half=0, low=[1, 0.5, 1])
    result = run({"X": Market(data, 10, 0.15)}, targets([(1, 2.0)]), Config(capital=1000))
    assert result.fills["reason"].tolist() == ["target", "liquidation"]
    assert result.liquidations == 1
    assert result.equity.iloc[-1] < 5


def test_gap_can_lose_more_than_the_account_and_trading_stops():
    data = bars([(1, 1), (1, 1), (0.3, 0.3), (0.3, 0.3)], half=0, gap_after=1)
    result = run({"X": Market(data, 0, 0.1)}, targets([(1, 2.0), (51, 1.0)]), Config(capital=1000))
    assert result.equity.iloc[-1] == pytest.approx(-400)
    assert len(result.fills) == 2


def test_profit_adds_up_to_its_parts():
    data = bars_from_prices(bars(walk(500, 7), half=0).assign(open=lambda f: f["bid_open"]), 5)
    pay = funding([(h, 0.0003, 1.0) for h in range(8, 490, 8)])
    want = targets([(h, np.sin(h)) for h in range(1, 480, 7)])
    result = run({"X": Market(data, 7, 0.1, pay)}, want, Config(slippage_bp=1))
    parts = result.parts()
    assert parts["net"] == pytest.approx(
        parts["price_moves"] - parts["fees"] - parts["spread"] - parts["slippage"] - parts["funding"])
    assert parts["net"] == pytest.approx(result.equity.iloc[-1] - 10_000)
    trades = trade_table(result)
    assert (trades["net_bp"] * trades["size"] / 1e4).sum() == pytest.approx(parts["net"])
    dearer = run({"X": Market(data, 7, 0.1)}, targets([(1, 1.0), (2, 0.0)]),
                 Config(slippage_bp=1, cost_multiplier=1.5)).parts()
    normal = run({"X": Market(data, 7, 0.1)}, targets([(1, 1.0), (2, 0.0)]),
                 Config(slippage_bp=1)).parts()
    for part in ("fees", "spread", "slippage"):
        assert dearer[part] == pytest.approx(1.5 * normal[part], rel=1e-3)


def test_resting_order_needs_a_trade_through_its_price():
    data = bars([(1.00, 1.00)] * 5).assign(
        trade_low=[1.0, 0.95, 0.94, 1.0, 1.0], trade_high=[1.0, 1.0, 1.0, 1.0, 1.05])
    orders = pd.DataFrame({
        "placed": [T0 + HOUR] * 4, "side": [1, 1, -1, 1], "price": [0.95, 0.90, 1.05, 1.02],
        "expires": [T0 + 5 * HOUR] * 4})
    out = limit_orders(data, orders, maker_bp=2, markout=HOUR)
    assert out["status"].tolist() == ["filled", "missed", "missed", "rejected"]
    # Touched 0.95 at 01:00 without a fill; traded through it at 02:00.
    assert out["time"].iloc[0] == T0 + 2 * HOUR
    assert out["later_bp"].iloc[0] == pytest.approx((1.0 / 0.95 - 1) * 1e4)


def test_a_signal_that_peeks_is_caught():
    data = bars(walk(300, 5))

    def honest(frame):
        return pd.DataFrame({"X": np.sign(frame["close"].diff(5)).to_numpy()}, index=frame["end"])

    def peeking(frame):
        return pd.DataFrame({"X": np.sign(frame["close"].diff().shift(-1)).to_numpy()}, index=frame["end"])

    assert_causal(honest, data)
    with pytest.raises(AssertionError):
        assert_causal(peeking, data)


def test_futures_returns_never_cross_contracts():
    days = pd.bdate_range("2024-01-01", periods=8)
    prices = pd.DataFrame({"F": [100, 101, 102, 103, 104, np.nan, np.nan, np.nan],
                           "G": [80, 81, 82, 83, 84, 85, 86, 87.0]}, index=days)
    out = roll_contracts(prices, pd.Series({"F": days[4], "G": days[7]}), days_before=2)
    # Hold F through its second-last day before the cut, then G.  No 100-to-80 jump.
    assert out["contract"].tolist() == ["F", "F", "F", "G", "G", "G", "G", "G"][: len(out)]
    assert out["roll"].sum() == 1
    assert out["return"].abs().max() < 0.02


def test_roll_charges_both_legs_to_whoever_holds():
    data = bars([(1, 1)] * 4, half=0.001).assign(roll=[False, False, True, False])
    held = run({"X": Market(data, 10, 0.1)}, targets([(1, 1.0)]), Config(capital=1000))
    roll = held.fills[held.fills["reason"] == "roll"].iloc[0]
    assert roll["fee"] == pytest.approx(2.0) and roll["spread"] == pytest.approx(2.0)
    flat = run({"X": Market(data, 10, 0.1)}, targets([(3, 1.0)]), Config(capital=1000))
    assert "roll" not in flat.fills["reason"].tolist()


def test_random_direction_keeps_size_and_timing():
    want = targets([(1, 0.5), (2, -0.7), (3, 0.0)])
    other = random_direction(want, seed=1)
    assert other.abs().equals(want.abs()) and other.index.equals(want.index)


def test_summary_of_a_steady_gain():
    index = pd.date_range(T0, periods=24 * 100, freq="h")
    equity = pd.Series(1000 * 1.0001 ** np.arange(len(index)), index=index)
    out = summary(equity)
    assert out["worst_fall"] == 0
    assert out["return_a_year"] == pytest.approx(1.0001 ** (24 * 365.25) - 1, rel=0.05)


def test_ranges_from_few_weeks_hold_the_truth():
    rng = np.random.default_rng(0)
    days = pd.date_range(T0, periods=42, freq="D")
    held = 0
    for _ in range(300):
        week = np.repeat(rng.normal(0, 1, 6), 7)
        frame = pd.DataFrame({"t": days, "v": week + rng.normal(0, 1, 42)})
        low, high = weekly_range(frame, "t", "v", draws=400)
        held += low < 0 < high
    assert held / 300 > 0.9
