"""Events rules on made-up prices. No network, no stored data."""

import numpy as np
import pandas as pd
import pytest

from perps import events
from perps.stats import assert_causal
from perps.strategy_events import ordinary_draws


def calendar(n=200, start="2020-01-01"):
    return pd.DatetimeIndex([events.label(d) for d in pd.bdate_range(start, periods=n)])


def prices(cal, seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({m: 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(cal)))) for m in events.ALL}, index=cal)


def seen_table(z):
    return pd.DataFrame({m: 0.0 for m in events.ALL}, index=range(len(z))).assign(
        **{"KXWTIFUTURE": [a for a, _ in z], "KXGOLDPERP": [b for _, b in z]}, kind="x", row=range(len(z)))


def test_selloff_needs_three_percent_and_a_quiet_month():
    days = pd.date_range("2020-01-01", periods=80)
    change = np.zeros(80)
    change[[10, 20, 70]], change[60] = -0.031, -0.029
    close = pd.Series(100 * np.cumprod(1 + change), days)
    assert list(events.selloffs(close)) == [days[10], days[70]]


def test_spike_is_judged_on_the_year_before_only():
    rng = np.random.default_rng(1)
    index = pd.Series(100 + rng.normal(0, 5, 800), pd.date_range("2018-01-01", periods=800))
    index.iloc[500] = 200.0
    found = events.spikes(index)
    assert index.index[500] in found
    assert_causal(lambda f: pd.DataFrame({"x": 1}, index=events.spikes(f["v"])), index.to_frame("v"))


def test_reaction_spans_a_weekend_event():
    cal = calendar()
    close = prices(cal)
    saturday = pd.Timestamp("2020-06-06")
    table = pd.DataFrame({"date": [saturday + pd.Timedelta(days=1)], "kind": "g", "since": [saturday]})
    got = events.reactions(table, close).iloc[0]
    friday, monday = cal.get_loc(events.label("2020-06-05")), cal.get_loc(events.label("2020-06-08"))
    assert got["row"] == monday
    logs = np.log(close["KXGOLDPERP"])
    vol = logs.diff().iloc[friday - 59:friday + 1].std()
    assert got["KXGOLDPERP"] == pytest.approx((logs.iloc[monday] - logs.iloc[friday]) / vol)


def test_reaction_ignores_everything_after_it():
    cal = calendar()
    close = prices(cal)
    table = events.table("selloff", [cal[100].tz_localize(None).normalize()])
    changed = close.copy()
    changed.iloc[101:] *= 3
    pd.testing.assert_frame_equal(events.reactions(table, close), events.reactions(table, changed))


def test_follow_needs_a_full_reaction():
    seen = seen_table([(1.2, 0.9), (-1.0, 0.0)])
    got = events.follow(seen, ["KXWTIFUTURE", "KXGOLDPERP"])
    assert got.values.tolist() == [[0, "KXWTIFUTURE", 1.0], [1, "KXWTIFUTURE", -1.0]]


def test_laggard_uses_only_the_past_and_the_usual_link():
    linked = [(2.0, 1.0), (-2.0, -1.0)] * 4
    got = events.laggards(seen_table([*linked, (2.0, 0.1)]), 8)
    assert got.values.tolist() == [[8, "KXGOLDPERP", 1.0]]
    assert events.laggards(seen_table([*linked, (2.0, 0.9)]), 8).empty  # it already moved
    assert events.laggards(seen_table([*linked[:7], (2.0, 0.1)]), 8).empty  # too few earlier events


def test_fast_laggards_match_the_slow_ones():
    rng = np.random.default_rng(3)
    z = pd.DataFrame(rng.multivariate_normal(np.zeros(7), 0.5 + 0.8 * np.eye(7), 60), columns=events.ALL)
    z = z.assign(kind="x", row=range(60))
    slow, fast = events.laggards(z, 8), events.ordinary_laggards(z, 8)
    assert len(slow) > 5
    pd.testing.assert_frame_equal(slow, fast, check_dtype=False)


def test_newest_signal_replaces_the_old_one():
    cal = calendar()
    days = {"KXGOLDPERP": pd.DataFrame({"end": cal, "close": prices(cal)["KXGOLDPERP"].to_numpy()})}
    signals = pd.DataFrame({"row": [100, 103], "market": "KXGOLDPERP", "side": [1.0, -1.0]})
    got = events.targets(signals, days, cal, 5, ["KXGOLDPERP"])["KXGOLDPERP"]
    assert list(got.index) == [cal[100], cal[103], cal[108]]
    assert list(np.sign(got)) == [1.0, -1.0, 0.0]


def test_later_move_starts_at_the_next_open():
    cal = calendar(10)
    days = pd.DataFrame({"start": cal - pd.Timedelta(days=1), "end": cal, "open": np.arange(10.0) + 1})
    got = events.later_moves({"m": days}, cal, 2)["m"]
    assert got.iloc[0] == pytest.approx(4 / 2 - 1)
    assert got.iloc[-3:].isna().all()


def test_intraday_reaction_and_what_follows():
    times = pd.date_range("2022-01-03", "2022-06-01", freq="5min", tz="America/New_York")
    rng = np.random.default_rng(0)
    price = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 1e-4, len(times)))), times)
    day = pd.Timestamp("2022-05-11", tz="America/New_York")
    price[price.index >= day + pd.Timedelta(hours=8, minutes=40)] *= 1.05
    table = pd.DataFrame({"time": times.tz_convert("UTC"), "price": price.to_numpy()})
    news = pd.DataFrame({"date": [day.tz_localize(None)], "kind": ["cpi"]})
    trades, ordinary = events.intraday_signals(table, news)
    assert len(trades) == 1 and trades["side"].iloc[0] == 1
    at = lambda h, m: price[day + pd.Timedelta(hours=h, minutes=m)]
    assert trades["first"].iloc[0] == pytest.approx(at(9, 0) / at(8, 25) - 1)
    assert trades["later"].iloc[0] == pytest.approx(at(16, 0) / at(9, 0) - 1)
    assert day.tz_localize(None) not in set(ordinary["day"])


def test_ordinary_draws_center_on_ordinary_days():
    t = pd.date_range("2020-01-01", periods=300, tz="UTC")
    ordinary = pd.DataFrame({"time": t, "move": np.random.default_rng(0).normal(5, 10, 300)})
    draws = ordinary_draws(ordinary.iloc[:40], ordinary)
    assert draws.mean() == pytest.approx(ordinary["move"].mean(), abs=0.3)


def test_fading_mirrors_following(monkeypatch):
    """Same trades, same costs, opposite side; ordinary days are turned round too."""
    from perps import strategy_events as se
    from perps import strategy_fade as sf

    moves = pd.DataFrame({"market": "m", "side": [1.0, -1.0], "move": [5.0, -3.0]})

    def fake(self, reading, stage):
        assert reading == "F-scheduled-energy"
        self.signals = moves.copy()

    monkeypatch.setattr(se.Daily, "__init__", fake)
    monkeypatch.setattr(se.Daily, "ordinary", lambda self: moves.copy())
    test = sf.make("B-scheduled-energy", "check")
    assert list(test.signals["side"]) == [-1.0, 1.0]
    assert list(test.ordinary()["move"]) == [-5.0, 3.0]


def test_own_trades_are_those_crude_did_not_make():
    from perps.strategy_fade_products import RBOB, WTI, own_trades

    def trades(market, rows):
        return pd.DataFrame([{"market": market, "opened": pd.Timestamp(a, tz="UTC"), "closed": pd.Timestamp(b, tz="UTC"),
                              "side": s} for a, b, s in rows])

    crude = trades(WTI, [("2024-01-02", "2024-01-09", 1)])
    products = trades(RBOB, [("2024-01-03", "2024-01-10", 1), ("2024-01-03", "2024-01-10", -1), ("2024-01-09", "2024-01-16", 1)])
    assert list(own_trades(products, crude)["own"]) == [False, True, True]
