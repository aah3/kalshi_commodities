"""Stage 1 measurements: coverage, gaps, spreads, depth, funding and tracking.

Writes small tables to docs/perps/tables. Runs no strategy.
"""

from __future__ import annotations

import json
from collections.abc import Callable

import numpy as np
import pandas as pd

from perps import config
from perps.rawstore import RawStore
from perps.sessions import minute_grid
from perps.stats import few_weeks_range

CLEAN = config.DATA_DIR / "clean"
TABLES = config.REPORT_DIR / "tables"
WIDE_BP = 50  # past this the mid says nothing about the price
MIN_GAP = 5  # minutes
ORDER_SIZES = (1_000, 5_000, 10_000, 50_000)
DAILY_HOUR = 16  # compare daily moves at 4 PM ET, when every market is open


def candles(ticker: str, period: int, in_session: bool = True) -> pd.DataFrame:
    frame = pd.read_parquet(CLEAN / "candles" / f"{ticker}_{period}.parquet")
    return frame[frame["in_session"]].reset_index(drop=True) if in_session else frame


def mid(frame: pd.DataFrame) -> pd.Series:
    return (frame["bid_close"] + frame["ask_close"]) / 2


def spread_bp(frame: pd.DataFrame) -> pd.Series:
    return (frame["ask_close"] - frame["bid_close"]) / mid(frame) * 1e4


def find_gaps(starts: pd.Series) -> tuple[pd.DataFrame, float]:
    """Runs of missing minutes inside normal trading hours, and those hours a week."""
    grid = minute_grid(starts)
    # A run continues across minutes that are normally closed, so a holiday is one gap.
    opened = grid.index[grid["normal"]]
    missing = ~grid.loc[grid["normal"], "present"].to_numpy()
    edges = np.flatnonzero(np.diff(np.r_[0, missing.astype(int), 0]))
    rows = [
        {"start": opened[a], "end": opened[b - 1] + pd.Timedelta(minutes=1),
         "open_minutes": int(b - a)}
        for a, b in zip(edges[::2], edges[1::2], strict=True)
    ]
    gaps = pd.DataFrame(rows, columns=["start", "end", "open_minutes"])
    return gaps, grid.loc[grid["normal"], "slot"].nunique() / 60


def week_bootstrap(frame: pd.DataFrame, when: str, stat: Callable, draws: int = 1000) -> tuple:
    """95% range from resampling whole calendar weeks. NaN when under four weeks."""
    local = frame[when].dt.tz_localize(None)
    groups = [g for _, g in frame.groupby(local.dt.to_period("W"))]
    if len(groups) < 4:
        return np.nan, np.nan
    rng = np.random.default_rng(0)
    values = [stat(pd.concat([groups[i] for i in rng.integers(0, len(groups), len(groups))]))
              for _ in range(draws)]
    return few_weeks_range(np.array(values), stat(frame), len(groups))


def coverage() -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, gap_rows = [], []
    for m in config.MARKETS:
        frame = candles(m.ticker, 1, in_session=False)
        gaps, hours = find_gaps(frame["start"])
        long_gaps = gaps[gaps["open_minutes"] >= MIN_GAP]
        one_sided = frame["bid_close"].isna() | frame["ask_close"].isna()
        rows.append({
            "ticker": m.ticker, "group": m.group,
            "first": frame["end_et"].iloc[0], "last": frame["end_et"].iloc[-1],
            "days": (frame["end"].iloc[-1] - frame["end"].iloc[0]).days,
            "minutes": len(frame), "open_hours_a_week": round(hours, 1),
            "missing_open_minutes": int(gaps["open_minutes"].sum()),
            "gaps_5min_plus": len(long_gaps),
            "longest_gap_min": int(gaps["open_minutes"].max()) if len(gaps) else 0,
            "leftover_candles": int((~frame["in_session"]).sum()),
            "one_sided_minutes": int(one_sided.sum()),
            "crossed_minutes": int((frame["ask_close"] <= frame["bid_close"]).sum()),
            "minutes_with_a_trade_pct": round((frame["volume"] > 0).mean() * 100, 1),
        })
        if len(long_gaps):  # an empty frame would turn the time columns into objects
            gap_rows.append(long_gaps.assign(ticker=m.ticker))
    gaps = pd.concat(gap_rows)[["ticker", "start", "end", "open_minutes"]]
    for column in ("start", "end"):
        gaps[column] = gaps[column].dt.tz_convert(config.EASTERN)
    return pd.DataFrame(rows), gaps


def spreads() -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, hourly = [], []
    for m in config.MARKETS:
        frame = candles(m.ticker, 1)
        frame["bp"] = spread_bp(frame)
        recent = frame[frame["end"] > frame["end"].max() - pd.Timedelta(days=30)]
        q = frame["bp"].quantile
        fee = config.TAKER_FEE_BP[m.group]
        rows.append({
            "ticker": m.ticker, "median_bp": q(0.5), "p90_bp": q(0.9), "p99_bp": q(0.99),
            "last30d_median_bp": recent["bp"].median(), "last30d_p90_bp": recent["bp"].quantile(0.9),
            "taker_fee_bp": fee,
            "round_trip_bp": 2 * fee + recent["bp"].median(),
            "round_trip_p90_bp": 2 * fee + recent["bp"].quantile(0.9),
        })
        # Label by candle start, so 18 means 6:00 to 6:59 PM ET.
        start = pd.DatetimeIndex(frame["start"]).tz_convert(config.EASTERN)
        table = frame.groupby([start.dayofweek, start.hour])["bp"].agg(["median", "count"])
        table.index.names = ["weekday", "hour_et"]
        hourly.append(table.reset_index().assign(ticker=m.ticker))
    by_hour = pd.concat(hourly).rename(columns={"median": "median_bp", "count": "minutes"})
    return pd.DataFrame(rows).round(2), by_hour[
        ["ticker", "weekday", "hour_et", "median_bp", "minutes"]].round(3)


def walk(levels: list[tuple[float, float]], dollars: float) -> float:
    """Average price to fill ``dollars`` from best level outward; NaN if too thin."""
    left, spent, bought = dollars, 0.0, 0.0
    for price, size in levels:
        take = min(size, left / price)
        spent, bought, left = spent + take * price, bought + take, left - take * price
        if left <= 1e-9:
            return spent / bought
    return np.nan


def book_stats(book: dict) -> dict:
    bids = sorted(((float(p), float(s)) for p, s in book["bids"]), reverse=True)
    asks = sorted((float(p), float(s)) for p, s in book["asks"])
    if not bids or not asks:
        return {}
    middle = (bids[0][0] + asks[0][0]) / 2
    out = {"spread_bp": (asks[0][0] - bids[0][0]) / middle * 1e4,
           "best_level_usd": min(bids[0][0] * bids[0][1], asks[0][0] * asks[0][1])}
    for bp in (5, 25):
        near = middle * bp / 1e4
        out[f"within_{bp}bp_usd"] = min(
            sum(p * s for p, s in bids if p >= middle - near),
            sum(p * s for p, s in asks if p <= middle + near))
    for size in ORDER_SIZES:
        cost = np.array([walk(asks, size) / middle - 1, 1 - walk(bids, size) / middle]) * 1e4
        out[f"cost_{size}_bp"] = cost.max()  # worse side; NaN if either side is too thin
    return out


def depth(store: RawStore) -> pd.DataFrame:
    """Median over all saved books, split by whether the market was open."""
    is_open = {}
    for key in store.keys("kalshi/markets/"):
        for m in json.loads(store.read(key))["markets"]:
            is_open[key.split("/")[-1], m["ticker"]] = (m["schedule"] or {}).get("is_open", True)
    rows = []
    for m in config.MARKETS:
        for key in store.keys(f"kalshi/orderbook/{m.ticker}/"):
            stamp = key.split("/")[-1]
            stats = book_stats(json.loads(store.read(key))["orderbook"])
            rows.append({"ticker": m.ticker, "open": is_open[stamp, m.ticker], "stamp": stamp, **stats})
    frame = pd.DataFrame(rows)
    grouped = frame.groupby(["ticker", "open"], sort=False)
    out = grouped.median(numeric_only=True)
    out.insert(0, "books", grouped.size())
    out.insert(1, "first_book_utc", grouped["stamp"].min())
    out.insert(2, "last_book_utc", grouped["stamp"].max())
    return out.reset_index().round(2)


def funding() -> tuple[pd.DataFrame, pd.DataFrame]:
    totals, monthly = [], []
    for m in config.MARKETS:
        frame = pd.read_parquet(CLEAN / "funding" / f"{m.ticker}.parquet")
        frame["bp"] = frame["rate"] * 1e4
        local = frame["time_et"].dt.tz_localize(None)
        per_day = frame.groupby(local.dt.normalize())["bp"].sum().rename("bp").reset_index(name="bp")
        low, high = week_bootstrap(per_day.assign(day=per_day["time_et"]), "day",
                                   lambda f: f["bp"].mean())
        paid = frame[frame["rate"] != 0]
        totals.append({
            "ticker": m.ticker, "payments": len(frame), "days": len(per_day),
            "mean_bp_a_day": per_day["bp"].mean(), "low95": low, "high95": high,
            "zero_pct": (frame["rate"] == 0).mean() * 100,
            "smallest_nonzero_bp": paid["bp"].abs().min(),
            "smallest_nonzero_usd": (paid["rate"].abs() * paid["mark"]).min(),
            "largest_abs_bp": frame["bp"].abs().max(),
            "times_et": " ".join(sorted(frame["time_et"].dt.strftime("%H:%M").unique())),
            "weekend_nonzero_pct": (frame.loc[local.dt.dayofweek >= 5, "rate"] != 0).mean() * 100,
        })
        month = per_day.groupby(per_day["time_et"].dt.strftime("%Y-%m"))["bp"].agg(["mean", "count"])
        month.index.name = "month"
        monthly.append(month.rename(columns={"mean": "bp_a_day", "count": "days"})
                       .reset_index().assign(ticker=m.ticker))
    by_month = pd.concat(monthly)[["ticker", "month", "bp_a_day", "days"]]
    return pd.DataFrame(totals).round(6), by_month.round(3)


def tracking() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Do outside prices move with Kalshi's mid? Only times when both have a price."""
    rows, monthly = [], []
    for m in config.MARKETS:
        if not m.binance:
            continue
        ours = candles(m.ticker, 60)
        wide = spread_bp(ours) > WIDE_BP
        ours = ours[~wide]
        ours = pd.Series(mid(ours).to_numpy(), index=ours["end"]).dropna()
        other = pd.read_parquet(CLEAN / "binance" / f"{m.binance}_klines.parquet")
        other = other.set_index("end")["close"]
        both = np.log(pd.DataFrame({"kalshi": ours, "binance": other}).dropna())
        step = both.index.to_series().diff() == pd.Timedelta(hours=1)
        hourly = both.diff()[step]
        shifted = {lag: both["kalshi"].diff()[step].corr(both["binance"].diff().shift(lag)[step])
                   for lag in (-1, 1)}
        eastern = both.index.tz_convert(config.EASTERN)
        daily = both[eastern.hour == DAILY_HOUR].diff().dropna()
        daily["day"] = daily.index.tz_convert(config.EASTERN).tz_localize(None).normalize()
        # A move across a multi-day hole is not a daily move; a weekend is allowed.
        days = daily["day"].diff().dt.days
        daily = daily[days.isna() | (days <= 3)]
        daily["error"] = daily["kalshi"] - daily["binance"]
        corr = lambda f: f["kalshi"].corr(f["binance"])  # noqa: E731
        low, high = week_bootstrap(daily, "day", corr)
        high = min(high, 1.0)  # a correlation cannot pass 1
        drift = week_bootstrap(daily, "day", lambda f: f["error"].mean() * 1e4)
        ours_f = pd.read_parquet(CLEAN / "funding" / f"{m.ticker}.parquet")
        other_f = pd.read_parquet(CLEAN / "binance" / f"{m.binance}_fundingRate.parquet")
        by_day = pd.DataFrame({
            name: f.groupby(f["time_et"].dt.tz_localize(None).dt.normalize())["rate"].sum() * 1e4
            for name, f in (("kalshi", ours_f), ("binance", other_f))}).dropna()
        rows.append({
            "ticker": m.ticker, "wide_hours_dropped": int(wide.sum()), "outside": m.binance, "outside_from": other.index[0].date(),
            "days": len(daily), "daily_corr": corr(daily), "low95": low, "high95": high,
            "daily_error_bp": daily["error"].std() * 1e4,
            "drift_bp_a_day": daily["error"].mean() * 1e4, "drift_low95": drift[0],
            "drift_high95": drift[1],
            "hourly_corr": hourly["kalshi"].corr(hourly["binance"]),
            "hourly_corr_1h_off": max(shifted.values()),
            "funding_corr": by_day["kalshi"].corr(by_day["binance"]),
            "kalshi_funding_bp": by_day["kalshi"].mean(), "outside_funding_bp": by_day["binance"].mean(),
        })
        for month, part in daily.groupby(daily["day"].dt.strftime("%Y-%m")):
            monthly.append({"ticker": m.ticker, "month": month, "days": len(part),
                            "daily_corr": corr(part) if len(part) > 4 else np.nan,
                            "daily_error_bp": part["error"].std() * 1e4})
    return pd.DataFrame(rows).round(4), pd.DataFrame(monthly).round(4)


def spot_check() -> pd.DataFrame:
    rows = []
    for m in config.MARKETS:
        if not m.spot:
            continue
        frame = candles(m.ticker, 60)
        frame = frame[frame["end_et"].dt.hour == DAILY_HOUR]
        ours = pd.Series(mid(frame).to_numpy(), index=frame["end_et"].dt.tz_localize(None).dt.normalize())
        spot = pd.read_parquet(CLEAN / "spot" / f"{m.spot}.parquet").set_index("date")["price"]
        both = np.log(pd.DataFrame({"kalshi": ours, "spot": spot[spot > 0]}).dropna()).diff().dropna()
        rows.append({"ticker": m.ticker, "spot": m.spot, "spot_first": spot.index[0].date(),
                     "spot_last": spot.index[-1].date(), "days": len(both),
                     "daily_corr": both["kalshi"].corr(both["spot"])})
    return pd.DataFrame(rows).round(3)


def manifest(store: RawStore) -> pd.DataFrame:
    """Every raw file with its source, fetch time and checksum."""
    columns = ["key", "url", "fetched_at", "bytes", "sha256", "final"]
    return pd.DataFrame(store.index.values())[columns].sort_values("key")


def run() -> None:
    store = RawStore(config.DATA_DIR / "raw")
    TABLES.mkdir(parents=True, exist_ok=True)
    cover, gaps = coverage()
    spread, by_hour = spreads()
    fund, fund_month = funding()
    track, track_month = tracking()
    tables = {
        "coverage": cover, "gaps": gaps, "spread": spread, "spread_by_hour": by_hour,
        "depth": depth(store), "funding": fund, "funding_by_month": fund_month,
        "tracking": track, "tracking_by_month": track_month, "spot_check": spot_check(),
        "instruments": pd.read_parquet(CLEAN / "instruments.parquet"),
        "manifest": manifest(store),
    }
    for name, table in tables.items():
        table.to_csv(TABLES / f"{name}.csv", index=False)
        print(f"{name}: {len(table)} rows")
