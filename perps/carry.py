"""Energy carry: dated futures, their curve, and which side it says to take.

The frozen rule is docs/perps/rules/strategy-3-energy-carry.md.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import config, load, trend
from perps.backtest import Market, bars_from_prices

ROOTS = {"KXWTIFUTURE": "CL", "KXBRENTFUTURE": "BZ", "KXHHGASFUTURE": "NG", "KXRBOBFUTURE": "RB",
         "KXDIESELFUTURE": "HO"}
MAIN = ["KXWTIFUTURE", "KXBRENTFUTURE", "KXHHGASFUTURE"]
MIN_DAYS_LEFT = 10
EARLIER_YEARS = 3
UNPAID = {"KXHHGASFUTURE": 0.13}  # share of the slope Kalshi funding left out, December 2026
UNPAID_ELSEWHERE = 0.75
SETTLEMENT = 3  # Databento's stat_type
RANKS = 4
ONE_DAY = np.timedelta64(1, "D")


def contract_calendar(symbology: dict, root: str) -> tuple[pd.DataFrame, pd.Series]:
    """Which contract each instrument id was, and each contract's last trading day.

    Contracts are numbered in order of expiry. The first in line changes to the
    next one's id when it expires; that is what marks an expiry here.
    """
    ranks = [symbology["result"][f"{root}.c.{n}"] for n in range(RANKS)]
    starts = sorted({pd.Timestamp(i["d0"]) for r in ranks for i in r})
    spans = [[(pd.Timestamp(i["d0"]), pd.Timestamp(i["d1"]), int(i["s"])) for i in r] for r in ranks]

    def ids(day):
        return [next((s for a, b, s in r if a <= day < b), None) for r in spans]

    end = max(b for r in spans for _, b, _ in r)
    rows, last_day, first, before = [], {}, 0, None
    for day, until in zip(starts, [*starts[1:], end], strict=True):
        now = ids(day)
        if before is not None and now[0] != before[0]:
            if now[0] != before[1]:
                raise ValueError(f"{root} {day:%Y-%m-%d}: the first contract was not the one next in line")
            last_day[first] = day - pd.Timedelta(days=1)
            first += 1
        rows += [{"from": day, "until": until, "id": i, "contract": first + n}
                 for n, i in enumerate(now) if i is not None]
        before = now
    for n in range(RANKS):  # not expired yet: the same month a year earlier, one year on
        last_day[first + n] = last_day[first + n - 12] + pd.DateOffset(years=1)
    return pd.DataFrame(rows), pd.Series(last_day)


def by_contract(values: pd.DataFrame, spans: pd.DataFrame, column: str) -> pd.DataFrame:
    """Table of ``column``: a row per day, a column per contract."""
    joined = values.merge(spans, on="id")
    joined = joined[(joined["day"] >= joined["from"]) & (joined["day"] < joined["until"])]
    return joined.pivot_table(index="day", columns="contract", values=column, aggfunc="last").sort_index()


def settlements(rows: pd.DataFrame) -> pd.DataFrame:
    """One settlement for each instrument and day: the final one, else the latest sent."""
    rows = rows[rows["stat_type"] == SETTLEMENT].dropna(subset=["ts_ref", "price"])
    rows = rows.assign(day=pd.to_datetime(rows["ts_ref"], utc=True).dt.tz_localize(None).dt.normalize(),
                       final=(rows["stat_flags"].astype(int) & 1) > 0)
    rows = rows[rows["day"].dt.dayofweek < 5]  # one stray Sunday in crude, 2014-02-23
    rows = rows.sort_values(["final", "ts_recv"], kind="stable").drop_duplicates(["instrument_id", "day"], keep="last")
    return rows.rename(columns={"instrument_id": "id"})[["day", "id", "price"]]


@dataclass
class Curve:
    """One market. ``days`` feeds the backtester; ``decisions`` has a row per month-end."""

    days: pd.DataFrame
    decisions: pd.DataFrame
    slope: pd.Series  # each day, ln(near / next) a calendar day, with the pair chosen at month-end
    gaps: int  # days on which the held contract had no settlement


def month_ends(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Last trading day of each month that is over: a later month has begun."""
    month = days.to_period("M")
    return days[:-1][month[:-1] != month[1:]]


def pair(day: pd.Timestamp, last_day: pd.Series) -> tuple[int, int]:
    """First contract with enough trading days left, and the one after it."""
    ahead = last_day[last_day > day].sort_index()
    left = np.busday_count(np.datetime64(day.date()) + ONE_DAY, ahead.to_numpy().astype("datetime64[D]") + ONE_DAY)
    near = ahead.index[np.argmax(left >= MIN_DAYS_LEFT)]
    return int(near), int(near) + 1


def build(settle: pd.DataFrame, low: pd.DataFrame, high: pd.DataFrame, last_day: pd.Series) -> Curve:
    """Chain the held contracts. A new one is taken at the settlement after each month-end."""
    days = settle.index
    ends = month_ends(days)
    decisions = []
    for day in ends:
        near, far = pair(day, last_day)
        between = (last_day[far] - last_day[near]).days
        decisions.append({"day": day, "near": near, "next": far, "days_between": between,
                          "slope": np.log(settle.at[day, near] / settle.at[day, far]) / between})
    decisions = pd.DataFrame(decisions).set_index("day")
    chosen = decisions.reindex(days).ffill()
    # The contract taken at a month-end is bought at the next day's settlement, so
    # that day's return still belongs to the old one.
    carried = decisions["next"].reindex(days).ffill().shift(2)
    after = decisions["next"].reindex(days).ffill().shift(1)
    rows, index, last_price, gaps = [], 1.0, {}, 0
    for day in days[after.notna().to_numpy()]:
        old, new = carried[day], int(after[day])
        price = settle.at[day, new]
        moved = np.nan
        if old == old:
            old = int(old)
            now = settle.at[day, old]
            if now != now and last_day[old] < day and old != new:
                # Brent moved its expiry to month-end in January 2016, so one contract
                # settled for good the day before it was due to be swapped.
                now = last_price[old]
            if now != now:
                gaps += 1  # no settlement, no candle: orders wait and the next return spans the gap
                continue
            moved = now / last_price[old]
            index *= moved
            lows, highs = (t.at[day, old] / now if old in t and day in t.index else np.nan for t in (low, high))
        if price != price:
            raise ValueError(f"contract {new} has no settlement on {day:%Y-%m-%d}, when it is taken")
        last_price = {new: price}
        if moved == moved:
            rows.append({"day": day, "close": index, "low": index * np.nanmin([1.0, lows]),
                         "high": index * np.nanmax([1.0, highs]), "roll": old != new})
        else:
            rows.append({"day": day, "close": index, "low": index, "high": index, "roll": False})
    frame = pd.DataFrame(rows)
    frame["open"] = frame["close"]  # every fill is at a settlement
    end = pd.DatetimeIndex(frame.pop("day")).tz_localize("UTC") + pd.Timedelta(hours=trend.DAY_END)
    frame.insert(0, "start", end - pd.Timedelta(days=1))
    frame.insert(1, "end", end)
    near = np.array([settle.at[d, int(c)] if c == c else np.nan for d, c in chosen["near"].items()])
    far = np.array([settle.at[d, int(c)] if c == c else np.nan for d, c in chosen["next"].items()])
    with np.errstate(invalid="ignore", divide="ignore"):  # April 2020 settled below zero
        slope = pd.Series(np.log(near / far), days) / chosen["days_between"]
    slope = slope.replace([np.inf, -np.inf], np.nan).ffill()
    for table in (decisions, slope):
        table.index = table.index.tz_localize("UTC") + pd.Timedelta(hours=trend.DAY_END)
    return Curve(frame, decisions, slope, gaps)


def curve(ticker: str) -> Curve:
    folder, root = load.CLEAN / "databento", ROOTS[ticker]
    symbology = json.loads((folder / "symbology.json").read_text())
    spans, last_day = contract_calendar(symbology, root)
    settle = by_contract(pd.read_parquet(folder / "settlements.parquet"), spans, "price")
    daily = pd.read_parquet(folder / "daily.parquet")
    return build(settle, by_contract(daily, spans, "low"), by_contract(daily, spans, "high"), last_day)


def until(c: Curve, end: pd.Timestamp) -> Curve:
    """Only what was known before ``end``."""
    return Curve(c.days[c.days["end"] < end].reset_index(drop=True), c.decisions[c.decisions.index < end],
                 c.slope[c.slope.index < end], c.gaps)


def carry_side(slope: pd.Series) -> pd.Series:
    """Rule C: long when the near month is dearer."""
    return np.sign(slope)


def seasonal_side(slope: pd.Series) -> pd.Series:
    """Rule G: against the average of the same month-end in earlier years."""
    month = slope.groupby(slope.index.month)
    count = month.cumcount()
    usual = (month.cumsum() - slope) / count.where(count > 0)
    return np.sign(slope - usual.where(count >= EARLIER_YEARS))


def targets(curves: dict[str, Curve], sides: dict[str, pd.Series]) -> pd.DataFrame:
    """Account shares for each month-end, equal risk in each market with a signal."""
    weights = {}
    for t, side in sides.items():
        vol = trend.yearly_vol(curves[t].days.set_index("end")["close"], trend.VOL_DAYS)
        weights[t] = side * trend.RISK / vol.reindex(side.index)
    table = pd.DataFrame(weights).dropna(how="all")
    return table.div(table.notna().sum(axis=1), axis=0)


def market(ticker: str, c: Curve, side: pd.Series, kalshi_case: bool = False) -> Market:
    """Dated futures at Kalshi's costs. ``kalshi_case`` takes off the slope funding does not pay."""
    days = c.days.copy()
    # Turning round closes one contract and opens the other: two legs, already in the order.
    known = side.reindex(side.index.union(days["end"])).ffill()
    now = known.shift(1).reindex(days["end"]).to_numpy()
    turned = np.r_[False, now[1:] != now[:-1]]
    days["roll"] = days["roll"] & ~turned
    paid = None
    if kalshi_case:
        slope = c.slope.reindex(days["end"])
        gap = days["end"].diff().dt.days.fillna(1).to_numpy()
        rate = slope.abs().to_numpy() * gap * UNPAID.get(ticker, UNPAID_ELSEWHERE)
        paid = pd.DataFrame({"time": days["end"], "rate": rate, "against": True})
    return Market(bars_from_prices(days, load.assumed_spread_bp(ticker)),
                  config.TAKER_FEE_BP[config.BY_TICKER[ticker].group], load.maintenance(ticker), paid)
