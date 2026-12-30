"""Volatility regimes and the options traded in them, on made-up data. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import check_vol_direction as cd, options as op, strategy_vol_direction as vd, strategy_vol_regimes as vr, vol_regime

DAYS = vr.first.calendar()


def path(n=2600, seed=0):
    rng, state, out, truth = np.random.default_rng(seed), 0, [], []
    for _ in range(n):
        state = state if rng.random() < 0.98 else 1 - state
        truth.append(state)
        out.append((14, 28)[state] * np.exp(rng.normal(0, 0.1)))
    return pd.Series(out, index=pd.bdate_range("2005-01-03", periods=n)), np.array(truth)


def test_regimes_are_found_without_looking_ahead(monkeypatch):
    level, truth = path()
    full = vol_regime.live(level, window=1000)
    assert (full["high"] == truth[-len(full):]).mean() > 0.97
    assert full["low_average"].iloc[0] == pytest.approx(14, rel=0.1) and full["high_average"].iloc[0] == pytest.approx(28, rel=0.1)
    short = vol_regime.live(level.iloc[:2100], window=1000)
    pd.testing.assert_series_equal(short["chance"], full["chance"].loc[: short.index[-1]])


def leg(right, goal, strike, mids, half=0.05, market="SPY", start=0):
    n = len(mids) - 1
    return [{"market": market, "day": DAYS[start], "weeks": n, "right": right, "goal": goal, "strike": strike, "spot": 100.0, "delta": goal if right == "C" else -goal, "end": DAYS[start + n],
             "at": DAYS[start + i], "mid": m, "half": half if i < n else 0.0, "bid": m - half, "ask": m + half} for i, m in enumerate(mids)]


def book(rows, high=0):
    r = pd.DataFrame({"high": high}, index=pd.bdate_range("2013-01-01", "2023-12-31"))
    return vr.Book(pd.DataFrame(rows), {"SPY": r})


def test_bought_call_and_sold_spread_add_up():
    b = book(leg("C", 0.3, 104.0, [1.0, 2.0, 5.0]) + leg("P", 0.25, 97.0, [0.8, 0.5, 0.0]) + leg("P", 0.1, 93.0, [0.3, 0.1, 0.0]))
    result, trades = vr.simulate(b, vr.SELL_SPREAD + [("C", 0.3, 1)], [], 2, "crossing", markets=("SPY",))
    paid = 1.0 - 0.8 + 0.3 + 3 * 0.05 + 3 * op.FEE
    assert result.equity.iloc[0] == pytest.approx(1e4 - 50 * (3 * 0.05 + 3 * op.FEE))
    assert result.equity.iloc[-1] == pytest.approx(1e4 + 50 * (5.0 - 0.01 - paid))
    assert trades["result_pct"].iloc[0] == pytest.approx(5.0 - 0.01 - paid)


def test_loss_on_a_spread_is_capped_at_its_width_less_the_credit():
    b = book(leg("P", 0.25, 97.0, [0.8, 6.0, 17.0]) + leg("P", 0.1, 93.0, [0.3, 3.0, 13.0]))
    result, _ = vr.simulate(b, vr.SELL_SPREAD, [], 2, "before", markets=("SPY",))
    assert result.equity.iloc[-1] == pytest.approx(1e4 - 50 * (4.0 - 0.5))


def test_same_option_bought_and_sold_is_not_traded():
    b = book(leg("P", 0.25, 97.0, [0.8, 0.5, 0.0]) + leg("P", 0.1, 93.0, [0.3, 0.1, 0.0]) + leg("P", 0.3, 97.0, [0.8, 0.5, 0.0]))
    p = b.package("SPY", DAYS[0], 2, vr.SELL_SPREAD + [("P", 0.3, 1)])
    assert p["count"] == 1 and p["mid"][0] == pytest.approx(0.3)


def test_regime_picks_the_legs_and_a_change_closes_them():
    r = pd.DataFrame({"high": 0}, index=pd.bdate_range("2013-01-01", "2023-12-31"))
    r.loc[DAYS[1] - pd.Timedelta(days=1):, "high"] = 1
    b = vr.Book(pd.DataFrame(leg("C", 0.3, 104.0, [1.0, 2.0, 0.0]) + leg("P", 0.3, 96.0, [1.0, 1.0, 9.0], start=1)), {"SPY": r})
    assert b.high["SPY", DAYS[0]] == 0 and b.high["SPY", DAYS[1]] == 1
    kept, _ = vr.simulate(b, [("C", 0.3, 1)], [("P", 0.3, 1)], 2, "before", markets=("SPY",))
    shut, trades = vr.simulate(b, [("C", 0.3, 1)], [("P", 0.3, 1)], 2, "before", switch=True, markets=("SPY",))
    assert kept.equity.iloc[1] == shut.equity.iloc[1] and shut.equity.iloc[-1] > kept.equity.iloc[-1]
    assert trades["high"].tolist() == [0, 1]


def test_today_is_not_used_for_the_regime():
    r = pd.DataFrame({"high": 0}, index=pd.bdate_range("2013-01-01", "2023-12-31"))
    r.loc[DAYS[5], "high"] = 1
    assert vr.before(r, DAYS[5]) == 0


def test_count_of_combinations():
    c = vr.combinations()
    assert len(c) == 66 and sum(x["main"] for x in c) == 7


def test_falling_from_a_high_level_is_not_the_rising_state():
    rng = np.random.default_rng(1)
    drift = np.tile(np.r_[np.full(120, -0.01), np.full(30, 0.04)], 18)
    level = pd.Series(15 * np.exp(np.cumsum(drift + rng.normal(0, 0.03, 2700))), index=pd.bdate_range("2005-01-03", periods=2700))
    d = vol_regime.live(level, window=1000, span=10)
    truth = pd.Series(drift > 0, index=level.index)[d.index]
    assert ((d["high"] == 1) == truth).mean() > 0.9
    assert d["low_average"].iloc[0] < 0 < d["high_average"].iloc[0]
    after_peak = truth.shift(20, fill_value=False) & ~truth  # still near the top, already falling for a while
    assert d["high"][after_peak & ~truth.shift(13, fill_value=False)].mean() < 0.05
    short = vol_regime.live(level.iloc[:2100], window=1000, span=10)
    pd.testing.assert_series_equal(short["chance"], d["chance"].loc[: short.index[-1]])


def test_direction_combinations():
    c = vd.combinations({s: None for s in vd.SPANS})
    assert len(c) == 77 == vd.TRIES - 92 and [x["name"] for x in c if x["main"]] == list(vd.structures(0.3))
    assert vd.structures(0.3)["Sell only when falling"][1] == [("P", 0.3, 1)]


def test_size_follows_the_regime_at_entry():
    rows = leg("C", 0.3, 104.0, [1.0, 2.0, 5.0])
    plain, _ = vr.simulate(book(rows), [("C", 0.3, 1)], [], 2, "before", markets=("SPY",))
    big, _ = vr.simulate(book(rows), [("C", 0.3, 1)], [], 2, "before", markets=("SPY",), size=(1.2, 0.8))
    assert big.equity.iloc[-1] - 1e4 == pytest.approx(1.2 * (plain.equity.iloc[-1] - 1e4))
    small, _ = vr.simulate(book(rows, high=1), [], [("C", 0.3, 1)], 2, "before", markets=("SPY",), size=(1.2, 0.8))
    assert small.equity.iloc[-1] - 1e4 == pytest.approx(0.8 * (plain.equity.iloc[-1] - 1e4))


def test_verdict_of_the_check():
    good = dict(total_return=0.1, beyond_a_year=0.02, beyond_low95=0.001, beyond_halfway=0.01, beyond_without_best_quarter=0.01, sharpe=1.2, etf_sharpe=1.0,
                worst_fall=-0.05, same_risk_worst_fall=-0.06)
    assert cd.verdict(pd.Series(good)) == "confirmed"
    assert cd.verdict(pd.Series(good | {"beyond_low95": -0.01})) == "open"
    assert cd.verdict(pd.Series(good | {"beyond_a_year": 0.0})) == "dropped"
