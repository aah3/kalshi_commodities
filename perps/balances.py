"""Supply and demand forecasts exactly as first published, one file per monthly report.

python -m perps.balances steo     download EIA's Short-Term Energy Outlook files, Oct 2007 on; free
python -m perps.balances wasde    USDA crop report files 2021 on; put the two older zips there by hand, USDA refuses scripts
python -m perps.balances clean    the forecasts used by the supply gap factor, one parquet for each source

An EIA row is (report month, series, month described, value). A USDA row is (report month, series,
season, item, value). Nothing here is ever revised: a later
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

CROP_RAW = config.DATA_DIR / "raw" / "wasde"
CROP_CLEAN = config.DATA_DIR / "clean" / "wasde.parquet"
CROP_URL = "https://www.usda.gov/sites/default/files/documents/oce-wasde-report-data-{}.csv"
OILSEEDS = "U.S. Soybeans and Products Supply and Use (Domestic Measure)"
CLASSES = "U.S. Wheat by Class: Supply and Use"
# (report table, commodity as printed): series
BALANCES = {
    ("U.S. Feed Grain and Corn Supply and Use", "Corn"): "corn_us",
    ("World Corn Supply and Use", "Corn"): "corn_world",
    (CLASSES, "Soft Red Winter"): "srw_us", (CLASSES, "Wheat, Soft Red Winter"): "srw_us",
    (CLASSES, "Hard Red Winter"): "hrw_us", (CLASSES, "Wheat, Hard Red Winter"): "hrw_us",
    ("World Wheat Supply and Use", "Wheat"): "wheat_world",
    (OILSEEDS, "Oilseed, Soybean"): "soybeans_us", ("World Soybean Supply and Use", "Oilseed, Soybean"): "soybeans_world",
    (OILSEEDS, "Meal, Soybean"): "meal_us", ("World Soybean Meal Supply and Use", "Soybean Meal"): "meal_world",
    (OILSEEDS, "Oil, Soybean"): "soyoil_us", ("World Soybean Oil Supply and Use", "Soybean Oil"): "soyoil_world",
}
ITEMS = {"ending stocks": "stocks", "ending stocks, total": "stocks", "beginning stocks": "opening", "production": "output",
         "imports": "imports", "use, total": "use", "domestic total": "home", "exports": "exports"}
MEAT, QUARTERS = "U.S. Quarterly Animal Product Production", {"I": "Q1", "II": "Q2", "III": "Q3", "IV": "Q4"}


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


def crops(rows: pd.DataFrame) -> pd.DataFrame:
    """Balances by season, and beef and pork output by quarter, from USDA's own files."""
    report = pd.PeriodIndex(rows["ForecastYear"] + "-" + rows["ForecastMonth"].str.zfill(2), freq="M").astype(str)
    rows = rows.assign(report=report, title=rows["ReportTitle"].str.strip(), value=pd.to_numeric(rows["Value"], errors="coerce"))
    balance = rows.assign(series=[BALANCES.get(k) for k in zip(rows["title"], rows["Commodity"])],
                          item=rows["Attribute"].str.strip().str.lower().map(ITEMS), season=rows["MarketYear"].str.strip().str[:4])
    balance = balance[balance["series"].notna() & balance["item"].notna() & balance["Region"].str.strip().isin(["United States", "World"])]
    meat = rows[(rows["title"] == MEAT) & rows["Commodity"].str.lower().isin(["beef", "pork"]) & rows["AnnualQuarterFlag"].isin(list(QUARTERS))]
    meat = meat.assign(series=meat["Commodity"].str.lower(), item="output",
                       season=meat["MarketYear"].str.strip() + meat["AnnualQuarterFlag"].map(QUARTERS))
    columns = ["report", "series", "season", "item"]
    return pd.concat([balance, meat])[[*columns, "value"]].dropna().drop_duplicates(columns, keep="last").sort_values(columns)


def fetch_crops() -> int:
    CROP_RAW.mkdir(parents=True, exist_ok=True)
    for month in pd.period_range("2021-01", "2026-12", freq="M"):
        target = CROP_RAW / f"{month}.csv"
        if target.exists() or str(month) == "2025-10":  # no report that month
            continue
        for name in (f"{month}", f"{month}-V2"):
            response = requests.get(CROP_URL.format(name), timeout=120)
            if response.status_code != 404:
                break
        response.raise_for_status()
        target.write_bytes(response.content)
    return len(list(CROP_RAW.glob("*.csv")))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["steo", "wasde", "clean"])
    step = parser.parse_args().step
    if step == "steo":
        RAW.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(6) as pool:
            print(len(list(pool.map(fetch, pd.period_range(FIRST, "2026-12", freq="M")))), "reports")
        return
    if step == "wasde":
        print(fetch_crops(), "monthly files")
        return
    files = [*CROP_RAW.glob("*.zip"), *CROP_RAW.glob("*.csv")]
    farm = crops(pd.concat([pd.read_csv(f, dtype=str) for f in files], ignore_index=True))
    farm.to_parquet(CROP_CLEAN, index=False)
    print(len(farm), "crop rows,", farm["report"].nunique(), "reports")
    with ProcessPoolExecutor(4) as pool:
        out = pd.concat(pool.map(read, sorted(RAW.glob("*.xls*"))), ignore_index=True)
    out["report"], out["month"] = out["report"].astype(str), out["month"].astype(str)
    out.sort_values(["report", "series", "month"]).to_parquet(CLEAN, index=False)
    print(len(out), "rows,", out["report"].nunique(), "reports")


if __name__ == "__main__":
    main()
