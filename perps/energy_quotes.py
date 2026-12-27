"""Futures quotes at 14:30 ET for hedged funding on energy, from the bought minute files.

python -m perps.energy_quotes FOLDER    raw bbo-1m files to one parquet per contract size
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa

from perps import config, energy_hedge, load

STALE = pd.Timedelta(minutes=5)  # a quote stands until replaced, but not for longer than this
MONTHS = "FGHJKMNQUVXZ"
JANUARY_2027 = {"CL": 198, "BZ": 198, "NG": 198}  # its number in perps.carry
ROOT = {"CL": "CL", "MCL": "CL", "BZ": "BZ", "NG": "NG", "MNG": "NG"}
TICKER = {"CL": "KXWTIFUTURE", "BZ": "KXBRENTFUTURE", "NG": "KXHHGASFUTURE"}
SIZES = {"small": ("MCL", "BZ", "MNG"), "full": ("CL", "BZ", "NG")}


def number(symbol: str, product: str) -> int:
    """Contract number of a symbol such as MCLF7 or NGF27."""
    code = symbol.removeprefix(product)
    return JANUARY_2027[ROOT[product]] + MONTHS.index(code[0]) + 12 * (int(code[-1]) - 7)


def at_half_past(rows: pd.DataFrame) -> pd.DataFrame:
    """Last quote of each contract at or before 14:30 ET on each day."""
    rows = rows.dropna(subset=["bid", "ask"])
    rows = rows[rows["ask"] > rows["bid"]].sort_values("time")
    days = pd.DatetimeIndex(rows["time"].dt.tz_convert(config.EASTERN).dt.tz_localize(None).dt.normalize().unique())
    asked = pd.DataFrame({"at": energy_hedge.at_half_past(days.sort_values())}).astype(rows["time"].dtype)
    out = [pd.merge_asof(asked, r, left_on="at", right_on="time", tolerance=STALE).assign(contract=c)
           for c, r in rows.groupby("contract")]
    return pd.concat(out).dropna(subset=["bid"]).drop(columns="time").rename(columns={"at": "time"})


def product_quotes(folder: Path, product: str) -> pd.DataFrame:
    raw = json.loads((folder / "symbology.json").read_text())[product]["raw"]
    names = {int(i): number(spans[0]["s"], product) for i, spans in raw.items()}
    source = pa.CompressedInputStream(pa.OSFile(str(folder / f"{product}_bbo-1m.csv.zst")), "zstd")
    rows = pd.read_csv(source, usecols=["ts_recv", "instrument_id", "bid_px_00", "ask_px_00"])
    rows = rows.rename(columns={"bid_px_00": "bid", "ask_px_00": "ask"})
    rows["time"] = pd.to_datetime(rows.pop("ts_recv"), utc=True, format="ISO8601")
    rows["contract"] = rows.pop("instrument_id").map(names)
    return at_half_past(rows).assign(ticker=TICKER[ROOT[product]], product=product)


def main() -> None:
    folder = Path(sys.argv[1])
    quotes = {p: product_quotes(folder, p) for p in ROOT}
    for size, products in SIZES.items():
        path = load.CLEAN / "databento" / f"energy_hedge_{size}.parquet"
        pd.concat([quotes[p] for p in products], ignore_index=True).to_parquet(path, index=False)
    print(pd.concat(quotes).assign(gap=lambda q: q["ask"] - q["bid"]).groupby(["product", "contract"])["gap"]
          .describe()[["count", "50%", "max"]].to_string())


if __name__ == "__main__":
    main()
