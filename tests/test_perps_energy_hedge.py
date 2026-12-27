"""Hedged funding on energy: index weights and accounting, on made-up prices."""

import numpy as np
import pandas as pd
import pytest

from perps import energy_hedge, load
from perps.energy_hedge import Data, blend

T = "KXWTIFUTURE"


def test_weights_match_the_filing():
    last = pd.Series(pd.to_datetime(["2026-10-20", "2026-11-20"]), index=[1, 2])
    day = pd.Timestamp("2026-09-30")  # 20 and 51 days before the expiries
    assert blend(day, last)[1] == pytest.approx(21 / 31)
    assert len(blend(pd.Timestamp("2026-10-15"), last)) == 2
    assert blend(pd.Timestamp("2026-10-16"), last) == {2: 1.0}  # out two trading days before the last


def made_up(funding_rate=0.0, near=60.0, far=60.0, premium=0.0):
    days = pd.date_range("2026-11-02", "2026-11-13", freq="B")
    times = energy_hedge.at_half_past(days)
    last = pd.to_datetime(pd.Series(energy_hedge.TERMS[T].last_days))
    weights = pd.DataFrame([blend(d, last) for d in days], index=times).reindex(columns=last.index).fillna(0.0)
    futures = pd.DataFrame(60.0, index=times, columns=last.index)
    futures[197], futures[198] = near, far
    futures = futures.add(np.arange(len(days)) * 0.5, axis=0)  # the price level rises
    mid = (futures * weights).sum(axis=1) + premium
    quotes = pd.DataFrame({"bid_open": mid, "ask_open": mid})
    funding = pd.DataFrame({"time": times, "rate": funding_rate, "mark": mid.to_numpy() / 100})
    return Data(T, quotes, futures, futures * 0.0, weights, funding, 0.01)


def run(d, monkeypatch, **kwargs):
    monkeypatch.setitem(energy_hedge.TERMS, T, energy_hedge.Terms(100, 0.0, 0.0, energy_hedge.TERMS[T].last_days))
    monkeypatch.setitem(energy_hedge.config.TAKER_FEE_BP, "energy", 0.0)
    return energy_hedge.simulate(d, energy_hedge.always(d.mid), **kwargs)


def test_flat_curve_and_no_funding_earn_nothing_whatever_the_price_does(monkeypatch):
    assert run(made_up(), monkeypatch).equity.iloc[-1] == pytest.approx(10_000)


def test_short_gains_the_slide_and_pays_funding(monkeypatch):
    d = made_up(near=61.0, far=60.0)
    result = run(d, monkeypatch)
    units = 10_000 / d.mid.iloc[0]
    # The index drops 1/31 of the gap between the months each calendar day, for 11 days.
    assert result.equity.iloc[-1] - 10_000 == pytest.approx(units * 11 / 31, rel=1e-6)
    d.funding["rate"] = -0.001
    cost = 10_000 - run(d, monkeypatch).equity.iloc[-1] + units * 11 / 31
    each = np.floor(0.001 * d.funding["mark"].iloc[1:] / load.KALSHI_TICK + 1e-9) * load.KALSHI_TICK
    assert cost == pytest.approx(units * 100 * each.sum(), rel=1e-6)


def test_signal_is_the_slide(monkeypatch):
    d = made_up(near=61.0, far=60.0)
    assert d.slide.iloc[0] == pytest.approx(1 / 31 / d.mid.iloc[0] * 1e4, rel=1e-6)


def test_costs_are_charged_on_both_legs_and_the_parts_add_up():
    d = made_up()
    result = energy_hedge.simulate(d, energy_hedge.always(d.mid))
    p = result.parts()
    assert p["net"] == pytest.approx(p["price_moves"] - p["fees"] - p["spread"] - p["funding"])
    assert result.fills["quantity"].groupby(result.fills["market"]).sum().abs().max() < 1e-9
    assert p["fees"] > 2 * 10_000 * 2.4e-4


def test_whole_contracts_still_match_the_perp():
    d = made_up()
    fills = energy_hedge.simulate(d, energy_hedge.always(d.mid), capital=50_000, whole=True).fills
    perp = fills["market"] == T
    first = fills[fills["time"] == fills["time"].iloc[0]]
    assert first.loc[~perp, "quantity"].sum() == pytest.approx(-first.loc[perp, "quantity"].sum()) == 800
    assert (fills.loc[~perp, "quantity"] % 100 == 0).all()
