"""Supply and demand forecasts exactly as first published, one file per monthly report.

python -m perps.balances steo     download EIA's Short-Term Energy Outlook files, Oct 2007 on; free
python -m perps.balances clean    the stock forecasts used by the supply gap factor, one parquet

A row is (report month, series, month described, value). Nothing here is ever revised: a later
report adds rows and never changes earlier ones.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

from perps import config

RAW = config.DATA_DIR / "raw" / "steo"
CLEAN = config.DATA_DIR / "clean" / "steo.parquet"
URL = "https://www.eia.gov/outlooks/steo/archives/{}_base.{}"
FIRST = "2007-10"  # earlier files use other tables
# End-of-month commercial stocks, by the market they describe.
SERIES = {"COSXPUS": "CL", "PASC_OECD_T3": "BZ", "MGTSPUS": "RB", "DFPSPUS": "HO", "NGWGPUS": "NG"}
TABLES = ("3atab", "4atab", "5atab")


def fetch(report: pd.Period) -> Path:
    name = report.strftime("%b%y").lower()
    for suffix in ("xlsx", "xls"):
        target = RAW / f"{name}.{suffix}"
        if target.exists():
            return target
    for suffix in ("xlsx", "xls"):
        response = requests.get(URL.format(name, suffix), timeout=120)
        if response.status_code == 404:
            continue
        response.raise_for_status()
        target = RAW / f"{name}.{suffix}"
        target.write_bytes(response.content)
        return target
    raise FileNotFoundError(f"no outlook for {report}")


def table(sheet: pd.DataFrame) -> pd.DataFrame:
    """Rows of the wanted series: series, month, value. Years sit above January, months below them."""
    head = next(i for i in range(8) if str(sheet.iat[i + 1, 2]).strip() == "Jan")
    years = pd.to_numeric(sheet.iloc[head, 2:], errors="coerce").ffill().astype(int)
    months = [pd.Period(f"{m} {y}", "M") for y, m in zip(years, sheet.iloc[head + 1, 2:])]
    codes = sheet[0].astype(str).str.strip().str.upper()
    rows = [pd.DataFrame({"series": code, "month": months, "value": pd.to_numeric(sheet.iloc[i, 2:], errors="coerce").values})
            for i, code in codes.items() if code in SERIES]
    return pd.concat(rows) if rows else pd.DataFrame(columns=["series", "month", "value"])


def read(path: Path) -> pd.DataFrame:
    book = pd.ExcelFile(path)
    rows = pd.concat([table(book.parse(s, header=None)) for s in TABLES]).drop_duplicates(["series", "month"])
    rows.insert(0, "report", pd.Period(pd.to_datetime(path.stem, format="%b%y"), "M"))
    return rows.dropna()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["steo", "clean"])
    if parser.parse_args().step == "steo":
        RAW.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(6) as pool:
            print(len(list(pool.map(fetch, pd.period_range(FIRST, "2026-12", freq="M")))), "reports")
        return
    with ProcessPoolExecutor(4) as pool:
        out = pd.concat(pool.map(read, sorted(RAW.glob("*.xls*"))), ignore_index=True)
    out["report"], out["month"] = out["report"].astype(str), out["month"].astype(str)
    out.sort_values(["report", "series", "month"]).to_parquet(CLEAN, index=False)
    print(len(out), "rows,", out["report"].nunique(), "reports")


if __name__ == "__main__":
    main()
