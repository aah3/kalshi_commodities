"""The high-volatility check on made-up quotes. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import check_put_spreads as cp, options as op, strategy_put_spreads as ps, strategy_vol_hedged as vh
from tests.test_perps_options import FRIDAYS, chain


def made(end_price):
    s = vh.smile(chain(FRIDAYS[0], 100.0).assign(day=FRIDAYS[0]), FRIDAYS)
    puts = s[(s["expiry"] == FRIDAYS[4]) & (s["right"] == "P")]
    days = pd.bdate_range(FRIDAYS[0], FRIDAYS[5])
    prices = pd.DataFrame({"close": 100.0, "overnight": 0.0}, index=days)
    prices.loc[FRIDAYS[4]:, "close"] = end_price
    return cp.one_sale("SPY", FRIDAYS[0], FRIDAYS[4], 4, puts, prices)


def test_quiet_market_keeps_the_credit_and_marks_decay():
    s = made(100.0)
    assert s["how"] == "lapsed" and 0.1 < s["tilt"] < 0.2 and s["etf"] == 0
    marks = list(s["marks"].values())
    assert marks[0] == pytest.approx(s["credit"], rel=0.15) and marks[-1] < marks[0] / 3
    assert ps.outcome(s, 0)[0] == pytest.approx(s["credit"] - 2 * op.FEE)


def test_crash_loses_the_width():
    s = made(80.0)
    assert s["how"] == "full loss" and s["paid"] == s["sold"] - s["bought"]
    assert s["share_moves"][FRIDAYS[4]] == pytest.approx(-20, abs=0.05)


def test_verdict():
    assert cp.verdict(5, 2, 0.5, 1, 1) == "confirmed"
    assert cp.verdict(5, 2, -0.5, 1, 1) == "open" and cp.verdict(5, 2, 0.5, 1, -1) == "open"
    assert cp.verdict(5, -1, -3, -2, -2) == "dropped" and cp.verdict(-1, 2, 1, 1, 1) == "dropped"


def test_cut_uses_the_day_before():
    v = cp.ps.index_closes("VIX") if (cp.load.CLEAN / "funds" / "VIX.parquet").exists() else None
    if v is None:
        pytest.skip("no downloaded data")
    v.index = v.index.tz_localize(None).normalize()
    level = cp.stormy("SPY")
    assert (level >= 22.33).all() and all(level[d] == v[v.index < d].iloc[-1] for d in level.index)
