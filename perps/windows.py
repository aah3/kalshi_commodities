"""Minute quotes for a few windows of the day, from Databento. Buying is a separate step.

python -m perps.windows buy --max 2 gas oil   # stops before the total passes the limit
python -m perps.windows clean gas oil         # raw files to one parquet each

Each window's exact cost is asked for first (free) and written down before it is
bought. A window already on disk is never bought twice.
"""

from __future__ import annotations

import argparse
import csv
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import pandas as pd
import requests

from perps import config, databento
from perps.reopen import eastern

RAW = databento.RAW / "windows"
LEDGER = RAW / "ledger.csv"
SCHEMA = "bbo-1m"
FIRST, LAST = "2010-06-07", "2026-12-24"
WORKERS = 80  # Databento allows 100 connections and 20 cost questions a second


@dataclass(frozen=True)
class Plan:
    root: str
    days: str  # pandas frequency
    clock: tuple  # (from, until) in eastern time, until not included


PLANS = {
    "gas": Plan("NG", "W-THU", (((9, 0), (11, 6)),)),
    "oil": Plan("CL", "B", (((9, 55), (11, 6)), ((15, 25), (16, 6)))),
    "oilnews": Plan("CL", "B", (((8, 24), (9, 2)), ((13, 54), (14, 32)))),
}


def requests_for(name: str) -> list[tuple[str, dict]]:
    """File name and query of every window, oldest first."""
    plan, out = PLANS[name], []
    for day in pd.date_range(FIRST, LAST, freq=plan.days):
        for start, until in plan.clock:
            a, b = (eastern(day, *t).strftime("%Y-%m-%dT%H:%M:%S") for t in (start, until))
            out.append((f"{name}/{day:%Y-%m-%d}-{start[0]:02d}{start[1]:02d}.csv", {
                "dataset": databento.QUERY["dataset"], "schema": SCHEMA, "stype_in": "continuous",
                "symbols": f"{plan.root}.c.0,{plan.root}.c.1", "start": a, "end": b}))
    return out


def patient(method: str, path: str, **kwargs) -> requests.Response:
    """Ask again when Databento's servers fail, waiting longer each time."""
    for wait in (2, 8, 20):
        try:
            return databento.call(method, path, **kwargs)
        except (requests.ConnectionError, requests.Timeout):
            pass
        except requests.HTTPError as error:
            if error.response.status_code < 500 and error.response.status_code != 429:
                raise
        time.sleep(wait)
    return databento.call(method, path, **kwargs)


def spent() -> float:
    return pd.read_csv(LEDGER, names=["file", "dollars"])["dollars"].sum() if LEDGER.exists() else 0.0


def buy(names: list[str], limit: float, until: str = LAST, since: str = FIRST) -> None:
    lock, total = threading.Lock(), spent()
    todo = [(f, q) for n in names for f, q in requests_for(n)
            if not (RAW / f).exists() and since <= q["start"][:10] <= until]
    for n in names:
        (RAW / n).mkdir(parents=True, exist_ok=True)

    def one(item):
        nonlocal total
        name, query = item
        cost = float(patient("GET", "metadata.get_cost", params=query).text)
        with lock:
            if total + cost > limit:
                return False
            total += cost  # counted before the download, so a failed one can only make the total too high
            with LEDGER.open("a", newline="") as f:
                csv.writer(f).writerow([name, cost])
        # Not retried here: a failed download may have been charged. Run buy again and it is counted again.
        try:
            body = databento.call("POST", "timeseries.get_range", data={
                **query, "stype_out": "instrument_id", "encoding": "csv", "pretty_px": "true", "pretty_ts": "true"}).content
        except requests.RequestException as error:
            print(name, error)
            return False
        target = RAW / name
        partial = target.with_suffix(".partial")
        partial.write_bytes(body)
        partial.rename(target)
        return True

    with ThreadPoolExecutor(WORKERS) as pool:
        done = sum(pool.map(one, todo))
    print(f"{done} of {len(todo)} windows bought, ${total:.4f} spent in all, limit ${limit:.2f}")


def clean(name: str) -> pd.DataFrame:
    """Every quote: when it stood, contract id, best bid and offer."""
    frames = []
    for path in sorted((RAW / name).glob("*.csv")):
        if path.stat().st_size:
            frames.append(pd.read_csv(path, usecols=["ts_recv", "instrument_id", "bid_px_00", "ask_px_00"]))
    rows = pd.concat([f for f in frames if len(f)], ignore_index=True)
    rows = rows.rename(columns={"instrument_id": "id", "bid_px_00": "bid", "ask_px_00": "ask"})
    rows.insert(0, "time", pd.to_datetime(rows.pop("ts_recv"), utc=True, format="ISO8601"))
    path = databento.CLEAN / f"{name}_minutes.parquet"
    if path.exists():  # raw files of earlier purchases may only be kept as this parquet
        rows = pd.concat([pd.read_parquet(path), rows], ignore_index=True)
    rows = rows.drop_duplicates(["id", "time"], keep="last").sort_values(["id", "time"], ignore_index=True)
    databento.CLEAN.mkdir(parents=True, exist_ok=True)
    rows.to_parquet(path, index=False)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["buy", "clean"])
    parser.add_argument("names", nargs="+", choices=list(PLANS))
    parser.add_argument("--max", type=float, default=0.0, help="most dollars to spend in all, past windows included")
    parser.add_argument("--until", default=LAST, help="last day to buy, so later years can wait for the cost check")
    parser.add_argument("--since", default=FIRST, help="first day to buy; earlier ones may already be saved as parquet")
    args = parser.parse_args()
    if args.step == "buy":
        buy(args.names, args.max, args.until, args.since)
    else:
        for name in args.names:
            print(name, len(clean(name)), "quotes")


if __name__ == "__main__":
    main()
