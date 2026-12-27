"""Temperatures at fixed cities: what NOAA forecast each weekday, and what happened.

python -m perps.weather_download forecasts   # about 40 minutes, resumable
python -m perps.weather_download actuals     # about 10 minutes, resumable

Free public archives, no key. The grids are far too big to keep (over 100 GB), so only the
city values are saved; the address of every grid can be rebuilt from the functions here.

- Forecasts to 2019: NOAA's GEFS version 12 rerun over past dates, from that day's data only.
- Forecasts from 2020: the GEFS runs as sent out at the time (version 12 since 23 September 2020).
- Actual temperatures: ERA5 from ECMWF, as published by Google. The last few months are preliminary.

A day is the average of 12:00 and the following 00:00 UTC, near the US low and high.
"""

from __future__ import annotations

import argparse
import re
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests

from perps import config

OUT = config.DATA_DIR / "clean" / "weather"
PAST = "https://noaa-gefs-retrospective.s3.amazonaws.com/GEFSv12/reforecast"
LIVE = "https://noaa-gefs-pds.s3.amazonaws.com"
ERA5 = "https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3"
MEMBERS = ("c00", "p01", "p02")
DAYS_AHEAD = 10
STEPS = tuple(range(12, 24 * DAYS_AHEAD + 1, 12))
FORECASTS_FROM, ACTUALS_FROM = "2009-10-01", "1991-01-01"
VERSION_12 = pd.Timestamp("2020-09-24")

# Latitude, longitude, metro population in millions (2020 census; Europe: Eurostat, rounded).
US = {
    "New York": (40.78, -73.97, 20.1), "Los Angeles": (34.05, -118.25, 13.2), "Chicago": (41.98, -87.90, 9.6),
    "Dallas": (32.90, -97.04, 7.6), "Houston": (29.76, -95.37, 7.1), "Washington": (38.94, -77.46, 6.4),
    "Philadelphia": (39.95, -75.17, 6.2), "Miami": (25.79, -80.32, 6.1), "Atlanta": (33.64, -84.43, 6.1),
    "Boston": (42.36, -71.10, 4.9), "Phoenix": (33.43, -112.01, 4.8), "San Francisco": (37.62, -122.38, 4.7),
    "Detroit": (42.21, -83.35, 4.4), "Seattle": (47.45, -122.31, 4.0), "Minneapolis": (44.88, -93.22, 3.7),
    "Tampa": (27.98, -82.53, 3.2), "Denver": (39.85, -104.66, 3.0), "Baltimore": (39.18, -76.67, 2.8),
    "St. Louis": (38.75, -90.37, 2.8), "Charlotte": (35.21, -80.94, 2.7), "Pittsburgh": (40.49, -80.23, 2.4),
    "Cleveland": (41.41, -81.85, 2.1), "Kansas City": (39.30, -94.71, 2.2), "Indianapolis": (39.72, -86.29, 2.1),
    "Hartford": (41.77, -72.67, 1.2), "Providence": (41.82, -71.41, 1.7),
}
EUROPE = {
    "London": (51.48, -0.45, 14.0), "Paris": (48.86, 2.35, 12.0), "Berlin": (52.52, 13.40, 5.0),
    "Essen": (51.45, 7.01, 5.1), "Amsterdam": (52.31, 4.76, 2.9), "Milan": (45.46, 9.19, 4.3),
    "Madrid": (40.42, -3.70, 6.7), "Warsaw": (52.23, 21.01, 3.1),
}
CITIES = {**US, **EUROPE}
_session = None


def get(url: str, span: tuple[int, int | None] | None = None) -> bytes | None:
    """Body, or None if the file does not exist. Other failures are retried."""
    global _session
    if _session is None:
        _session = requests.Session()
        _session.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=32))
    headers = {"Range": f"bytes={span[0]}-{'' if span[1] is None else span[1]}"} if span else {}
    for attempt in range(6):
        try:
            reply = _session.get(url, headers=headers, timeout=60)
            if reply.status_code == 404:
                return None
            reply.raise_for_status()
            return reply.content
        except requests.RequestException:
            if attempt == 5:
                raise
            time.sleep(2**attempt)
    return None


def past_url(run: pd.Timestamp, member: str) -> str:
    stamp = f"{run:%Y%m%d}00"
    return f"{PAST}/{run:%Y}/{stamp}/{member}/Days%3A1-10/tmp_2m_{stamp}_{member}.grib2"


def live_url(run: pd.Timestamp, member: str, step: int) -> str:
    name = f"ge{member}.t00z"
    if run < VERSION_12:
        return f"{LIVE}/gefs.{run:%Y%m%d}/00/pgrb2a/{name}.pgrb2af{step:02d}"
    return f"{LIVE}/gefs.{run:%Y%m%d}/00/atmos/pgrb2sp25/{name}.pgrb2s.0p25.f{step:03d}"


def spans(index: str) -> dict[int, tuple[int, int | None]]:
    """Forecast hour: first and last byte of its 2-metre temperature."""
    lines = [line.split(":") for line in index.splitlines() if line]
    out = {}
    for i, line in enumerate(lines):
        hour = re.fullmatch(r"(\d+) hour fcst", line[5])
        if line[3] == "TMP" and line[4] == "2 m above ground" and hour:
            later = [int(x[1]) for x in lines[i + 1:] if int(x[1]) > int(line[1])]
            out[int(hour[1])] = (int(line[1]), later[0] - 1 if later else None)
    return out


def pick(grid: np.ndarray) -> np.ndarray:
    """Celsius at the nearest point to each city. Grid: north to south, 0 to 360 east."""
    rows, columns = grid.shape
    step = 360 / columns
    return np.array([grid[round((90 - lat) / step), round((lon % 360) / step) % columns]
                     for lat, lon, _ in CITIES.values()], dtype="float32") - 273.15


def decode(message: bytes) -> np.ndarray:
    import eccodes

    handle = eccodes.codes_new_from_message(message)
    try:
        if eccodes.codes_get(handle, "latitudeOfFirstGridPointInDegrees") != 90 or eccodes.codes_get(handle, "longitudeOfFirstGridPointInDegrees") != 0:
            raise ValueError("unexpected grid")
        shape = eccodes.codes_get(handle, "Nj"), eccodes.codes_get(handle, "Ni")
        return pick(eccodes.codes_get_values(handle).reshape(shape))
    finally:
        eccodes.codes_release(handle)


def forecast(run: pd.Timestamp, member: str, threads: ThreadPoolExecutor) -> list[dict]:
    """City temperatures for each step of one run. Missing files give no rows."""
    if run.year < 2020:
        url = past_url(run, member)
        index = get(url + ".idx")
        where = spans(index.decode()) if index else {}
        jobs = [(url, where[s], s) for s in STEPS if s in where]
    else:
        def locate(step):
            url = live_url(run, member, step)
            index = get(url + ".idx")
            where = spans(index.decode()) if index else {}
            return (url, where[step], step) if step in where else None
        jobs = [j for j in threads.map(locate, STEPS) if j]
    bodies = threads.map(lambda j: get(j[0], j[1]), jobs)
    return [{"run": run, "member": member, "step": step, **dict(zip(CITIES, decode(body), strict=True))}
            for (_, _, step), body in zip(jobs, bodies, strict=True) if body]


def forecast_month(month: str) -> str:
    path = OUT / "forecasts" / f"{month}.parquet"
    if path.exists():
        return f"{month} kept"
    period = pd.Period(month, "M")
    runs = [d for d in pd.bdate_range(period.start_time, period.end_time.normalize()) if d <= pd.Timestamp("2026-12-24")]
    with ThreadPoolExecutor(20) as threads:
        rows = [r for run in runs for m in MEMBERS for r in forecast(run, m, threads)]
    _save(pd.DataFrame(rows), path)
    return f"{month} {len(rows)} of {len(runs) * len(MEMBERS) * len(STEPS)}"


def actual_month(month: str) -> str:
    import numcodecs

    path = OUT / "actuals" / f"{month}.parquet"
    if path.exists():
        return f"{month} kept"
    period = pd.Period(month, "M")
    hours = pd.date_range(period.start_time, period.end_time, freq="12h")
    codec = numcodecs.Blosc()

    def one(when):
        number = int((when - pd.Timestamp("1900-01-01")) / pd.Timedelta(hours=1))
        body = get(f"{ERA5}/2m_temperature/{number}.0.0")
        if body is None:
            return None
        values = pick(np.frombuffer(codec.decode(body), "<f4").reshape(721, 1440))
        return None if np.isnan(values).any() else {"time": when, **dict(zip(CITIES, values, strict=True))}

    with ThreadPoolExecutor(12) as threads:
        rows = [r for r in threads.map(one, hours) if r]
    if rows:
        _save(pd.DataFrame(rows), path)
    return f"{month} {len(rows)} of {len(hours)}"


def _save(frame: pd.DataFrame, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    frame.to_parquet(part, index=False)
    part.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["forecasts", "actuals"])
    what = parser.parse_args().what
    first, work = (FORECASTS_FROM, forecast_month) if what == "forecasts" else (ACTUALS_FROM, actual_month)
    months = [str(p) for p in pd.period_range(first, "2026-12", freq="M")]
    with ProcessPoolExecutor(6) as pool:
        for line in pool.map(work, months):
            print(line, flush=True)


if __name__ == "__main__":
    main()
