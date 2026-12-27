"""Weather signals on made-up temperatures. No network."""

import numpy as np
import pandas as pd
import pytest

from perps import weather
from perps.weather_download import CITIES, LIVE, live_url, past_url, spans

DAYS = pd.date_range("1999-01-01", "2016-12-31")


@pytest.fixture(scope="module")
def made_up():
    rng = np.random.default_rng(1)
    t = 14 - 14 * np.cos((DAYS.dayofyear - 15) / 365.25 * 2 * np.pi) + pd.Series(rng.normal(0, 4, len(DAYS))).rolling(4, min_periods=1).mean().to_numpy()
    actuals = pd.concat([pd.DataFrame({"time": DAYS + pd.Timedelta(hours=h), **dict.fromkeys(CITIES, t)}) for h in (12, 24)])
    by_day = pd.Series(t, DAYS)
    rows = []
    for run in pd.bdate_range("2009-10-01", "2016-11-30"):
        for step in range(12, 241, 12):
            ahead = (step - 12) // 24
            value = by_day[run + pd.Timedelta(days=ahead)] + 1.5 + rng.normal(0, 0.3 * (ahead + 1))
            rows.append({"run": run, "member": "c00", "step": step, **dict.fromkeys(CITIES, value)})
    return pd.DataFrame(rows), actuals


def test_seasons_and_degrees():
    days = pd.DatetimeIndex(["2020-01-05", "2020-04-05", "2020-07-05", "2020-10-31", "2020-11-01"])
    assert weather.season(days).tolist() == [1, 0, -1, 0, 1]
    assert weather.degrees(np.array([8.333333, 28.333333]), 1).round(3).tolist() == [10.0, 0.0]
    assert weather.degrees(np.array([8.333333, 28.333333]), -1).round(3).tolist() == [0.0, 10.0]


def test_a_day_is_noon_and_the_next_midnight():
    times = pd.to_datetime(["2020-01-01 12:00", "2020-01-02 00:00", "2020-01-02 12:00"])
    actual = weather.demand_actual(pd.DataFrame({"time": times, **{c: [0.0, 10.0, 50.0] for c in CITIES}}))
    assert actual.index.tolist() == [pd.Timestamp("2020-01-01")]
    assert actual["heat"].iloc[0] == pytest.approx(weather.BASE - 5)


def test_bias_is_removed_and_change_compares_the_same_days(made_up):
    forecasts, actuals = made_up
    actual = weather.demand_actual(actuals)["heat"]
    raw = weather.demand_forecast(forecasts)["heat"]
    clean = weather.without_bias(raw, actual, 1)
    january = clean["2013-01":"2013-01"]
    truth = np.array([[actual[r + pd.Timedelta(days=d)] for d in clean] for r in january.index])
    assert abs((raw["2013-01":"2013-01"].to_numpy() - truth).mean() + 1.5) < 0.3
    assert abs((january.to_numpy() - truth).mean()) < 0.35
    # A forecast that never changes its mind gives no change, weekend or not.
    days = pd.bdate_range("2013-01-01", "2013-01-31")
    steady = pd.DataFrame([[(r + pd.Timedelta(days=d)).day * 1.0 for d in range(10)] for r in days], days)
    assert weather.change(steady).iloc[1:].eq(0).all()


def test_normal_uses_only_earlier_years(made_up):
    actual = weather.demand_actual(made_up[1])["heat"]
    day = pd.DatetimeIndex(["2012-01-10"])
    changed = actual.copy()
    changed["2011-01-20":] = 99.0
    assert weather.normal(actual, day).iloc[0] == weather.normal(changed, day).iloc[0]


def test_no_signal_changes_when_later_data_is_removed(made_up):
    forecasts, actuals = made_up
    cut = pd.Timestamp("2014-01-15")
    days = pd.bdate_range("2010-06-07", cut)
    full = weather.region(forecasts, actuals)
    # Actual readings arrive about 5 days late.
    early = weather.region(forecasts[forecasts["run"] <= cut], actuals[actuals["time"] <= cut - pd.Timedelta(days=5)])
    for rule in weather.SIDES.values():
        pd.testing.assert_series_equal(rule(full, days), rule(early, days))
        assert rule(full, days).abs().sum() > 0


def test_outlook_is_held_until_it_crosses_zero_or_the_season_ends():
    days = pd.DatetimeIndex(["2020-03-25", "2020-03-26", "2020-03-27", "2020-03-30", "2020-03-31", "2020-04-01"])
    seen = weather.Weather(pd.DataFrame(), pd.Series(dtype=float), pd.Series([1.2, 0.1, np.nan, -0.2, -1.5, -2.0], days))
    assert weather.outlook_side(seen, days).tolist() == [1, 1, 1, 0, -1, 0]


def test_trade_is_at_the_settlement_of_the_day_of_the_forecast():
    end = pd.bdate_range("2020-01-01", periods=80, tz="UTC") + pd.Timedelta(hours=21)
    close = 100 * np.exp(np.random.default_rng(0).normal(0, 0.02, 80).cumsum())
    days = pd.DataFrame({"start": end - pd.Timedelta(days=1), "end": end, "close": close})
    side = pd.Series(0.0, end.tz_localize(None).normalize())
    side.iloc[70:73] = -1.0
    table = weather.targets({"X": side}, {"X": days})
    assert table.index.tolist() == [days["start"][70], days["start"][73]]
    assert table["X"].iloc[0] < 0 and table["X"].iloc[1] == 0


def test_file_addresses_and_byte_ranges():
    run = pd.Timestamp("2015-01-07")
    assert past_url(run, "c00").endswith("2015/2015010700/c00/Days%3A1-10/tmp_2m_2015010700_c00.grib2")
    assert live_url(pd.Timestamp("2020-03-02"), "p01", 24) == f"{LIVE}/gefs.20200302/00/pgrb2a/gep01.t00z.pgrb2af24"
    assert live_url(pd.Timestamp("2024-01-15"), "c00", 24).endswith("atmos/pgrb2sp25/gec00.t00z.pgrb2s.0p25.f024")
    index = "1:0:d=1:PRES:surface:24 hour fcst:x\n2:50:d=1:TMP:2 m above ground:24 hour fcst:x\n3:90:d=1:DPT:2 m above ground:24 hour fcst:x"
    assert spans(index) == {24: (50, 89)}
