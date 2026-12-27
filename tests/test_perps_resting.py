import numpy as np
import pandas as pd
import pytest

from perps import resting, tape

START = pd.Timestamp("2026-10-01", tz="UTC")
COSTS = resting.Costs(maker_bp=0.12, taker_bp=0.72, slippage_bp=1.0)
NO_FUNDING = pd.DataFrame({"time": pd.to_datetime([], utc=True), "rate": [], "mark": []})


def bars(n=60, mid=100.0, half=0.01):
    mid = np.broadcast_to(np.asarray(mid, dtype=float), n)
    start = pd.date_range(START, periods=n, freq="min")
    return pd.DataFrame({"start": start, "end": start + pd.Timedelta(minutes=1), "close": mid,
                         "bid_close": mid - half, "ask_close": mid + half})


def trades(*rows):
    """(seconds after START, price, count, taker)"""
    out = pd.DataFrame(rows, columns=["s", "price", "count", "taker"])
    return out.assign(time=START + pd.to_timedelta(out["s"], unit="s"))


def go(tr, b=None, at=9, side=1, mode="strict", funding=NO_FUNDING, **kw):
    b = bars() if b is None else b
    wanted = np.zeros(len(b), dtype=int)
    wanted[at] = side  # minute close at (at + 1) * 60 s
    return resting.simulate(b, tr, funding, COSTS, mode, wanted=wanted, **kw)


BUY_FILL = (605, 99.98, 1e6, -1)
SELL_FILL = (1505, 100.02, 1e6, 1)


def test_round_trip_earns_the_spread_less_two_maker_fees():
    result, placed = go(trades(BUY_FILL, SELL_FILL))
    f = result.fills
    assert f["price"].tolist() == [99.99, 100.01] and f["reason"].tolist() == ["resting"] * 2
    size = placed["filled"].iloc[0]
    assert size == pytest.approx(100.0)
    assert result.equity.iloc[-1] - 10_000 == pytest.approx(size * 0.02 - size * 200 * 0.12e-4)
    assert result.parts()["net"] == pytest.approx(result.equity.iloc[-1] - 10_000)


@pytest.mark.parametrize("trade", [
    (605, 99.99, 1e6, -1),  # our own price: no idea of our place in the queue
    (605, 99.98, 1e6, 1),  # a buyer crossed
    (595, 99.98, 1e6, -1),  # before the order
    (900, 99.98, 1e6, -1),  # after it was cancelled
])
def test_trades_that_do_not_fill(trade):
    result, placed = go(trades(trade))
    assert result.fills.empty and placed["filled"].tolist() == [0.0]
    assert (result.equity == 10_000).all()


def test_touch_counts_only_in_the_best_case():
    result, placed = go(trades((605, 99.99, 1e6, -1), SELL_FILL), mode="touch")
    assert placed["filled"].iloc[0] > 0


def test_partial_fill_and_forced_exit_at_the_bid_with_slippage():
    result, placed = go(trades((605, 99.98, 10, -1), (700, 99.0, 5, -1)))
    f = result.fills
    assert f["quantity"].tolist() == [10, 5, -15]
    last = f.iloc[-1]
    assert last["reason"] == "forced" and last["time"] == START + pd.Timedelta(minutes=30)
    assert last["price"] == pytest.approx(99.99 - 100 * 1e-4)
    assert last["fee"] == pytest.approx(15 * last["price"] * 0.72e-4)
    assert result.equity.iloc[-1] - 10_000 == pytest.approx(result.parts()["net"])


def test_sell_side_mirrors():
    result, _ = go(trades((605, 100.02, 1e6, 1), (1505, 99.98, 1e6, -1)), side=-1)
    assert np.sign(result.fills["quantity"]).tolist() == [-1, 1]
    assert result.equity.iloc[-1] > 10_000


def test_funding_is_paid_only_while_holding():
    f = pd.DataFrame({"time": [START + pd.Timedelta(minutes=5), START + pd.Timedelta(minutes=20), START + pd.Timedelta(minutes=40)],
                      "rate": [0.01, 0.001, 0.01], "mark": [100.0] * 3})
    result, _ = go(trades(BUY_FILL, SELL_FILL), funding=f)
    assert result.payments["paid"].tolist() == pytest.approx([100 * 0.1])
    assert result.equity.iloc[-1] - 10_000 == pytest.approx(result.parts()["net"])


def test_no_quote_means_no_order_and_a_forced_exit_waits():
    b = bars()
    b.loc[9, ["bid_close", "ask_close", "close"]] = np.nan
    assert go(trades(BUY_FILL), b)[1].empty
    b = bars()
    b.loc[24:33, ["bid_close", "ask_close", "close"]] = np.nan
    result, _ = go(trades(BUY_FILL, SELL_FILL), b)
    assert result.fills["time"].iloc[-1] == START + pd.Timedelta(minutes=35)


def test_signal_bets_against_a_large_move_and_ignores_the_future():
    rng = np.random.default_rng(0)
    r = rng.normal(0, 1e-4, 4000)
    r[3000:3005] += 1e-3
    b = bars(4000, 100 * np.exp(np.cumsum(r)))
    s = resting.signal(b)
    assert s[3006] == -1 and not s[:1440].any()
    np.testing.assert_array_equal(resting.signal(b.iloc[:3100])[:3100], s[:3100])


def test_tape_frame_drops_off_book_trades_and_sorts():
    row = {"count": "2.00", "is_auction_trade": False, "is_block_trade": False, "price": "4.1", "taker_side": "ask"}
    rows = [row | {"trade_id": "b", "created_time": "2026-10-01T00:00:02Z"},
            row | {"trade_id": "c", "created_time": "2026-10-01T00:00:01.5Z", "is_block_trade": True},
            row | {"trade_id": "a", "created_time": "2026-10-01T00:00:01Z", "taker_side": "bid"}]
    out = tape.frame(rows)
    assert out["taker"].tolist() == [1, -1] and out["time"].is_monotonic_increasing
