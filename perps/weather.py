"""Weather signals from forecasts and readings known at the time. See docs/perps/rules/strategy-weather.md.

Demand is heating degrees in winter and cooling degrees in summer. Every signal is dated by the
day it can be traded: the forecast of 00:00 UTC that day, or readings at least 6 days old.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import trend
from perps.weather_download import DAYS_AHEAD, OUT, US

BASE = (65 - 32) / 1.8  # degrees Celsius
WINTER, SUMMER = (11, 12, 1, 2, 3), (6, 7, 8, 9)
NORTHEAST = ("New York", "Philadelphia", "Boston", "Providence", "Hartford")
NORMAL_YEARS, NORMAL_DAYS = 10, 7
BIAS_DAYS, BIAS_WAIT, BIAS_LEAST = 365, 10, 60
SCALE_VALUES, SCALE_LEAST = 250, 100
SO_FAR_DAYS, SO_FAR_WAIT = 30, 6
LONGEST_WAIT = 5  # calendar days between two forecasts that may be compared


def season(days: pd.DatetimeIndex) -> np.ndarray:
    """1 in winter, -1 in summer, 0 between."""
    return np.where(days.month.isin(WINTER), 1, np.where(days.month.isin(SUMMER), -1, 0))


def degrees(temperature, sign):
    """Heating degrees for sign 1, cooling degrees for sign -1."""
    return np.maximum(sign * (BASE - temperature), 0.0)


def weights(cities) -> np.ndarray:
    people = np.array([US[c][2] for c in cities])
    return people / people.sum()


def demand_actual(actuals: pd.DataFrame, cities=tuple(US)) -> pd.DataFrame:
    """Columns heat and cool, a row per day: the average of 12:00 and the next 00:00 UTC."""
    t = actuals.set_index("time")[list(cities)].sort_index()
    noon = t[t.index.hour == 12]
    night = t[t.index.hour == 0]
    noon.index, night.index = noon.index.normalize(), night.index.normalize() - pd.Timedelta(days=1)
    day = ((noon + night) / 2).dropna()
    w = weights(cities)
    return pd.DataFrame({"heat": degrees(day, 1) @ w, "cool": degrees(day, -1) @ w}, day.index)


def demand_forecast(forecasts: pd.DataFrame, cities=tuple(US)) -> dict[str, pd.DataFrame]:
    """For heat and cool: a row per run, a column per day ahead (0 is the run's own day)."""
    f = forecasts.assign(ahead=(forecasts["step"] - 12) // 24)
    grouped = f.groupby(["run", "member", "ahead"])[list(cities)]
    day = grouped.mean()[(grouped.size() == 2).to_numpy()]
    w = weights(cities)
    out = {}
    for name, sign in (("heat", 1), ("cool", -1)):
        value = pd.Series(degrees(day, sign) @ w, day.index)
        out[name] = value.groupby(["run", "ahead"]).mean().unstack("ahead").reindex(columns=range(DAYS_AHEAD))
    return out


def normal(actual: pd.Series, days: pd.DatetimeIndex) -> pd.Series:
    """Average within a week of the same date over the 10 years before."""
    smooth = actual.asfreq("D").rolling(2 * NORMAL_DAYS + 1, center=True, min_periods=NORMAL_DAYS).mean()
    past = [smooth.reindex(days - pd.DateOffset(years=n)).to_numpy() for n in range(1, NORMAL_YEARS + 1)]
    return pd.Series(np.mean(past, axis=0), days)


def without_bias(forecast: pd.DataFrame, actual: pd.Series, sign: int) -> pd.DataFrame:
    """Take off the average miss at each day ahead, from days already known, same season."""
    out = forecast.copy()
    for ahead in forecast:
        valid = forecast.index + pd.Timedelta(days=ahead)
        miss = pd.Series(forecast[ahead].to_numpy() - actual.reindex(valid).to_numpy(), valid)
        miss = miss[season(valid) == sign].dropna()
        total = miss.cumsum()
        last = forecast.index - pd.Timedelta(days=BIAS_WAIT)
        b = miss.index.searchsorted(last, "right")
        a = miss.index.searchsorted(last - pd.Timedelta(days=BIAS_DAYS), "right")
        running = np.r_[0.0, total.to_numpy()]
        count = b - a
        mean = np.divide(running[b] - running[a], count, out=np.full(len(count), np.nan), where=count >= BIAS_LEAST)
        out[ahead] = forecast[ahead] - mean
    return out


def change(forecast: pd.DataFrame) -> pd.Series:
    """Average move since the previous run, over the days both cover."""
    out = {}
    for before, now in zip(forecast.index[:-1], forecast.index[1:], strict=True):
        gap = (now - before).days
        if gap <= LONGEST_WAIT:
            out[now] = np.mean(forecast.loc[now].to_numpy()[:DAYS_AHEAD - gap] - forecast.loc[before].to_numpy()[gap:])
    return pd.Series(out, dtype=float).reindex(forecast.index)


def gap_to_normal(forecast: pd.DataFrame, actual: pd.Series) -> pd.Series:
    ahead = [forecast[d] - normal(actual, forecast.index + pd.Timedelta(days=d)).to_numpy() for d in forecast]
    return pd.concat(ahead, axis=1).mean(axis=1, skipna=False)


def scaled(values: pd.Series) -> pd.Series:
    """In units of the typical size of the values before it."""
    values = values.dropna()
    usual = np.sqrt((values**2).rolling(SCALE_VALUES, min_periods=SCALE_LEAST).mean()).shift(1)
    return values / usual


@dataclass
class Weather:
    """One region. Series are dated by run and in units of their usual size."""

    actual: pd.DataFrame
    revision: pd.Series
    outlook: pd.Series

    def so_far(self, day: pd.Timestamp) -> float:
        """Demand less normal over the 30 days that ended 6 days before ``day``."""
        days = pd.date_range(end=day - pd.Timedelta(days=SO_FAR_WAIT), periods=SO_FAR_DAYS)
        kind = self.actual["heat" if season(pd.DatetimeIndex([day]))[0] == 1 else "cool"]
        return float((kind.reindex(days) - normal(kind, days)).mean(skipna=False))


def read(kind: str) -> pd.DataFrame:
    return pd.concat([pd.read_parquet(p) for p in sorted((OUT / kind).glob("*.parquet"))], ignore_index=True)


def region(forecasts: pd.DataFrame, actuals: pd.DataFrame, cities=tuple(US)) -> Weather:
    actual, forecast = demand_actual(actuals, cities), demand_forecast(forecasts, cities)
    revision, outlook = [], []
    for kind, sign in (("heat", 1), ("cool", -1)):
        clean = without_bias(forecast[kind], actual[kind], sign)
        inside = season(clean.index) == sign
        revision.append(scaled(change(clean)[inside]))
        outlook.append(scaled(gap_to_normal(clean, actual[kind])[inside]))
    return Weather(actual, pd.concat(revision).sort_index(), pd.concat(outlook).sort_index())


# Sides for each trading day. ``days`` are dates with a settlement; a side is traded at that settlement.

def allowed(days: pd.DatetimeIndex, winter_only: bool) -> np.ndarray:
    kind = season(days)
    return kind == 1 if winter_only else kind != 0


def revision_side(weather: Weather, days: pd.DatetimeIndex) -> pd.Series:
    value = weather.revision.reindex(days)
    return np.sign(value).where(value.abs() >= 1, 0.0)


def outlook_side(weather: Weather, days: pd.DatetimeIndex) -> pd.Series:
    side, out = 0.0, []
    for value, kind in zip(weather.outlook.reindex(days), season(days), strict=True):
        if not kind:
            side = 0.0
        elif value == value:  # a missing forecast leaves the position alone
            if side and value * side <= 0:
                side = 0.0
            if abs(value) >= 1:
                side = float(np.sign(value))
        out.append(side)
    return pd.Series(out, days)


def season_side(weather: Weather, days: pd.DatetimeIndex) -> pd.Series:
    """Decided on the first trading day of a month from the month before, for that month."""
    month = days.to_period("M")
    first = pd.Series(days, days).groupby(month).min()
    kind = season(days)
    out = pd.Series(0.0, days)
    for m, day in first.items():
        before = (m - 1).to_timestamp()
        same = season(pd.DatetimeIndex([before]))[0]
        if same and same == season(pd.DatetimeIndex([day]))[0]:
            value = weather.so_far(m.to_timestamp())
            out[month == m] = np.sign(value) if value == value else 0.0
    return out.where(kind != 0, 0.0)


SIDES = {"R": revision_side, "O": outlook_side, "S": season_side}


def targets(sides: dict[str, pd.Series], days: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Account shares, set when a side changes. ``sides`` are indexed by trading date.

    The backtester fills at the first candle that starts at or after a decision, so the row is
    stamped with the start of the candle whose settlement it trades at.
    """
    table = {}
    for market, side in sides.items():
        d = days[market]
        vol = trend.yearly_vol(d.set_index("end")["close"], trend.VOL_DAYS).shift(1).to_numpy()
        now = np.where(np.isnan(vol), 0.0, side.to_numpy())
        weight = pd.Series(now * trend.RISK / np.where(np.isnan(vol), 1.0, vol) / len(sides), pd.DatetimeIndex(d["start"]))
        turned = np.r_[now[0] != 0, now[1:] != now[:-1]]
        table[market] = weight[turned]
    return pd.DataFrame(table).sort_index()
