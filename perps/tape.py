"""Every trade on a Kalshi perp, from the public tape, and Binance's one-minute history.

Trades are stored as one parquet file a UTC day in data/perps/tape/. A finished day is
never fetched twice. ``taker`` is 1 when the buyer crossed the spread, -1 when the seller did.
"""

from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from perps import config
from perps.clean import binance_klines
from perps.download import list_s3
from perps.http import Client
from perps.rawstore import RawStore

TAPE = config.DATA_DIR / "tape"
KLINES = "binance_minute/"  # apart from the hourly files, which clean.py finds by prefix
PAGE = 1000
WORKERS = 4


def frame(rows: list[dict]) -> pd.DataFrame:
    """Trades oldest first. Off-book ones cannot fill a resting order, so they are dropped."""
    out = pd.DataFrame({
        "id": [r["trade_id"] for r in rows],
        "time": pd.to_datetime(pd.Series([r["created_time"] for r in rows], dtype=str), utc=True, format="ISO8601"),
        "price": pd.to_numeric(pd.Series([r["price"] for r in rows], dtype=str)),
        "count": pd.to_numeric(pd.Series([r["count"] for r in rows], dtype=str)),
        "taker": [{"bid": 1, "ask": -1}[r["taker_side"]] for r in rows],
        "off_book": [r["is_block_trade"] or r["is_auction_trade"] for r in rows],
    })
    out = out[~out["off_book"].astype(bool)].drop_duplicates("id").drop(columns=["off_book", "id"])
    return out.iloc[::-1].sort_values("time", kind="stable").reset_index(drop=True)


def fetch_day(ticker: str, day: pd.Timestamp) -> Path:
    path = TAPE / ticker / f"{day:%Y-%m-%d}.parquet"
    if path.exists():
        return path
    client, rows, cursor = Client(), [], None
    first = int(day.timestamp())
    while True:
        params = {"ticker": ticker, "limit": PAGE, "min_ts": first, "max_ts": first + 86400}
        body = client.get(f"{config.KALSHI}/trades", params | ({"cursor": cursor} if cursor else {})).json()
        rows += body["trades"]
        cursor = body.get("cursor")
        if not cursor or not body["trades"]:
            break
    out = frame(rows)
    out = out[(out["time"] >= day) & (out["time"] < day + pd.Timedelta(days=1))]
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    out.to_parquet(part, index=False)
    part.replace(path)
    return path


def download(ticker: str, first: str, last: str) -> None:
    """Whole UTC days from first to last, both included. The last must be over."""
    days = list(pd.date_range(first, last, tz="UTC"))
    if days[-1] + pd.Timedelta(days=1, hours=1) > pd.Timestamp.now(tz="UTC"):
        raise ValueError("the last day is not over yet")
    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(lambda d: fetch_day(ticker, d), days))


def trades(ticker: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    days = pd.date_range(start.normalize(), end, tz="UTC", inclusive="left")
    out = pd.concat([pd.read_parquet(TAPE / ticker / f"{d:%Y-%m-%d}.parquet") for d in days], ignore_index=True)
    return out[(out["time"] >= start) & (out["time"] < end)].reset_index(drop=True)


def binance_download(symbol: str) -> None:
    client, store, base = Client(), RawStore(config.DATA_DIR / "raw"), "data/futures/um"
    months = list_s3(client, f"{base}/monthly/klines/{symbol}/1m/")
    newest = max(k[-11:-4] for k in months)
    days = {k: v for k, v in list_s3(client, f"{base}/daily/klines/{symbol}/1m/").items() if k[-14:-7] > newest}
    for key, etag in {**months, **days}.items():
        name = KLINES + key.removeprefix(base + "/")
        if store.has_final(name):
            continue
        body = client.get(f"{config.BINANCE}/{key}").content
        if "-" not in etag and hashlib.md5(body).hexdigest() != etag:
            raise ValueError(f"checksum mismatch for {key}")
        store.save(name, body, f"{config.BINANCE}/{key}", True)


def binance_minutes(symbol: str) -> pd.Series:
    """Last price at the close of each minute."""
    store = RawStore(config.DATA_DIR / "raw")
    keys = [k for k in store.keys(KLINES) if f"/{symbol}/1m/" in k]
    return binance_klines([store.read(k) for k in keys], minutes=1).set_index("end")["close"]
