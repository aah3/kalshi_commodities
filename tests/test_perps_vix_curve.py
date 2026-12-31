"""The VIX curve rule on made-up prices. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import vix_curve as vc


def days(n=5, **over):
    index = pd.bdate_range("2020-01-06", periods=n, tz="UTC") + pd.Timedelta(hours=21)
    return pd.DataFrame({"ratio": 0.9, "rising": 0, "vixy_open": 100.0, "vixy": 100.0, "spy_open": 50.0, "spy": 50.0} | over, index=index)


def test_signal_trades_at_the_next_open_only():
    d = days(4, ratio=[1.2, 0.9, 0.9, 0.9], vixy_open=[100, 100, 50, 50], vixy=[100, 100, 50, 50])
    r = vc.simulate(d, vc.targets(d, vc.VERSIONS[0]), "free")
    assert r.equity.iloc[-1] == pytest.approx(1e4)  # the halving happened before the first short could open


def test_doubling_costs_a_tenth():
    d = days(4, vixy_open=[100, 100, 200, 200], vixy=[100, 100, 200, 200])
    r = vc.simulate(d, vc.targets(d, vc.VERSIONS[0]), "free")
    assert r.equity.iloc[2] == pytest.approx(9e3)


def test_costs_and_parts_add_up():
    rng = np.random.default_rng(0)
    p = 100 * np.exp(np.cumsum(rng.normal(0, 0.04, 200)))
    d = days(200, vixy_open=p * 1.01, vixy=p, ratio=rng.uniform(0.8, 1.2, 200))
    r = vc.simulate(d, vc.targets(d, vc.VERSIONS[1]), "base")
    assert r.fills["spread"].sum() == pytest.approx((r.fills["quantity"].abs() * r.fills["mid"]).sum() * 0.001)
    assert r.parts()["net"] == pytest.approx(r.price_moves - r.fills["spread"].sum() - r.payments["paid"].sum())
    assert r.equity.iloc[-1] < vc.simulate(d, vc.targets(d, vc.VERSIONS[1]), "free").equity.iloc[-1]


def test_versions():
    d = days(3, ratio=[0.92, 0.97, 1.1], rising=[1, 0, 0])
    assert vc.targets(d, vc.VERSIONS[0])["vixy"].tolist() == [-0.1, -0.1, 0]
    assert vc.targets(d, vc.VERSIONS[0], 0.95)["vixy"].tolist() == [-0.1, 0, 0]
    assert vc.targets(d, vc.VERSIONS[1])["vixy"].tolist() == [-0.1, -0.1, 0.1]
    assert vc.targets(d, vc.VERSIONS[3])["vixy"].tolist() == [0, -0.1, 0]


def test_hedge_removes_share_moves():
    rng = np.random.default_rng(1)
    x = rng.normal(0, 0.01, 400)
    spy, vixy = 50 * np.cumprod(1 + x), 100 * np.cumprod(1 - 4 * x)
    d = days(400, spy=spy, spy_open=np.r_[50, spy[:-1]], vixy=vixy, vixy_open=np.r_[100, vixy[:-1]])
    want = vc.targets(d, vc.VERSIONS[2])
    assert want["spy"].iloc[-1] == pytest.approx(-0.4) and (want.iloc[:50] == 0).all().all()
    assert vc.simulate(d, want, "free").equity.pct_change().std() < 1e-6
