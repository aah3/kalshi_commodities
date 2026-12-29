"""Dated energy futures from Databento. Buying costs money, so it is a separate step.

python -m perps.databento quote          what the request would cost; free
python -m perps.databento buy --max 3    submit it, if it costs at most this many dollars
python -m perps.databento fetch JOB JOB  download finished jobs, free for 30 days
python -m perps.databento clean          raw files to parquet
python -m perps.databento curves         settlements of 13 energy and farm markets by delivery month

The key is never read here: the environment adds it to requests on the way out.
Elsewhere, put it in ~/.netrc as the login for hist.databento.com with no password.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from urllib.parse import urlsplit

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import requests

from perps import carry, config, supply_gap

HOST = "https://hist.databento.com"
RAW = config.DATA_DIR / "raw" / "databento"
CLEAN = config.DATA_DIR / "clean" / "databento"
SCHEMAS = ("ohlcv-1d", "statistics")
QUERY = {
    "dataset": "GLBX.MDP3", "stype_in": "continuous", "start": "2010-06-06", "end": "2026-12-25",
    "symbols": ",".join(f"{root}.c.{n}" for root in carry.ROOTS.values() for n in range(carry.RANKS)),
}


def call(method: str, path: str, **kwargs) -> requests.Response:
    response = requests.request(method, f"{HOST}/v0/{path}", timeout=300, **kwargs)
    response.raise_for_status()
    return response


def quote() -> float:
    costs = {s: float(call("GET", "metadata.get_cost", params={**QUERY, "schema": s}).text) for s in SCHEMAS}
    print("  ".join(f"{s} ${c:.2f}" for s, c in costs.items()))
    return sum(costs.values())


def buy(limit: float) -> None:
    cost = quote()
    if cost > limit:
        raise SystemExit(f"${cost:.2f} is over the limit of ${limit:.2f}; nothing bought")
    for schema in SCHEMAS:
        job = call("POST", "batch.submit_job", data={
            **QUERY, "schema": schema, "stype_out": "instrument_id", "encoding": "csv", "compression": "zstd",
            "pretty_px": "true", "pretty_ts": "true", "split_duration": "none"}).json()
        print(schema, job["id"])


def fetch(job: str) -> None:
    """Every data file of a job, checked against Databento's own checksum."""
    RAW.mkdir(parents=True, exist_ok=True)
    for item in call("GET", "batch.list_files", params={"job_id": job}).json():
        name = item["filename"]
        if not name.endswith((".csv.zst", ".symbology.json")):
            continue
        target = RAW / ("symbology.json" if name.endswith(".json") else name)
        body = call("GET", urlsplit(item["urls"]["https"]).path.removeprefix("/v0/")).content
        if hashlib.sha256(body).hexdigest() != item["hash"].removeprefix("sha256:"):
            raise ValueError(f"checksum mismatch for {name}")
        target.write_bytes(body)
        print(target.name, len(body))


def _rows(schema: str, columns: list[str], keep=lambda batch: batch, path=None) -> pd.DataFrame:
    path = path or next(RAW.glob(f"*.{schema}.csv.zst"))
    source = pa.CompressedInputStream(pa.OSFile(str(path)), "zstd")
    text = {c: pa.string() for c in columns if c.startswith("ts_")}
    reader = pacsv.open_csv(source, convert_options=pacsv.ConvertOptions(include_columns=columns, column_types=text))
    return pa.Table.from_batches([keep(b) for b in reader]).to_pandas()


def clean() -> None:
    CLEAN.mkdir(parents=True, exist_ok=True)
    (CLEAN / "symbology.json").write_bytes((RAW / "symbology.json").read_bytes())
    settle = _rows("statistics", ["ts_recv", "ts_ref", "instrument_id", "price", "stat_type", "stat_flags"],
                   lambda b: b.filter(pc.equal(b["stat_type"], carry.SETTLEMENT)))
    carry.settlements(settle).to_parquet(CLEAN / "settlements.parquet", index=False)
    daily = _rows("ohlcv-1d", ["ts_event", "instrument_id", "open", "high", "low", "close", "volume"])
    daily.insert(0, "day", pd.to_datetime(daily.pop("ts_event"), utc=True).dt.tz_localize(None).dt.normalize())
    daily.rename(columns={"instrument_id": "id"}).to_parquet(CLEAN / "daily.parquet", index=False)


def curves() -> None:
    """One table for the supply gap test, from three purchases: energy near, farm, and contracts a year out.

    curves/*.statistics.csv.zst are the last two; curves/names.json says which contract each id was and
    which was first in line, from Databento's free symbology.
    """
    folder = RAW / "curves"
    names = json.loads((folder / "names.json").read_text())
    columns = ["ts_recv", "ts_ref", "instrument_id", "price", "stat_type", "stat_flags"]
    rows = [carry.settlements(_rows("statistics", columns, lambda b: b.filter(pc.equal(b["stat_type"], carry.SETTLEMENT)), path))
            for path in sorted(folder.glob("*.statistics.csv.zst"))]
    rows = pd.concat([pd.read_parquet(CLEAN / "settlements.parquet"), *rows]).drop_duplicates(["day", "id"], keep="last")
    spans = pd.DataFrame(names["names"], columns=["id", "symbol", "from", "until"])
    spans[["from", "until"]] = spans[["from", "until"]].apply(pd.to_datetime)
    rows = rows.merge(spans, on="id")
    rows = rows[(rows["day"] >= rows["from"]) & (rows["day"] < rows["until"])]
    found = [supply_gap.delivery(s, d) for s, d in zip(rows["symbol"], rows["day"])]
    rows["market"], rows["contract"] = [m for m, _ in found], [c for _, c in found]
    # A contract's last day is the day before the next one becomes first in line.
    last = {}
    for market in rows["market"].unique():
        for span in names["ranks"][f"{market}.c.0"]:
            start, until = pd.Timestamp(span["d0"]), pd.Timestamp(span["d1"])
            symbol = spans[(spans["id"] == int(span["s"])) & (spans["from"] < until) & (spans["until"] > start)]["symbol"]
            if len(symbol) and until < pd.Timestamp(names["end"]):
                last[supply_gap.delivery(symbol.iloc[-1], start)] = until - pd.Timedelta(days=1)
    for market, contract in sorted(set(zip(rows["market"], rows["contract"]))):
        if (market, contract) not in last:  # not expired yet: the same month in an earlier year, moved on
            back = next((n for n in range(1, 4) if (market, contract - 12 * n) in last), None)
            if back:
                last[market, contract] = last[market, contract - 12 * back] + pd.DateOffset(years=back)
    rows = rows[(rows["price"] > 0) | (rows["market"] == "CL")]  # four empty settlements; crude did go below zero in April 2020
    rows["last_day"] = pd.Series([last.get(k) for k in zip(rows["market"], rows["contract"])], index=rows.index)
    rows = rows.dropna(subset=["last_day"]).drop_duplicates(["market", "contract", "day"], keep="last")
    rows["contract"] = rows["contract"].astype(str)
    rows[["market", "contract", "day", "price", "last_day"]].to_parquet(CLEAN / "farm_energy_settlements.parquet", index=False)
    print(rows.groupby("market").agg(contracts=("contract", "nunique"), first=("day", "min"), last=("day", "max"), rows=("day", "size")))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["quote", "buy", "fetch", "clean", "curves"])
    parser.add_argument("jobs", nargs="*")
    parser.add_argument("--max", type=float, default=0.0, help="most dollars to spend")
    args = parser.parse_args()
    if args.step == "quote":
        print(f"total ${quote():.2f}")
    elif args.step == "buy":
        buy(args.max)
    elif args.step == "fetch":
        for job in args.jobs:
            fetch(job)
    elif args.step == "curves":
        curves()
    else:
        clean()


if __name__ == "__main__":
    main()
