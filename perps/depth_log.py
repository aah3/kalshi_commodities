"""Log how much could be traded now: python -m perps.depth_log FOLDER

Kalshi keeps price history but not past order books, so sizes are lost unless sampled.
Reads public market lists and books only. It never looks at funding or at any strategy.
Adds one row a market to FOLDER/depth.csv and keeps the raw books beside it.
"""

from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

import pandas as pd

from perps import config
from perps.http import Client
from perps.report import book_stats

TICKERS = ("KXWTIFUTURE", "KXBRENTFUTURE", "KXGOLDPERP", "KXSILVERPERP")


def take(client: Client, tickers=TICKERS) -> list[dict]:
    """One look at every book, with whether the market was open."""
    markets = json.loads(client.get(f"{config.KALSHI}/markets").content)["markets"]
    is_open = {m["ticker"]: (m.get("schedule") or {}).get("is_open", True) for m in markets}
    return [{"time": pd.Timestamp.now(tz="UTC").isoformat(), "ticker": t, "open": is_open[t],
             "orderbook": json.loads(client.get(f"{config.KALSHI}/markets/{t}/orderbook").content)["orderbook"]}
            for t in tickers]


def summarize(books: list[dict]) -> pd.DataFrame:
    """Median over the looks, a row a market. Books of a closed market are left blank."""
    rows = []
    for ticker in dict.fromkeys(b["ticker"] for b in books):
        mine = [b for b in books if b["ticker"] == ticker]
        stats = pd.DataFrame([book_stats(b["orderbook"]) for b in mine if b["open"]])
        first = pd.Timestamp(mine[0]["time"]).tz_convert(config.EASTERN)
        rows.append({"time_et": first.strftime("%Y-%m-%d %H:%M"), "ticker": ticker,
                     "open_looks": len(stats), **stats.median().round(2).to_dict()})
    return pd.DataFrame(rows)


def save(books: list[dict], folder: Path) -> pd.DataFrame:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = pd.Timestamp(books[0]["time"]).strftime("%Y%m%dT%H%M%S")
    (folder / f"books-{stamp}.json.gz").write_bytes(gzip.compress(json.dumps(books).encode()))
    new, log = summarize(books), folder / "depth.csv"
    everything = pd.concat([pd.read_csv(log), new]) if log.exists() else new
    everything.to_csv(log, index=False)
    return new


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--looks", type=int, default=5)
    parser.add_argument("--wait", type=float, default=60, help="seconds between looks")
    args = parser.parse_args()
    client, books = Client(), []
    for look in range(args.looks):
        if look:
            time.sleep(args.wait)
        books += take(client)
    print(save(books, args.folder).to_string(index=False))


if __name__ == "__main__":
    main()
