"""Turn raw responses into parquet. Missing quotes stay missing; nothing is filled."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pandas as pd

from perps import config
from perps.rawstore import RawStore
from perps.sessions import session_minutes

NO_ASK = 9e14  # an empty ask is int64 max / 10,000 = 922337203685477.5807
KLINE_COLUMNS = ["open_time", "open", "high", "low", "close", "volume", "close_time",
                 "quote_volume", "trades", "taker_base", "taker_quote", "ignore"]


def add_eastern(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    frame[f"{column}_et"] = frame[column].dt.tz_convert(config.EASTERN)
    return frame


def quote(values: pd.Series) -> pd.Series:
    """A bid of 0, an ask at the int64 maximum and a null all mean 'no quote'."""
    number = pd.to_numeric(values, errors="coerce")
    return number.where((number > 0) & (number < NO_ASK))


def candles_frame(rows: list[dict], period: int) -> pd.DataFrame:
    """One row per candle. ``end`` is when it closed, so it is usable from then on."""
    if not rows:
        return pd.DataFrame()
    ends = pd.Series([r["end_period_ts"] for r in rows])
    data = {"end": pd.to_datetime(ends, unit="s", utc=True)}
    data["start"] = data["end"] - pd.Timedelta(minutes=period)
    for side in ("bid", "ask", "price"):
        for field in ("open", "high", "low", "close"):
            data[f"{side}_{field}"] = quote(pd.Series([r[side].get(field) for r in rows]))
    data["volume"] = pd.to_numeric(pd.Series([r["volume"] for r in rows]))
    data["open_interest"] = pd.to_numeric(pd.Series([r["open_interest"] for r in rows]))
    frame = pd.DataFrame(data).drop_duplicates("end", keep="last").sort_values("end")
    return add_eastern(frame, "end").reset_index(drop=True)


def funding_frame(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame({
        "time": pd.to_datetime(pd.Series([r["funding_time"] for r in rows]), utc=True,
                               format="ISO8601"),
        "rate": pd.to_numeric(pd.Series([r["funding_rate"] for r in rows])),
        "mark": pd.to_numeric(pd.Series([r["mark_price"] for r in rows])),
    }).drop_duplicates("time", keep="last").sort_values("time")
    return add_eastern(frame, "time").reset_index(drop=True)


def _zip_csv(body: bytes) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        raw = archive.read(archive.namelist()[0])
    # Older files have no header row.
    header = 0 if raw[:1].isalpha() else None
    return pd.read_csv(io.BytesIO(raw), header=header)


def binance_klines(bodies: list[bytes], minutes: int = 60) -> pd.DataFrame:
    parts = []
    for body in bodies:
        part = _zip_csv(body)
        part.columns = KLINE_COLUMNS
        parts.append(part)
    frame = pd.concat(parts, ignore_index=True)
    opened = frame["open_time"].astype("int64")
    # Binance's spot files count microseconds from 2025 on.
    start = pd.to_datetime(opened.where(opened < 10**14, opened // 1000), unit="ms", utc=True)
    out = frame[["open", "high", "low", "close", "volume", "quote_volume"]].astype(float)
    out.insert(0, "end", start + pd.Timedelta(minutes=minutes))
    return add_eastern(out.drop_duplicates("end").sort_values("end"), "end").reset_index(drop=True)


def binance_funding(bodies: list[bytes]) -> pd.DataFrame:
    frame = pd.concat([_zip_csv(b).set_axis(["time", "hours", "rate"], axis=1) for b in bodies])
    frame["time"] = pd.to_datetime(frame["time"], unit="ms", utc=True).dt.floor("s")
    return add_eastern(frame.drop_duplicates("time").sort_values("time"), "time").reset_index(drop=True)


def binance_files(store: RawStore, folder: str) -> list[bytes]:
    keys = [k for span in ("monthly", "daily") for k in store.keys(f"binance/{span}/{folder}/")]
    return [store.read(k) for k in keys]


def minutes(store: RawStore, out: Path) -> None:
    for symbol in config.MINUTE_SYMBOLS:
        frame = binance_klines(binance_files(store, f"klines/{symbol}/1m"), 1)
        _write(frame, out / "binance" / f"{symbol}_minutes.parquet")


def _write(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)


def yahoo_frame(body: bytes) -> pd.DataFrame:
    """Daily bars with every price adjusted for splits and payouts."""
    result = json.loads(body)["chart"]["result"][0]
    frame = pd.DataFrame(result["indicators"]["quote"][0])[["open", "high", "low", "close"]]
    stamps = pd.to_datetime(pd.Series(result["timestamp"]), unit="s", utc=True)
    frame.insert(0, "date", stamps.dt.tz_convert(config.EASTERN).dt.tz_localize(None).dt.normalize())
    factor = pd.Series(result["indicators"]["adjclose"][0]["adjclose"], dtype=float) / frame["close"]
    for column in ("open", "high", "low", "close"):
        frame[column] = frame[column] * factor
    return frame.dropna().drop_duplicates("date", keep="last").reset_index(drop=True)


def funds(store: RawStore, out: Path, symbols=None) -> None:
    for symbol in symbols or [*config.FUNDS.values(), config.BILL, config.OVX]:
        name = symbol.strip("^")
        _write(yahoo_frame(store.read(store.keys(f"yahoo/{name}/")[-1])), out / "funds" / f"{name}.parquet")


def yahoo_hourly_frame(body: bytes) -> pd.DataFrame:
    """Hourly candles in US hours. The last one, 15:30, covers only half an hour."""
    result = json.loads(body)["chart"]["result"][0]
    if result.get("events"):
        raise ValueError(f"{result['meta']['symbol']}: a split or payout needs adjusting for")
    frame = pd.DataFrame(result["indicators"]["quote"][0])[["open", "high", "low", "close"]]
    frame.insert(0, "start", pd.to_datetime(pd.Series(result["timestamp"]), unit="s", utc=True))
    frame.insert(1, "end", frame["start"] + pd.Timedelta(hours=1))
    # A quote stamped off the half hour is the live price, not a candle.
    frame = frame[frame["start"].dt.minute.eq(30) & frame["start"].dt.second.eq(0)]
    return frame.dropna().drop_duplicates("start", keep="last").reset_index(drop=True)


def hedges(store: RawStore, out: Path) -> None:
    for symbol in config.HEDGES.values():
        found = store.keys(f"yahoo_hourly/{symbol}/")
        if not found:  # older backups have no silver fund
            print(f"{symbol}: no hourly candles downloaded, skipped")
            continue
        _write(yahoo_hourly_frame(store.read(found[-1])), out / "hedges" / f"{symbol}.parquet")


def instruments(store: RawStore, first_days: dict[str, str]) -> pd.DataFrame:
    """Latest instrument list, with the first day each studied market had a candle."""
    key = store.keys("kalshi/markets/")[-1]
    rows = json.loads(store.read(key))["markets"]
    keep = ["ticker", "asset_class", "underlying_ticker", "contract_size",
            "underlying_multiplier", "funding_cap", "funding_deadband",
            "funding_invalid_premium_handling", "leverage_estimate", "status"]
    frame = pd.DataFrame([{k: r.get(k) for k in keep} for r in rows])
    frame["listed_as_of"] = store.index[key]["fetched_at"]
    frame["first_day"] = frame["ticker"].map(first_days)
    return frame


def run() -> None:
    store, out = RawStore(config.DATA_DIR / "raw"), config.DATA_DIR / "clean"
    first_days: dict[str, str] = {}
    for market in config.MARKETS:
        t = market.ticker
        trading = pd.DatetimeIndex([])
        for period in (1, 60, 1440):  # minutes first: they define the sessions
            rows = [c for k in store.keys(f"kalshi/candles/{t}/{period}/")
                    for c in json.loads(store.read(k))["candlesticks"]]
            frame = candles_frame(rows, period)
            if period == 1:
                trading = session_minutes(frame["start"])
            # Usable if the market was really trading in the candle's last minute.
            frame["in_session"] = (frame["end"] - pd.Timedelta(minutes=1)).isin(trading)
            _write(frame, out / "candles" / f"{t}_{period}.parquet")
            if period == 1:
                first_days[t] = str(frame["end_et"].iloc[0].date())
        rows = [f for k in store.keys(f"kalshi/funding/{t}/")
                for f in json.loads(store.read(k))["funding_rates"]]
        _write(funding_frame(rows), out / "funding" / f"{t}.parquet")
        if market.binance:
            s = market.binance
            _write(binance_klines(binance_files(store, f"klines/{s}/1h")), out / "binance" / f"{s}_klines.parquet")
            _write(binance_funding(binance_files(store, f"fundingRate/{s}")),
                   out / "binance" / f"{s}_fundingRate.parquet")
        print(f"{t}: clean")
    for name in config.SPOT_SERIES:
        spot = pd.read_csv(io.BytesIO(store.read(store.keys(f"spot/{name}/")[-1])))
        spot.columns = ["date", "price"]
        spot["date"] = pd.to_datetime(spot["date"])
        _write(spot, out / "spot" / f"{name}.parquet")
    minutes(store, out)
    funds(store, out)
    hedges(store, out)
    _write(instruments(store, first_days), out / "instruments.parquet")
