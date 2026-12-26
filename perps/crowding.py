"""Signals against crowded crypto. The rules are frozen in docs/perps/rules/strategy-crowding.md.

A side of +1 is long, -1 short, 0 flat. Times are Binance's funding times.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps.ratio import follow, spells

MARKETS = ("KXBTCPERP", "KXETHPERP")
RULES = {"D": "Day after an extreme", "W": "Week of crowding"}
HIGH, LOW = 0.90, 0.10
DAY_WINDOW, DAY_MIN = pd.Timedelta(days=180), 300
HOLD = pd.Timedelta(hours=24)
WEEK_RATES = 21  # 7 days of 8-hour funding
WEEK_WINDOW = pd.Timedelta(days=365)
LEG = 0.5  # share of the account in each coin
DELAY = pd.Timedelta(hours=1)


def rank(values: pd.Series, window: pd.Timedelta, least: int) -> pd.Series:
    """Share of the earlier values in the window that are lower, ties counted as half."""
    x, times = values.to_numpy(), values.index
    first = times.searchsorted(times - window, side="left")
    out = np.full(len(x), np.nan)
    for i, a in enumerate(first):
        if i - a >= least:
            past = x[a:i]
            out[i] = ((past < x[i]).sum() + (past == x[i]).sum() / 2) / (i - a)
    return pd.Series(out, index=times)


def day_side(rate: pd.Series) -> pd.Series:
    """Against the last extreme for 24 hours."""
    r = rank(rate, DAY_WINDOW, DAY_MIN).dropna()
    extreme = pd.Series(np.where(r >= HIGH, -1.0, np.where(r <= LOW, 1.0, np.nan)), index=r.index)
    last = extreme.ffill()
    since = pd.Series(r.index.where(extreme.notna()), index=r.index).ffill()
    fresh = (r.index.to_series() - since) < HOLD
    return last.where(fresh, 0.0)


def week_side(rate: pd.Series) -> pd.Series:
    """Against a crowded week until it is back to normal."""
    week = rate.rolling(WEEK_RATES).mean().round(12).dropna()
    # A full year of averages, less the first week needed to make one.
    r = rank(week, WEEK_WINDOW, int(WEEK_WINDOW / pd.Timedelta(hours=8)) - 5).dropna()
    gap = (r - 0.5).round(9).to_numpy()
    return pd.Series(follow(gap, np.full(len(gap), round(HIGH - 0.5, 9))), index=r.index)


def sides(rule: str, rates: dict[str, pd.Series]) -> pd.DataFrame:
    """One column a coin, from the first time every coin has a signal."""
    make = {"D": day_side, "W": week_side}[rule]
    return pd.DataFrame({t: make(r) for t, r in rates.items()}).dropna()


def random_sides(side: pd.DataFrame, seed: int) -> pd.DataFrame:
    """The same trades with a coin flip for each one's direction."""
    rng = np.random.default_rng(seed)
    out = side.copy()
    for t in side:
        run = spells(side[t]).to_numpy()
        out[t] = side[t] * rng.choice([-1.0, 1.0], run[-1] + 1)[run]
    return out


def targets(side: pd.DataFrame, delay: pd.Timedelta = DELAY) -> pd.DataFrame:
    """Orders only where a side changes. A missing value leaves that coin alone."""
    out = (side * LEG).where(side.ne(side.shift())).dropna(how="all")
    return out.set_axis(out.index + delay)
