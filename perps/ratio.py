"""Gold against silver signals. The rules are frozen in docs/perps/rules/strategy-gold-silver.md.

A side of +1 is long gold and short silver, -1 the reverse, 0 flat.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

GOLD, SILVER = "KXGOLDPERP", "KXSILVERPERP"
RULES = {"R": "Ratio stretch", "G": "Published pairs rule"}
YEAR = 252  # trading days
ENTRY = 2.0  # standard deviations
FORMATION_MONTHS, TRADING_MONTHS = 12, 6
LEG = 0.5  # share of the account in each metal


def follow(gap: np.ndarray, entry: np.ndarray) -> np.ndarray:
    """Bet against a gap from the day it reaches ``entry`` until it is back at zero."""
    side, out = 0.0, np.zeros(len(gap))
    for i, (g, limit) in enumerate(zip(gap, entry, strict=True)):
        if side and g * side >= 0:  # a positive gap is held at -1
            side = 0.0
        if not side and abs(g) >= limit > 0:
            side = -float(np.sign(g))
        out[i] = side
    return out


def stretch(prices: pd.DataFrame) -> pd.Series:
    """How far the log ratio is from its past-year mean, in standard deviations."""
    ratio = np.log(prices[GOLD] / prices[SILVER])
    past = ratio.rolling(YEAR)
    return ((ratio - past.mean()) / past.std()).dropna()


def ratio_side(prices: pd.DataFrame) -> pd.Series:
    z = stretch(prices)
    return pd.Series(follow(z.to_numpy(), np.full(len(z), ENTRY)), index=z.index)


def pairs_side(prices: pd.DataFrame) -> pd.Series:
    """Average side of the six overlapping portfolios. Starts once all six are running."""
    month = prices.index.tz_localize(None).to_period("M")
    first = month[0] if prices.index[0].day <= 4 else month[0] + 1  # whole months only
    books = {}
    for begin in pd.period_range(first + FORMATION_MONTHS, month[-1], freq="M"):
        formation = prices[(month >= begin - FORMATION_MONTHS) & (month < begin)]
        trading = prices[(month >= begin) & (month < begin + TRADING_MONTHS)]
        base = formation.iloc[0]
        spread = (formation[GOLD] / base[GOLD] - formation[SILVER] / base[SILVER]).std()
        gap = trading[GOLD] / base[GOLD] - trading[SILVER] / base[SILVER]
        books[begin] = pd.Series(follow(gap.to_numpy(), np.full(len(gap), ENTRY * spread)), index=gap.index)
    if not books:
        return pd.Series(dtype=float)
    table = pd.DataFrame(books).reindex(prices.index)
    # A finished portfolio is replaced by a new one the next trading day.
    return (table.sum(axis=1) / TRADING_MONTHS)[table.notna().sum(axis=1) == TRADING_MONTHS]


def side_for(rule: str, prices: pd.DataFrame) -> pd.Series:
    return ratio_side(prices) if rule == "R" else pairs_side(prices)


def targets(side: pd.Series) -> pd.DataFrame:
    """Equal dollars in each metal. An unchanged side means no order."""
    changed = side[side.ne(side.shift())]
    return pd.DataFrame({GOLD: changed * LEG, SILVER: -changed * LEG})


def spells(side: pd.Series) -> pd.Series:
    """A number for each run of days on the same side of the market."""
    sign = np.sign(side)
    return (sign != sign.shift()).cumsum() - 1


def random_side(side: pd.Series, seed: int) -> pd.Series:
    """The same trades with a coin flip for each one's direction. Both legs flip together."""
    run = spells(side)
    flips = np.random.default_rng(seed).choice([-1.0, 1.0], run.iloc[-1] + 1)
    return side * flips[run.to_numpy()]


def trades(equity: pd.Series, side: pd.Series) -> pd.DataFrame:
    """One row per bet, both legs together: return on the account from first order to last."""
    rows, run = [], spells(side)
    for _, days in side.groupby(run):
        if not days.iloc[0]:
            continue
        start = equity.index.searchsorted(days.index[0], "right") - 1
        # The order to close fills at the next open, inside the next candle.
        after = side.index.searchsorted(days.index[-1], "right")
        closed = after < len(side)
        flips = closed and side.iloc[after] != 0
        until = side.index[after] if closed else equity.index[-1]
        end = equity.index.searchsorted(until, "right") - 1 + (closed and not flips)
        end = min(end, len(equity) - 1)
        rows.append({"decided": days.index[0].date(), "ended": equity.index[end].date(),
                     "bet": "long gold, short silver" if days.iloc[0] > 0 else "long silver, short gold",
                     "days": (equity.index[end] - equity.index[start]) / pd.Timedelta(days=1),
                     "return": equity.iloc[end] / equity.iloc[start] - 1, "still_open": not closed})
    return pd.DataFrame(rows, columns=["decided", "ended", "bet", "days", "return", "still_open"])
