"""Funding against the futures curve, on a curve that never moves."""

import numpy as np
import pandas as pd
import pytest

from perps.curve_check import compare


@pytest.mark.parametrize("share", [0.0, 0.5, 1.0])
def test_a_still_curve_shows_exactly_the_share_funding_pays(share):
    times = pd.date_range("2026-12-01", periods=30 * 24 + 1, freq="h", tz="UTC")
    near, far = pd.Series(100.0, times), pd.Series(97.0, times)
    weight = np.linspace(0, 1, len(times))
    perp = ((1 - weight) * near + weight * far) / 10  # quoted at a tenth
    slope = np.log(0.97) / 30
    funding = pd.DataFrame({"time": times[12::24], "rate": share * slope})
    row = compare(perp, near, far, 30, funding)
    assert row["share_of_slope_paid"] == pytest.approx(share, abs=1e-9)
    assert row["dated_futures_bp_day"] == pytest.approx(0)
    assert row["long_perp_shortfall_bp_day"] == pytest.approx(-(1 - share) * slope * 1e4)
    assert (row["next_month_weight_start"], row["next_month_weight_end"]) == pytest.approx((0, 1), abs=0.02)
