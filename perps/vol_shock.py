"""Price shocks that come with a jump in expected volatility. Design: docs/perps/rules/study-vol-shock.md.

``price`` is a fund's return above Treasury bills, compounded; ``vol`` is its volatility
index in percent a year. Rows are trading days. Everything at row t is known at that close.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

YEAR, USUAL_DAYS, REALIZED_DAYS = 252, 60, 22
FALL, JUMP = -1.5, 1.5  # in standard deviations of the 60 days before
QUIET = 10  # trading days without another shock
GIVEN_BACK, WAIT = 1 / 3, 21
MIN_SHIFT = 252


def surprise(change: pd.Series) -> pd.Series:
    """A day's change in units of the 60 days before it."""
    return change / change.shift(1).rolling(USUAL_DAYS).std()


def first_only(rows: np.ndarray, quiet: int = QUIET) -> np.ndarray:
    """Drop a marked row that has another marked row, kept or not, in the ``quiet`` rows before it."""
    return rows[np.r_[True, np.diff(rows) > quiet]] if len(rows) else rows


def shocks(price: pd.Series, vol: pd.Series) -> np.ndarray:
    fell = surprise(np.log(price).diff()) <= FALL
    jumped = surprise(np.log(vol).diff()) >= JUMP
    return first_only(np.flatnonzero(fell & jumped))


def quiet_falls(price: pd.Series, vol: pd.Series) -> np.ndarray:
    """Falls of the same kind that volatility did not react to."""
    fell = surprise(np.log(price).diff()) <= FALL
    jump = surprise(np.log(vol).diff())
    return first_only(np.flatnonzero(fell & (jump < JUMP)))


def turned(vol: pd.Series, events: np.ndarray) -> np.ndarray:
    """First close, up to 21 days on, at which volatility has given back a third of its highest
    rise since the day before the shock. Shocks where that never happens are left out."""
    v, out = np.log(vol.to_numpy()), []
    for t in events:
        top = v[t]
        for i in range(t + 1, min(t + WAIT, len(v) - 1) + 1):
            top = max(top, v[i])
            if top - v[i] >= GIVEN_BACK * (top - v[t - 1]):
                out.append(i)
                break
    return np.unique(np.array(out, dtype=int))


def signals(price: pd.Series, vol: pd.Series) -> pd.DataFrame:
    realized = np.log(price).diff().rolling(REALIZED_DAYS).std() * np.sqrt(YEAR) * 100
    return pd.DataFrame({"level": np.log(vol / vol.rolling(YEAR).median()),
                         "change": np.log(vol).diff(5),
                         "premium": np.log(vol / realized)})


def ahead(price: pd.Series, h: int) -> pd.Series:
    """Return over the next h days, from this close."""
    return price.shift(-h) / price - 1


def per_risk(price: pd.Series, vol: pd.Series, h: int) -> pd.Series:
    """The same, in units of the move the volatility index expected. Keeps wild years from deciding."""
    return np.log(price.shift(-h) / price) / (vol / 100 * np.sqrt(h / YEAR))


def event_stat(y: np.ndarray, events: np.ndarray, shifts: np.ndarray) -> np.ndarray:
    """Average after events less the average day, for each shift of the event dates."""
    picked = y[(events + shifts[:, None]) % len(y)]
    return np.nanmean(picked, axis=1) - np.nanmean(y)


def rank_stat(y: np.ndarray, x: np.ndarray, shifts: np.ndarray) -> np.ndarray:
    """Rank correlation of x with y, for each shift of x against y."""
    good = np.isfinite(y)
    rx, ry = (pd.Series(v).rank().to_numpy() for v in (x, np.where(good, y, np.nan)))
    out = np.empty(len(shifts))
    for i, s in enumerate(shifts):
        a = np.roll(rx, s)
        ok = np.isfinite(a) & np.isfinite(ry)
        out[i] = np.corrcoef(a[ok], ry[ok])[0, 1]
    return out


def recovery(price: np.ndarray, rows: np.ndarray, goal: np.ndarray, longest: int) -> np.ndarray:
    """Days until the log price is up by ``goal`` from each row; inf if not within ``longest``."""
    p, out = np.log(price), []
    for t, g in zip(rows, goal, strict=True):
        if t + longest >= len(p):
            continue
        hit = np.flatnonzero(p[t + 1:t + longest + 1] - p[t] >= g)
        out.append(hit[0] + 1 if len(hit) else np.inf)
    return np.array(out)


def half_life(vol: pd.Series, h: int = 21) -> float:
    """Trading days for half of a gap to the long-run average to close, from the h-day autocorrelation."""
    v = np.log(vol.to_numpy())
    keep = np.corrcoef(v[:-h], v[h:])[0, 1]
    return h * np.log(0.5) / np.log(keep)
