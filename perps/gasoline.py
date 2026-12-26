"""Gasoline against crude signals. The rule is frozen in docs/perps/rules/strategy-gasoline.md."""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import fear, trend

GASOLINE, WTI, BRENT = "KXRBOBFUTURE", "KXWTIFUTURE", "KXBRENTFUTURE"
RULES = {"D": "driving season", "T": "Teetor's months", "S": "same month in past years"}
# Calendar month held: 1 = long gasoline and short crude, -1 = the reverse.
CALENDARS = {"D": {2: 1, 3: 1, 4: 1, 9: -1, 10: -1}, "T": {5: -1, 6: -1, 11: 1, 12: 1}}
TEETOR_FROM = pd.Timestamp("2009-02-27", tz="UTC")  # the first month end after it was published
PAIR_RISK = 0.20  # yearly volatility aimed for
MAX_LEG = 1.0
MIN_YEARS = 5


def closes(days: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Closes on days both legs traded, gasoline first."""
    table = pd.DataFrame({t: d.set_index("end")["close"] for t, d in days.items()}).dropna()
    return table[[GASOLINE, *(t for t in table if t != GASOLINE)]]


def pair_returns(prices: pd.DataFrame) -> pd.Series:
    """Daily return of $1 long gasoline and $1 short crude."""
    moves = prices.pct_change()
    return moves.iloc[:, 0] - moves.iloc[:, 1]


def month_ends(prices: pd.DataFrame) -> pd.DatetimeIndex:
    """Last trading day of each month. An unfinished month is left out."""
    return fear.decisions(pd.Series(1.0, index=prices.index), "monthly").index


def sides(rule: str, prices: pd.DataFrame) -> pd.Series:
    """Side for the month after each month end."""
    ends = month_ends(prices)
    ahead = ends.tz_localize(None).to_period("M") + 1
    if rule in CALENDARS:
        side = pd.Series([float(CALENDARS[rule].get(m, 0)) for m in ahead.month], index=ends)
        return side[side.index >= TEETOR_FROM] if rule == "T" else side
    growth = np.log(prices.iloc[:, 0] / prices.iloc[:, 1]).reindex(ends)
    monthly = growth.diff().to_numpy()  # the first month is partial, so it stays missing
    month = ends.month.to_numpy()
    out = []
    for i, target in enumerate(ahead.month):
        past = monthly[: i + 1][month[: i + 1] == target]
        past = past[~np.isnan(past)]
        out.append(np.sign(past.mean()) if len(past) >= MIN_YEARS else np.nan)
    return pd.Series(out, index=ends).dropna()


def targets(side: pd.Series, prices: pd.DataFrame) -> pd.DataFrame:
    """Equal and opposite dollar weights, reset at each month end."""
    vol = pair_returns(prices).rolling(trend.VOL_DAYS).std() * np.sqrt(252)
    leg = (side * (PAIR_RISK / vol).clip(upper=MAX_LEG).reindex(side.index)).dropna()
    return pd.DataFrame({prices.columns[0]: leg, prices.columns[1]: -leg})


def shifted(side: pd.Series, months: int) -> pd.Series:
    """The same sides, each held ``months`` later in the year."""
    return pd.Series(np.roll(side.to_numpy(), months), index=side.index)
