"""Supply gap: official forecasts of tightness against what futures already show.

The frozen rule is docs/perps/rules/strategy-supply-gap.md. Every score uses only reports and
prices from that month or earlier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import balances

ENERGY = {market: series for series, market in balances.SERIES.items()}
CROPS = {"ZC": ("corn_us", "corn_world"), "ZW": ("srw_us", "wheat_world"), "KE": ("hrw_us", "wheat_world"),
         "ZS": ("soybeans_us", "soybeans_world"), "ZM": ("meal_us", "meal_world"), "ZL": ("soyoil_us", "soyoil_world")}
MEATS = {"LE": "beef", "HE": "pork"}
MARKETS = [*ENERGY, *CROPS, *MEATS]
OIL = {"CL", "BZ", "RB", "HO"}
# (smallest price step, dollars for one point of price) in the units the exchange quotes
CONTRACTS = {"CL": (0.01, 1000), "BZ": (0.01, 1000), "RB": (0.0001, 42000), "HO": (0.0001, 42000), "NG": (0.001, 10000),
             "ZC": (0.25, 50), "ZW": (0.25, 50), "KE": (0.25, 50), "ZS": (0.25, 50), "ZM": (0.1, 100), "ZL": (0.01, 600),
             "LE": (0.025, 400), "HE": (0.025, 400)}
FEE = 2.50  # dollars a contract, each way
AHEAD, YEARS_BACK, REVISION = 6, 3, 3  # months, years, months
HISTORY, LIMIT = 36, 3.0
MIN_DAYS_LEFT, VOL_DAYS, MOVE_DAYS = 45, 60, 63
SIDE, OIL_A_SIDE, FEWEST = 4, 2, 9
BOOK_VOL, MOST_GROSS, SESSIONS = 0.10, 4.0, 252
LETTERS = {c: i + 1 for i, c in enumerate("FGHJKMNQUVXZ")}


# --- our view -------------------------------------------------------------------------------------

def standardize(values: pd.DataFrame) -> pd.DataFrame:
    """Distance from the average of all earlier months, in their standard deviations."""
    past = values.shift(1).expanding(HISTORY)
    return ((values - past.mean()) / past.std()).clip(-LIMIT, LIMIT)


def energy_parts(rows: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Level and revision of one stock series; ``rows`` has report, month (periods) and value."""
    table = rows.pivot(index="report", columns="month", values="value")
    level, revision = {}, {}
    for report in table.index:
        now, target = table.loc[report], report + AHEAD
        level[report] = -np.log(now[target] / np.mean([now[target - 12 * y] for y in range(1, YEARS_BACK + 1)]))
        if report - REVISION in table.index:
            revision[report] = -np.log(now[target] / table.at[report - REVISION, target])
    return pd.Series(level), pd.Series(revision, dtype=float)


def crop_parts(rows: pd.DataFrame) -> pd.DataFrame:
    """Level, revision and its supply and demand parts for one crop series, by report."""
    wide = rows.pivot(index=["report", "season"], columns="item", values="value")
    use = "use" if "use" in wide else "home"
    seen, known, out = {}, {}, {}
    for report in sorted(rows["report"].unique()):
        now = wide.loc[report]
        now = now[now["stocks"].notna() & now[use].notna()]
        known.update((now["stocks"] / now[use]).items())
        season = now.index.max()
        before = [known.get(f"{int(season) - y}") for y in (1, 2)]
        row = {"level": -np.log(known[season] / np.mean(before)) if None not in before else np.nan}
        # The oldest of the last three months' reports that already had this season.
        old = next((seen[r] for r in (report - n for n in range(REVISION, 0, -1)) if r in seen and season in seen[r].index), None)
        if old is None:
            row |= {"revision": 0.0, "supply": 0.0, "demand": 0.0}
        else:
            a, b = old.loc[season], now.loc[season]
            row["revision"] = -np.log((b["stocks"] / b[use]) / (a["stocks"] / a[use]))
            row["supply"] = -((b["output"] + b["opening"]) - (a["output"] + a["opening"])) / a[use]
            row["demand"] = (b[use] - a[use]) / a[use]
        seen[report], out[report] = now, row
    return pd.DataFrame(out).T


def meat_parts(rows: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Expected output over the next three quarters against a year earlier, and its revision."""
    known, seen, level, revision = {}, {}, {}, {}
    for report, now in rows.groupby("report"):
        now = {pd.Period(s, "Q"): v for s, v in zip(now["season"], now["value"])}
        known.update(now)
        ahead = [q for q in (report.asfreq("Q") + n for n in (1, 2, 3)) if q in now and q - 4 in known]
        level[report] = -np.log(sum(now[q] for q in ahead) / sum(known[q - 4] for q in ahead)) if ahead else np.nan
        old = next((seen[r] for r in (report - n for n in range(REVISION, 0, -1)) if r in seen), {})
        both = [q for q in ahead if q in old]
        revision[report] = -np.log(sum(now[q] for q in both) / sum(old[q] for q in both)) if both else 0.0
        seen[report] = now
    return pd.Series(level), pd.Series(revision)


def view(steo: pd.DataFrame, wasde: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Score for each market and month. Above zero: tighter than that market's usual forecast."""
    steo = steo.assign(report=pd.PeriodIndex(steo["report"], freq="M"), month=pd.PeriodIndex(steo["month"], freq="M"))
    wasde = wasde.assign(report=pd.PeriodIndex(wasde["report"], freq="M"))
    months = pd.period_range(steo["report"].min(), steo["report"].max(), freq="M")
    farm_months = months[months >= wasde["report"].min()]
    parts = {}
    for market, series in ENERGY.items():
        level, revision = energy_parts(steo[steo["series"] == series])
        parts[market] = pd.DataFrame({"level": level, "revision": revision}).reindex(months)
    for market, series in CROPS.items():
        both = [crop_parts(wasde[wasde["series"] == s]).reindex(farm_months).ffill(limit=1) for s in series]
        scored = [standardize(b) for b in both]  # US and world each against their own past
        parts[market] = sum(scored) / len(scored)
    for market, series in MEATS.items():
        level, revision = meat_parts(wasde[wasde["series"] == series])
        parts[market] = pd.DataFrame({"level": level, "revision": revision}).reindex(farm_months).ffill(limit=1)
    scores = {m: (p if m in CROPS else standardize(p)) for m, p in parts.items()}
    return pd.DataFrame({m: s[["level", "revision"]].mean(axis=1, skipna=False) for m, s in scores.items()}).reindex(months), scores


# --- the market's view ----------------------------------------------------------------------------

def delivery(symbol: str, day: pd.Timestamp) -> tuple[str, pd.Period]:
    """'ZCH5' seen in 2014 is corn for March 2015."""
    root, letter, digits = re.fullmatch(r"(..)([FGHJKMNQUVXZ])(\d+)", symbol).groups()
    size = 10 ** len(digits)
    year = day.year - day.year % size + int(digits)
    month = pd.Period(year=year, month=LETTERS[letter], freq="M")
    return root, month if month >= day.to_period("M") - 2 else month + 12 * size


@dataclass
class Futures:
    """One market: settlements with a column for each delivery month, and each one's last day."""

    settle: pd.DataFrame
    last_day: pd.Series

    def near(self, day: pd.Timestamp) -> pd.Period:
        prices = self.settle.loc[day].dropna()
        good = [c for c in prices.index if (self.last_day[c] - day).days >= MIN_DAYS_LEFT]
        return min(good)

    def far(self, day: pd.Timestamp, near: pd.Period) -> pd.Period | None:
        """The contract closest to a year after ``near``, between 9 and 15 months."""
        good = [c for c in self.settle.loc[day].dropna().index if 9 <= (c - near).n <= 15]
        return min(good, key=lambda c: (abs((c - near).n - 12), c)) if good else None


def month_ends(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    months = days.to_period("M")
    return days[:-1][months[:-1] != months[1:]]


def held(futures: Futures) -> pd.Series:
    """The contract in use each day: chosen at a month end, taken at the next session's settlement."""
    days = futures.settle.index
    ends = [d for d in month_ends(days)]
    return pd.Series({d: futures.near(d) for d in ends}).reindex(days).ffill()


def chained(futures: Futures, chosen: pd.Series) -> pd.Series:
    """Daily returns of the contract in use, never across two contracts."""
    carried = chosen.shift(2)  # chosen at a month end, bought a session later, first return the day after
    filled = futures.settle.ffill(limit=5)
    before = filled.shift(1)
    out = {d: filled.at[d, c] / before.at[d, c] - 1 for d, c in carried.items() if isinstance(c, pd.Period)}
    return pd.Series(out, dtype=float)


def market_parts(futures: Futures) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """Curve and three-month move at each month end, the daily returns, and the contract in use."""
    chosen = held(futures)
    returns = chained(futures, chosen)
    rows = {}
    for day in month_ends(futures.settle.index):
        near = chosen[day]
        far = futures.far(day, near)
        curve = np.log(futures.settle.at[day, near] / futures.settle.at[day, far]) * 12 / (far - near).n if far is not None else np.nan
        past = returns.loc[:day].tail(MOVE_DAYS)
        rows[day.to_period("M")] = {"curve": curve, "move": np.log1p(past).sum() if len(past) == MOVE_DAYS else np.nan}
    return pd.DataFrame(rows).T, returns, chosen


# --- the gap and the book -------------------------------------------------------------------------

def gap(ours: pd.DataFrame, theirs: pd.DataFrame) -> pd.DataFrame:
    """What a line fitted across markets, one month at a time, leaves of our view."""
    out = {}
    for month in ours.index.intersection(theirs.index):
        both = pd.DataFrame({"v": ours.loc[month], "m": theirs.loc[month]}).dropna()
        if len(both) >= FEWEST:
            slope, start = np.polyfit(both["m"], both["v"], 1)
            out[month] = both["v"] - start - slope * both["m"]
    return pd.DataFrame(out).T.reindex(columns=ours.columns)


def sides(score: pd.Series) -> pd.Series:
    """+1 for the four highest, -1 for the four lowest, at most two oil markets on a side."""
    score, out = score.dropna().sort_values(kind="stable"), {}
    for sign, order in ((1, score.index[::-1]), (-1, score.index)):
        taken = []
        for m in order:
            if len(taken) < SIDE and m not in out and not (m in OIL and sum(t in OIL for t in taken) == OIL_A_SIDE):
                taken.append(m)
        out |= dict.fromkeys(taken, sign)
    return pd.Series(out, dtype=float)


def weights(side: pd.Series, returns: pd.DataFrame) -> pd.Series:
    """Equal risk in each market, the book scaled to its yearly volatility. ``returns`` end at the decision."""
    recent = returns[side.index].tail(VOL_DAYS).fillna(0.0)
    raw = side / recent.std()
    raw *= BOOK_VOL / ((recent @ raw).std() * np.sqrt(SESSIONS))
    return raw * min(1.0, MOST_GROSS / raw.abs().sum())
