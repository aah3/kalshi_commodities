"""The volatility sleeve on made-up returns. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import strategy_vol_sleeve as sv


def made_up(n=300, seed=0):
    rng = np.random.default_rng(seed)
    index = pd.date_range("2013-04-05 20:00", periods=n, freq="7D", tz="UTC")
    return pd.Series(rng.normal(0.002, 0.02, n), index), pd.DataFrame(rng.normal(0, 0.01, (n, 3)) * [1, 2, 3], index, list(sv.ALONE))


def test_every_sleeve_swings_three_percent():
    _, r = made_up()
    out = sv.scaled(r, sv.scales(r))
    assert (out.std() * np.sqrt(52)).to_numpy() == pytest.approx([0.03] * 4)


def test_a_sleeve_that_is_only_shares_adds_nothing():
    stocks, _ = made_up()
    whole, same, rest, size = sv.compare(stocks * 0.2, stocks)
    assert size == pytest.approx(1.2) and np.allclose(whole, same) and np.allclose(rest, 0)


def test_an_edge_shows_and_a_loss_does_not():
    stocks, r = made_up()
    noise = r["Put spreads"] - r["Put spreads"].mean()
    make = lambda edge: noise * 0.2 + edge  # noqa: E731
    begin = stocks.index[0] - pd.Timedelta(days=7)
    good, _ = sv.row("x", make(0.001), make(0.0009), make(0.0011), stocks, begin)
    bad, _ = sv.row("x", make(-0.001), make(-0.0011), make(-0.0009), stocks, begin)
    assert good["better_before_costs"] > good["better_a_year"] > good["better_high_costs"] > 0 > bad["better_a_year"]
    assert sv.verdict(pd.Series(bad)) == "dropped" and sv.verdict(pd.Series(good)) in ("open", "confirmed")
