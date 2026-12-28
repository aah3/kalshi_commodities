"""Dated oil news and weekly trader positions, for the news sentiment study.

python -m perps.oil_news news        # articles on nasdaq.com, 2009 to 2023, about 3 minutes
python -m perps.oil_news positions   # CFTC positions in WTI, a few seconds
python -m perps.oil_news markets     # Yahoo prices used as controls, a few seconds

All free, no key. The articles come from FNSPID (CC BY-NC 4.0: research use only). They carry a date but no
time of day. They belong to their publishers, so they stay in the git-ignored data folder and are never committed.
"""

from __future__ import annotations

import argparse
import csv
import re
import time
from concurrent.futures import ProcessPoolExecutor

import pandas as pd
import requests

from perps import config
from perps.clean import yahoo_frame

OUT = config.DATA_DIR / "clean" / "oil_news"
ARCHIVE = "https://huggingface.co/datasets/Zihan1004/FNSPID/resolve/main/Stock_news/nasdaq_exteral_data.csv"
CHUNK, OVERLAP = 64 * 2**20, 2**20
FIELD = rb'"(?:[^"]|"")*"|[^,\n]*'
# A row: its number, date, headline, stock, address, publisher, author, article, then four summaries.
ROW = re.compile(rb"\n\d+\.0,(\d{4}-\d\d-\d\d) \d\d:\d\d:\d\d UTC,(" + FIELD + rb"),[^,\n]*,(https?://[^,\n]*),(?:"
                 + FIELD + rb"),(?:" + FIELD + rb"),(" + FIELD + rb"),")
ABOUT_OIL = re.compile(r"\b(crude|oil|wti|brent|opec)\b", re.IGNORECASE)
FOOD_OIL = re.compile(r"\b(olive|palm|fish|coconut|vegetable|soybean|essential|cooking|hemp|cbd|krill) oil\b", re.IGNORECASE)

POSITIONS = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"  # futures only, commercial and non-commercial
WTI = "067651"
CONTROLS = {"US10": "^TNX", "US30": "^TYX", "VIX": "^VIX", "Gold": "GC=F", "SP500": "^GSPC", "NASDAQ": "^IXIC",
            "Dollar": "DX-Y.NYB", "Gas": "NG=F", "PXE": "PXE"}


def about_oil(title: str) -> bool:
    return bool(ABOUT_OIL.search(title)) and not FOOD_OIL.search(title)


def _plain(field: bytes) -> str:
    text = field.decode("utf-8", "replace").replace("\r", " ").replace("\n", " ")
    return next(csv.reader([text]), [""])[0] if text else ""


def _part(first: int) -> list[tuple[str, str, str, str]]:
    for attempt in range(6):
        try:
            got = requests.get(ARCHIVE, headers={"Range": f"bytes={first}-{first + CHUNK + OVERLAP - 1}"}, timeout=180)
            got.raise_for_status()
            break
        except requests.RequestException:
            if attempt == 5:
                raise
            time.sleep(2**attempt)
    rows = []
    for m in ROW.finditer(got.content):
        if m.start() >= CHUNK:
            break
        title = _plain(m[2])
        if about_oil(title):
            rows.append((m[1].decode(), title, _plain(m[4]), m[3].decode("utf-8", "replace")))
    return rows


def news() -> pd.DataFrame:
    """One row an article. The archive repeats an article for every stock it names."""
    size = int(requests.get(ARCHIVE, headers={"Range": "bytes=0-1"}, timeout=60).headers["Content-Range"].split("/")[1])
    with ProcessPoolExecutor(8) as pool:
        rows = [r for part in pool.map(_part, range(0, size, CHUNK)) for r in part]
    table = pd.DataFrame(rows, columns=["date", "title", "article", "url"])
    table["date"] = pd.to_datetime(table["date"])
    table = table.sort_values(["date", "url"], kind="stable").drop_duplicates("url").drop_duplicates(["date", "title"])
    return table.reset_index(drop=True)


def positions() -> pd.DataFrame:
    got = requests.get(POSITIONS, params={"cftc_contract_market_code": WTI, "$limit": 5000,
                                          "$order": "report_date_as_yyyy_mm_dd"}, timeout=60)
    got.raise_for_status()
    raw = pd.DataFrame(got.json())
    number = {"open_interest": "open_interest_all", "commercial_long": "comm_positions_long_all",
              "commercial_short": "comm_positions_short_all", "other_long": "noncomm_positions_long_all",
              "other_short": "noncomm_positions_short_all"}
    table = pd.DataFrame({k: pd.to_numeric(raw[v]) for k, v in number.items()})
    table.insert(0, "date", pd.to_datetime(raw["report_date_as_yyyy_mm_dd"]))
    return table.drop_duplicates("date").reset_index(drop=True)


def markets() -> pd.DataFrame:
    """Daily closes, a column each."""
    columns = {}
    for name, symbol in CONTROLS.items():
        got = requests.get(f"{config.YAHOO}/{symbol}", params={"period1": 1356998400, "period2": 1735689600, "interval": "1d",
                           "events": "div,split"}, headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        got.raise_for_status()
        columns[name] = yahoo_frame(got.content).set_index("date")["close"]
        time.sleep(0.5)
    return pd.DataFrame(columns)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=["news", "positions", "markets"])
    what = parser.parse_args().what
    OUT.mkdir(parents=True, exist_ok=True)
    table = {"news": news, "positions": positions, "markets": markets}[what]()
    table.to_parquet(OUT / f"{what}.parquet")
    print(table.shape)


if __name__ == "__main__":
    main()
