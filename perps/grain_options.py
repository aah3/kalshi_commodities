"""Corn and soybean option quotes from Databento. Rule: docs/perps/rules/strategy-grain-vol.md.

python -m perps.grain_options quote           price of everything the test needs, free
python -m perps.grain_options buy --max 10    costs money; needs Alfredo's yes
python -m perps.grain_options clean

Prices and strikes are cents a bushel. One contract is 5,000 bushels, so one cent is $50.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from io import BytesIO

import numpy as np
import pandas as pd
import pyarrow as pa

from perps import config, databento, load

RAW, CLEAN = config.DATA_DIR / "raw" / "grain_options", load.CLEAN / "grain_options"
CURVES = load.CLEAN / "databento" / "curves" / "farm_energy_settlements.parquet"
START, END = pd.Timestamp("2010-06-07"), pd.Timestamp("2024-01-01")
CENTRAL = "America/Chicago"
MARKETS = {"ZC": "OZC", "ZS": "OZS"}
MONTHS = dict(zip("FGHJKMNQUVXZ", range(1, 13)))
FUTURES = {"ZC": (3, 5, 7, 9, 12), "ZS": (1, 3, 5, 7, 8, 9, 11)}
LONGEST, REACH = 44, 0.5  # days to expiry, and how far from the future's price strikes are bought
MULTIPLIER = 50.0  # dollars a cent


def settlements(market: str) -> pd.DataFrame:
    """Daily settlement by delivery month."""
    d = pd.read_parquet(CURVES)
    return d[d["market"] == market].pivot(index="day", columns="contract", values="price").sort_index()


@cache
def sessions() -> pd.DatetimeIndex:
    """Trading days. The settlement file also has holidays, when every price of both crops repeats."""
    change = pd.concat([settlements(m).diff().abs().sum(axis=1) for m in MARKETS], axis=1).sum(axis=1)
    return change.index[(change.index >= START) & ((change > 0) | (change.index == START))]


def expiry(month: pd.Period, days: pd.DatetimeIndex) -> pd.Timestamp:
    """CME: the Friday at least two business days before the last business day of the month before the contract month."""
    before = days[days.to_period("M") == month - 1]
    last = before[-1] if len(before) else (month - 1).end_time.normalize()
    friday = last - pd.Timedelta(days=(last.dayofweek - 4) % 7)
    if len(days[(days >= friday) & (days < last)]) < 2:
        friday -= pd.Timedelta(days=7)
    return days[days.searchsorted(friday, "right") - 1]


def underlying(market: str, month: pd.Period) -> str:
    """The future an option turns into: the same month, or the next delivery month."""
    while month.month not in FUTURES[market]:
        month += 1
    return str(month)


def expiries() -> pd.Series:
    """Expiry day of each option month."""
    days = sessions()
    return pd.Series({m: expiry(m, days) for m in pd.period_range("2010-07", "2024-03", freq="M")})


def weekly(days: pd.DatetimeIndex | None = None) -> pd.DatetimeIndex:
    days = sessions() if days is None else days
    days = days[(days >= START) & (days < END)]
    week = days.to_period("W")
    return days[np.r_[week[1:] != week[:-1], True]]


def reports() -> pd.DataFrame:
    """The monthly crop report: its session, and the session before."""
    d = pd.read_csv(CLEAN / "report_days.csv", parse_dates=["date"])
    days, at = sessions(), pd.DatetimeIndex(d["date"])
    at = at[(at > START) & (at < END) & at.isin(days)]
    return pd.DataFrame({"before": days[days.searchsorted(at) - 1], "day": at})


def moment(day: pd.Timestamp) -> pd.Timestamp:
    """1:00 PM Chicago, 15 to 20 minutes before the close; 11:30 AM on days that close at noon."""
    thanksgiving = day.month == 11 and 23 <= day.day <= 29 and day.dayofweek == 4
    short = thanksgiving or (day.month, day.day) in ((7, 3), (12, 24)) or str(day.date()) in ("2016-12-23", "2017-12-22")
    return (day + (pd.Timedelta(hours=11, minutes=30) if short else pd.Timedelta(hours=13))).tz_localize(CENTRAL).tz_convert("UTC")


def requests_needed() -> dict[pd.Timestamp, dict]:
    """For each day, the option symbols to buy: every month with 1 to 44 days left, strikes within half of the future's price."""
    names = pd.read_parquet(CLEAN / "symbols.parquet").assign(d0=lambda x: pd.to_datetime(x["d0"]), d1=lambda x: pd.to_datetime(x["d1"]))
    groups = {k: g for k, g in names.groupby(["root", "m", "y"])}
    letters = {v: k for k, v in MONTHS.items()}
    price, ends, out = {m: settlements(m).ffill() for m in MARKETS}, expiries(), {}
    r = reports()
    for day in sorted({*weekly(), *r["before"], *r["day"]}):
        symbols = []
        for month in ends.index[(ends > day) & ((ends - day).dt.days <= LONGEST)]:
            for market, root in MARKETS.items():
                g = groups.get((root, letters[month.month], month.year % 10))
                if g is None:
                    continue
                f = price[market][underlying(market, month)]
                f = f[f.index < day].dropna().iloc[-1] if (f.index < day).any() else np.nan
                live = g[(g["d0"] <= day) & (g["d1"] > day) & (g["strike"] > f * (1 - REACH)) & (g["strike"] < f * (1 + REACH))]
                live = live.drop_duplicates(["right", "strike"])
                symbols += [f"{root}{letters[month.month]}{month.year % 10} {a}{b:04d}" for a, b in zip(live["right"], live["strike"])]
        if symbols:
            at = moment(day)
            out[day] = {"dataset": "GLBX.MDP3", "symbols": ",".join(symbols), "stype_in": "raw_symbol", "schema": "bbo-1m",
                        "start": at.isoformat(), "end": (at + pd.Timedelta(minutes=1)).isoformat()}
    return out


def quote(needed: dict) -> float:
    with ThreadPoolExecutor(24) as pool:
        costs = pd.Series(dict(zip(needed, pool.map(lambda q: float(databento.call("POST", "metadata.get_cost", data=q).text), needed.values()))))
    weeks = costs.index.isin(weekly())
    count = sum(q["symbols"].count(",") + 1 for q in needed.values())
    print(f"{len(costs)} days, {count:,} contract quotes: ${costs.sum():.2f}, of which weekly days ${costs[weeks].sum():.2f} and report days ${costs[~weeks].sum():.2f}")
    print(costs.groupby(costs.index.year).agg(["size", "sum"]).round(3).T.to_string())
    return costs.sum()


def buy(limit: float) -> None:
    needed = {d: q for d, q in requests_needed().items() if not (RAW / f"{d:%Y-%m-%d}.csv.zst").exists()}
    if quote(needed) > limit:
        raise SystemExit("over the limit; nothing bought")
    RAW.mkdir(parents=True, exist_ok=True)

    def get(item):
        day, q = item
        body = databento.call("POST", "timeseries.get_range", data={
            **q, "stype_out": "instrument_id", "encoding": "csv", "compression": "zstd", "pretty_px": "true", "pretty_ts": "true",
            "map_symbols": "true"}).content
        (RAW / f"{day:%Y-%m-%d}.csv.zst").write_bytes(body)

    with ThreadPoolExecutor(24) as pool:
        list(pool.map(get, needed.items()))


def parse(symbols: pd.Series, day: pd.Timestamp) -> pd.DataFrame:
    """Names such as 'OZCN4 C0450'. The year is the first one ending in that digit whose month is not over."""
    s = symbols.astype(str).str.extract(r"^(OZ[CS])([FGHJKMNQUVXZ])(\d) ([CP])(\d+)$")
    month = s[1].map(MONTHS).astype(int)
    year = day.year + (s[2].astype(int) - day.year) % 10
    period = pd.PeriodIndex.from_fields(year=year.to_numpy(), month=month.to_numpy(), freq="M")
    return pd.DataFrame({"market": s[0].map({v: k for k, v in MARKETS.items()}), "month": period, "right": s[3], "strike": s[4].astype(float)},
                        index=symbols.index)


def clean() -> None:
    ends, frames = expiries(), []
    for path in sorted(RAW.glob("*.csv.zst")):
        rows = pd.read_csv(pa.CompressedInputStream(BytesIO(path.read_bytes()), "zstd"), usecols=["symbol", "bid_px_00", "ask_px_00"])
        if len(rows):
            day = pd.Timestamp(path.name[:10])
            frames.append(parse(rows["symbol"], day).assign(day=day, bid=rows["bid_px_00"], ask=rows["ask_px_00"]))
    d = pd.concat(frames, ignore_index=True)
    d["expiry"] = d["month"].map(ends)
    d["month"] = d["month"].astype(str)
    d.to_parquet(CLEAN / "quotes.parquet", index=False)
    print(d.groupby("market")["day"].nunique().to_dict(), f"{len(d):,} quotes")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["quote", "buy", "clean"])
    parser.add_argument("--max", type=float, default=0.0, help="most dollars to spend")
    a = parser.parse_args()
    {"quote": lambda: quote(requests_needed()), "buy": lambda: buy(a.max), "clean": clean}[a.step]()


if __name__ == "__main__":
    main()
