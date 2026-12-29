"""Curve momentum ("basis-momentum", Boons and Prado 2019): have nearby futures beaten the next ones?

The frozen rule is docs/perps/rules/strategy-curve-momentum.md. Every score uses only prices up to
that month's last session.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import supply_gap as sg

MONTHS_BACK = 12
SIDE, FEWEST = 4, 9
MOST_APART = 3  # months between the first and second contract; more would mean a missing one
SECOND = "+"  # "CL+" is the second contract of "CL"


def pair(futures: sg.Futures, day: pd.Timestamp) -> tuple[pd.Period, pd.Period] | None:
    """At a month end: the first contract that outlives the coming month, and the one after it."""
    coming = day.to_period("M") + 1
    alive = sorted(c for c in futures.settle.loc[day].dropna().index if futures.last_day[c].to_period("M") > coming)
    if len(alive) < 2 or (alive[1] - alive[0]).n > MOST_APART:
        return None
    return alive[0], alive[1]


def monthly(futures: sg.Futures) -> pd.DataFrame:
    """For each month end: the two contracts picked, and what the two picked a month earlier returned."""
    filled, days = futures.settle.ffill(limit=5), sg.month_ends(futures.settle.index)
    rows, before = {}, None
    for day in days:
        row = {"day": day, "first": None, "second": None, "r1": np.nan, "r2": np.nan, "slope": np.nan}
        if before is not None and before["first"] is not None and day.to_period("M") == before["day"].to_period("M") + 1:
            for leg, name in (("first", "r1"), ("second", "r2")):
                row[name] = filled.at[day, before[leg]] / filled.at[before["day"], before[leg]] - 1
        picked = pair(futures, day)
        if picked:
            one, two = row["first"], row["second"] = picked
            row["slope"] = np.log(futures.settle.at[day, one] / futures.settle.at[day, two]) * 12 / (two - one).n
        rows[day.to_period("M")] = before = row
    return pd.DataFrame(rows).T


def scores(table: pd.DataFrame) -> pd.DataFrame:
    """Curve momentum, and the two older signals it is built from."""
    grown = (1 + table[["r1", "r2"]].astype(float)).rolling(MONTHS_BACK, min_periods=MONTHS_BACK).apply(np.prod, raw=True)
    out = pd.DataFrame({"curve": grown["r1"] - grown["r2"], "momentum": grown["r1"] - 1, "slope": table["slope"].astype(float)})
    return out.where(table["first"].notna())


def sides(score: pd.Series) -> pd.Series:
    """+1 for the four highest, -1 for the four lowest."""
    order = score.dropna().sort_values(kind="stable").index
    return pd.Series({**dict.fromkeys(order[-SIDE:], 1.0), **dict.fromkeys(order[:SIDE], -1.0)})


def shares(side: pd.Series, spread: bool) -> pd.Series:
    """Equal dollars in each market, two times the account in all. ``spread`` sells the second contract against the first."""
    first = side * 2.0 / side.abs().sum()
    if not spread:
        return first
    return pd.concat([first / 2, (-first / 2).rename(lambda m: m + SECOND)])
