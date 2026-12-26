"""Work out when a market is really trading, from its own 1-minute candles.

Kalshi keeps publishing the odd candle while a market is closed, holding whatever
orders were left in the book (bid 1.10, ask 1.33). Those are not prices anyone
could trade at, so they are flagged rather than used.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import config

OPEN_SHARE = 0.5  # a minute of the week is normally open if most weeks have it
NEIGHBOURS = 5  # of the 10 surrounding minutes, how many must have a candle


def minute_of_week(eastern: pd.DatetimeIndex) -> np.ndarray:
    return np.asarray(eastern.dayofweek * 1440 + eastern.hour * 60 + eastern.minute)


def minute_grid(starts: pd.Series) -> pd.DataFrame:
    """Every minute from first to last candle: is there one, is it normally open."""
    have = pd.DatetimeIndex(starts)
    grid = pd.date_range(have.min(), have.max(), freq="min")
    slot = minute_of_week(grid.tz_convert(config.EASTERN))
    present = pd.Series(grid.isin(have), index=grid)
    share = present.groupby(slot).mean()
    normal = share.reindex(slot).to_numpy() >= OPEN_SHARE
    return pd.DataFrame({"present": present, "normal": normal, "slot": slot}, index=grid)


def session_minutes(starts: pd.Series) -> pd.DatetimeIndex:
    """Starts of candles inside normal hours that are not isolated leftovers."""
    grid = minute_grid(starts)
    around = grid["present"].astype(int).rolling(11, center=True, min_periods=1).sum() - 1
    return grid.index[grid["present"] & grid["normal"] & (around >= NEIGHBOURS)]
