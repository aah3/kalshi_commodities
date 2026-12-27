"""Do moves reverse, and over what horizon? Design: docs/perps/rules/study-reversal.md.

A ``Series`` holds log prices on a regular grid of bars. Bars with no usable price are
absent, so a window that starts or ends on one is dropped, never filled.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import stats

CUT = 5.0  # trailing standard deviations
LARGE = 2.0
MIN_STRETCHES = 8


@dataclass
class Series:
    name: str
    group: str
    slot: np.ndarray  # grid position of each price; windows are counted in these
    time: np.ndarray  # datetime64 of each price, for the random flips and for blocks
    price: np.ndarray
    half_life: int  # bars, for trailing volatility
    round_trip: np.ndarray | float = 0.0  # cost in bp of going in and out at each price
    fresh: np.ndarray | None = None  # True where a price must not be linked to the one before

    def steps(self) -> np.ndarray:
        """Log return into each bar, zero at the first and where contracts change."""
        r = np.diff(np.log(self.price), prepend=np.log(self.price[0]))
        return r if self.fresh is None else np.where(self.fresh, 0.0, r)

    def scaled(self) -> np.ndarray:
        """Returns in units of volatility known before each bar. A gap counts as up to 60 bars."""
        elapsed = np.sqrt(np.clip(np.diff(self.slot, prepend=self.slot[0] - 1), 1, 60))
        r = self.steps() / elapsed
        square = pd.Series(r**2)
        if self.fresh is not None:
            square[self.fresh] = np.nan
        known = np.sqrt(square.ewm(halflife=self.half_life, min_periods=self.half_life).mean().shift(1).to_numpy())
        out = np.divide(r * elapsed, known, out=np.zeros_like(r), where=known > 0)
        return np.clip(out, -CUT, CUT)


def on_grid(series: Series, values: np.ndarray) -> np.ndarray:
    """Spread values (..., bars) over the grid, NaN where there is no price."""
    first = series.slot[0]
    out = np.full((*values.shape[:-1], series.slot[-1] - first + 1), np.nan, dtype=np.float32)
    out[..., series.slot - first] = values
    return out


def given_back(path: np.ndarray, h: int, skip: int = 0) -> np.ndarray:
    """Minus the correlation of the past h bars' move with the next h bars', for paths (..., grid)."""
    n = path.shape[-1] - 2 * h - skip
    if n < 3:
        return np.full(path.shape[:-1], np.nan)
    past = path[..., h:h + n] - path[..., :n]
    ahead = path[..., 2 * h + skip:2 * h + skip + n] - path[..., h + skip:h + skip + n]
    # Every draw has gaps in the same places.
    good = np.isfinite((past + ahead).reshape(-1, n)[0]).nonzero()[0]
    if len(good) < 3:
        return np.full(path.shape[:-1], np.nan)
    if len(good) < n:
        past, ahead = past[..., good], ahead[..., good]
    past, ahead = past - past.mean(-1, keepdims=True), ahead - ahead.mean(-1, keepdims=True)
    top = np.einsum("...i,...i->...", past, ahead)
    return -top / np.sqrt(np.einsum("...i,...i->...", past, past) * np.einsum("...i,...i->...", ahead, ahead))


def enough(series: Series, h: int) -> bool:
    return (series.slot[-1] - series.slot[0]) // h >= MIN_STRETCHES


def measure(series: Series, horizons: list[int], signs: np.ndarray | None = None, skip: int = 0) -> np.ndarray:
    """Share given back: (horizons,), or (draws, horizons) with random ``signs`` (draws, bars)."""
    r = series.scaled()
    r = r - r.mean()
    steps = r if signs is None else r * signs
    path = on_grid(series, np.cumsum(steps, axis=-1))
    out = [given_back(path, h, skip) if enough(series, h) else np.full(path.shape[:-1], np.nan) for h in horizons]
    return np.stack(out, axis=-1)


def flips(calendar: np.ndarray, seeds: range) -> np.ndarray:
    """One random sign a moment and draw. The same seed gives every market the same signs."""
    return np.stack([np.random.default_rng(s).integers(0, 2, len(calendar), dtype=np.int8) * 2 - 1 for s in seeds])


def chances(found: np.ndarray, null: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """z score of each cell, its own two-sided chance, and the chance of any cell that extreme.

    found: (cells,). null: (draws, cells). Cells never measured are NaN.
    """
    with np.errstate(invalid="ignore"):
        middle, spread = np.nanmean(null, 0), np.nanstd(null, 0)
        z, draws = (found - middle) / spread, np.abs((null - middle) / spread)
    top = np.nanmax(draws, axis=1)
    alone = (1 + (draws >= np.abs(z)).sum(0)) / (len(null) + 1)
    joint = (1 + (top[:, None] >= np.abs(z)).sum(0)) / (len(null) + 1)
    blank = np.isnan(found)
    return z, np.where(blank, np.nan, alone), np.where(blank, np.nan, joint)


def bets(series: Series, h: int, lag: int, large: bool = False) -> pd.DataFrame:
    """Every bet against the past h bars, held for the next h: gain and cost in bp."""
    raw = on_grid(series, np.arange(len(series.price), dtype=float))
    n = len(raw) - 2 * h - lag
    if n < 1:
        return pd.DataFrame(columns=["time", "gross", "cost"])
    at = np.stack([raw[:n], raw[h:h + n], raw[h + lag:h + lag + n], raw[2 * h + lag:2 * h + lag + n]])
    at = at[:, np.isfinite(at).all(axis=0)].astype(int)
    size = np.cumsum(series.scaled())
    move = size[at[1]] - size[at[0]]
    keep = np.abs(move) > (LARGE * np.sqrt(h) if large else 0)
    at, move = at[:, keep], move[keep]
    level = np.cumsum(series.steps())
    gross = -np.sign(move) * np.expm1(level[at[3]] - level[at[2]]) * 1e4
    trip = np.broadcast_to(series.round_trip, series.price.shape)
    return pd.DataFrame({"time": series.time[at[1]], "slot": series.slot[at[1]], "gross": gross,
                         "cost": (trip[at[2]] + trip[at[3]]) / 2})


def mean_range(values: np.ndarray, block: np.ndarray) -> tuple[float, float, float]:
    """Mean with a 95% range that treats each block of time as one observation."""
    if not len(values):
        return np.nan, np.nan, np.nan
    mean = values.mean()
    totals = pd.Series(values - mean).groupby(np.asarray(block)).sum().to_numpy()
    if len(totals) < stats.MIN_WEEKS:
        return mean, np.nan, np.nan
    half = 1.96 * np.sqrt((totals**2).sum()) / len(values) * stats.few_weeks_factor(len(totals))
    return mean, mean - half, mean + half
