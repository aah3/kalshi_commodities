"""Timed news headlines from GDELT, for the news risk indices.

python -m perps.headlines collect     # 2015-02-19 to now, resumable, about an hour
python -m perps.headlines count       # what was kept, by year

GDELT 2.0 publishes a file every 15 minutes listing the English news pages it has just seen anywhere in the
world, free and without a key. Taking every file would be 3 TB, so this takes eight a day at fixed New York
times (``TIMES``). Each file is read, the headlines that pass a wide net are kept, and the rest is only counted.

Pages carry a title only from late 2019. The words in the page address repeat the headline on nearly all
sites and exist for every year, so they are the headline used throughout. The title is kept for checks.
"""

from __future__ import annotations

import argparse
import html
import io
import re
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor

import pandas as pd
import requests

from perps import config

# Google's own address for the bucket behind data.gdeltproject.org.
HOST = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2"
OUT = config.DATA_DIR / "clean" / "headlines"
FIRST = "2015-02-19"
# New York time at which the file appears. The day's last one leaves half an hour before oil settles at 2:30 PM.
TIMES = ("02:00", "05:00", "08:00", "11:00", "14:00", "17:00", "20:00", "23:00")
FEWEST_WORDS = 4
TITLE = re.compile(rb"<PAGE_TITLE>(.*?)</PAGE_TITLE>")
WORD = re.compile(r"[a-z]+")
# Deliberately wide: every factor's own filter works inside this. A factor about something else needs a new collection.
NET = re.compile(r"\b(?:" + "|".join((
    # places
    "iran\\w*|iraq\\w*|israel\\w*|gaza|hamas|hezbollah|houthis?|yemen\\w*|saudis?|aramco|qatar\\w*|kuwait\\w*|emirates|uae|"
    "bahrain|oman|syria\\w*|lebanon|lebanese|libya\\w*|tehran|hormuz|persian|middle east|gulf|red sea|suez|mandeb|irgc|"
    "russia\\w*|ukrain\\w*|kremlin|putin|black sea|crimea\\w*|venezuela\\w*|nigeria\\w*|kazakh\\w*|taiwan\\w*|panama canal",
    # energy
    "oil|crude|brent|wti|opec|petroleum|gasoline|diesel|fuels?|refiner\\w+|pipelines?|lng|natural gas|gas prices?|tankers?|"
    "barrels?|shale|drilling|rigs?|iea|eia|energy|electricity|power grid|power demand|power plants?",
    # trade and shipping
    "sanctions?|sanctioned|tariffs?|embargo\\w*|price cap|export (?:ban|control|curb)s?|trade war|supply chains?|shipping|"
    "freight|ports?|containers?|vessels?|cargo\\w*|shortages?|blockade\\w*|chokepoints?|force majeure|outages?",
    # other commodities
    "gold|silver|copper|aluminium|aluminum|nickel|lithium|cobalt|rare earths?|critical minerals?|uranium|steel|iron ore|"
    "mines?|mining|miners?|platinum|palladium|commodit\\w+|wheat|corn|soy\\w*|grains?|fertili[sz]ers?|food (?:prices?|security|crisis)|"
    "harvests?|crops?|droughts?|hurricanes?|heatwaves?|heat wave|cold snap|polar vortex|el nino",
    # economy
    "recession\\w*|pmi|manufacturing|factory|factories|industrial|gdp|inflation|economy|economic growth|stimulus|slowdown|"
    "nationali[sz]\\w+|expropriat\\w+|royalt(?:y|ies)|electric (?:vehicles?|cars?)|evs|batter(?:y|ies)|data cent(?:er|re)s?|renewables?|solar|wind farms?",
)) + r")\b")


def headline(address: str) -> str:
    """The words of a page address that repeat its headline, or nothing."""
    path = address.split("//", 1)[-1].split("?", 1)[0].lower().split("/")[1:]
    best: list[str] = []
    for part in path:
        # A piece mixing letters and digits is an article number, not a word.
        words = [w for w in re.split(r"[^a-z0-9]+", part) if w.isalpha() and w not in ("html", "htm", "php", "aspx", "amp")]
        if len(words) >= len(best):
            best = words
    return " ".join(best) if len(best) >= FEWEST_WORDS else ""


def read(content: bytes) -> tuple[list[tuple], int, int]:
    """Kept rows (site, headline, title), how many pages were listed and how many had a usable headline."""
    archive = zipfile.ZipFile(io.BytesIO(content))
    rows, listed, usable = [], 0, 0
    for line in archive.read(archive.namelist()[0]).split(b"\n"):
        cells = line.split(b"\t", 5)
        if len(cells) < 6:
            continue
        listed += 1
        text = headline(cells[4].decode("utf-8", "replace"))
        if not text:
            continue
        usable += 1
        if NET.search(text):
            title = TITLE.search(line)
            rows.append((cells[3].decode("utf-8", "replace"), text,
                         html.unescape(title[1].decode("utf-8", "replace")) if title else ""))
    return rows, listed, usable


def files(first: str, last: str) -> list[pd.Timestamp]:
    """Every file wanted, in UTC."""
    days = pd.date_range(first, last, freq="D")
    local = pd.DatetimeIndex([pd.Timestamp(f"{d:%Y-%m-%d} {t}") for d in days for t in TIMES])
    return list(local.tz_localize(config.EASTERN, ambiguous=False, nonexistent="shift_forward").tz_convert("UTC").unique())


def month(name: str) -> str:
    """Collect one month. A finished month is never fetched again; the current one always is."""
    done = OUT / "files" / f"{name}.parquet"
    now = pd.Timestamp.now(tz="UTC")
    if done.exists():
        return f"{name} already there"
    first = max(pd.Timestamp(FIRST), pd.Timestamp(f"{name}-01"))
    last = pd.Timestamp(f"{name}-01") + pd.offsets.MonthEnd(0)
    session, kept, log = requests.Session(), [], []
    for seen in files(f"{first:%Y-%m-%d}", f"{last:%Y-%m-%d}"):
        if seen > now - pd.Timedelta(minutes=30):
            continue
        status, listed, usable, rows = 0, 0, 0, []
        for attempt in range(5):
            try:
                got = session.get(f"{HOST}/{seen:%Y%m%d%H%M%S}.gkg.csv.zip", timeout=90)
                status = got.status_code
                if status == 200:
                    rows, listed, usable = read(got.content)
                elif status == 429 or status >= 500:
                    raise requests.HTTPError(str(status))
                break
            except (requests.RequestException, zipfile.BadZipFile):
                time.sleep(2**attempt)
        kept += [(seen, *r) for r in rows]
        log.append((seen, status, listed, usable, len(rows)))
    table = pd.DataFrame(kept, columns=["seen", "site", "headline", "title"])
    table.to_parquet(OUT / "kept" / f"{name}.parquet", compression="zstd")
    pd.DataFrame(log, columns=["seen", "status", "listed", "usable", "kept"]).to_parquet(done)
    return f"{name} {len(log)} files, {sum(r[1] != 200 for r in log)} missing, {len(table):,} kept"


def collect() -> None:
    for folder in ("kept", "files"):
        (OUT / folder).mkdir(parents=True, exist_ok=True)
    now = pd.Timestamp.now()
    (OUT / "files" / f"{now:%Y-%m}.parquet").unlink(missing_ok=True)
    names = [str(m) for m in pd.period_range(FIRST, now, freq="M")]
    # Mixed order, so that a run cut short still covers all years.
    order = [n for k in range(12) for n in names[k::12]]
    with ProcessPoolExecutor(10) as pool:
        for line in pool.map(month, order):
            print(line, flush=True)


def log() -> pd.DataFrame:
    return pd.concat([pd.read_parquet(p) for p in sorted((OUT / "files").glob("*.parquet"))], ignore_index=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["collect", "count"])
    if parser.parse_args().what == "collect":
        collect()
    table = log()
    year = table["seen"].dt.year
    out = table.groupby(year)[["listed", "usable", "kept"]].sum()
    out["files"], out["missing"] = table.groupby(year).size(), (table["status"] != 200).groupby(year).sum()
    print(out.to_string())


if __name__ == "__main__":
    main()
