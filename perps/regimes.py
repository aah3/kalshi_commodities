"""Two-state Markov switching model of OVX's daily changes, using only the past.

Each day's log change comes from a calm or a stressed state, each with its own average
and spread, and the state persists from day to day (Hamilton 1989). Stressed is the state
with the wider spread. The rule is frozen in docs/perps/rules/strategy-ovx-markov.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import lgamma, pi

import numpy as np
import pandas as pd

WINDOW = 1000  # trading days in each fit, about four years
TAILS = 5.0  # degrees of freedom of the errors; None for normal errors
STEPS = 500  # most EM steps
STARTS = ((0.6, 1.6, 0.97, 0.93), (0.8, 2.5, 0.98, 0.80), (0.5, 1.2, 0.90, 0.90))  # spreads, stay chances


@dataclass
class Fit:
    """One row per window. The last axis is (calm, stressed)."""

    mean: np.ndarray
    spread: np.ndarray
    stay: np.ndarray  # chance of staying in the same state tomorrow
    score: np.ndarray  # log likelihood


def _density(x: np.ndarray, mean: np.ndarray, spread: np.ndarray, tails: float | None):
    """Log density and squared distance: (windows, days, 2)."""
    z2 = ((x[..., None] - mean[:, None]) / spread[:, None]) ** 2
    if tails is None:
        return -0.5 * (np.log(2 * pi) + z2) - np.log(spread[:, None]), z2
    constant = lgamma((tails + 1) / 2) - lgamma(tails / 2) - 0.5 * np.log(tails * pi)
    return constant - np.log(spread[:, None]) - (tails + 1) / 2 * np.log1p(z2 / tails), z2


def _matrix(stay: np.ndarray) -> np.ndarray:
    return np.stack([np.stack([stay[:, 0], 1 - stay[:, 0]], -1),
                     np.stack([1 - stay[:, 1], stay[:, 1]], -1)], 1)


def _forward(log_density: np.ndarray, stay: np.ndarray):
    """Chance of each state on each day given data up to that day, and the log likelihood."""
    moves = _matrix(stay)
    leave = 1 - stay
    prior = leave[:, ::-1] / leave.sum(axis=1, keepdims=True)  # long-run shares
    top = log_density.max(axis=2, keepdims=True)
    density = np.exp(log_density - top)
    known, score = np.empty_like(density), top[..., 0].sum(axis=1)
    for t in range(density.shape[1]):
        joint = prior * density[:, t]
        total = joint.sum(axis=1, keepdims=True)
        known[:, t] = joint / total
        score = score + np.log(total[:, 0])
        prior = np.einsum("bi,bij->bj", known[:, t], moves)
    return known, score


def _backward(known: np.ndarray, stay: np.ndarray):
    """Chance of each state given all days, and the expected count of each move."""
    moves = _matrix(stay)
    smooth = np.empty_like(known)
    smooth[:, -1] = known[:, -1]
    counts = np.zeros_like(moves)
    for t in range(known.shape[1] - 2, -1, -1):
        ahead = np.einsum("bi,bij->bj", known[:, t], moves)
        pair = known[:, t, :, None] * moves * (smooth[:, t + 1] / ahead)[:, None]
        counts += pair
        smooth[:, t] = pair.sum(axis=2)
    return smooth, counts


def fit(x: np.ndarray, tails: float | None = TAILS) -> Fit:
    """Fit every row of ``x`` by EM from three starts and keep the likeliest."""
    x = np.atleast_2d(x)
    rows, n = len(x), len(STARTS)
    many = np.repeat(x, n, axis=0)
    start = np.tile(np.array(STARTS), (rows, 1))
    # The middle half sets the scale, so one crash day does not.
    scale = np.subtract(*np.percentile(many, [75, 25], axis=1))[:, None] / 1.35
    mean = np.repeat(np.median(many, axis=1)[:, None], 2, axis=1)
    spread, stay = start[:, :2] * scale, start[:, 2:].copy()
    before = np.full(len(many), -np.inf)
    for _ in range(STEPS):
        log_density, z2 = _density(many, mean, spread, tails)
        known, score = _forward(log_density, stay)
        if np.max(score - before) < 1e-5:
            break
        before = score
        smooth, counts = _backward(known, stay)
        weight = smooth if tails is None else smooth * (tails + 1) / (tails + z2)
        mean = (weight * many[..., None]).sum(1) / weight.sum(1)
        spread = np.sqrt((weight * (many[..., None] - mean[:, None]) ** 2).sum(1) / smooth.sum(1))
        spread = np.maximum(spread, 0.05 * scale)
        stay = np.clip(np.einsum("bii->bi", counts) / counts.sum(2), 0.01, 0.999)
    best = score.reshape(rows, n).argmax(1) + np.arange(rows) * n
    order = np.argsort(spread[best], axis=1)
    pick = lambda a: np.take_along_axis(a[best], order, axis=1)  # noqa: E731
    return Fit(pick(mean), pick(spread), pick(stay), score[best])


def filtered(x: np.ndarray, model: Fit, tails: float | None = TAILS) -> np.ndarray:
    """Chance of stress each day, from that day and earlier ones only."""
    x = np.atleast_2d(x)
    return _forward(_density(x, model.mean, model.spread, tails)[0], model.stay)[0][..., 1]


def smoothed(changes: pd.Series, tails: float | None = TAILS) -> pd.Series:
    """Chance of stress judged with the whole history. Looks ahead: for description only."""
    x = changes.to_numpy()[None]
    model = fit(x, tails)
    known, _ = _forward(_density(x, model.mean, model.spread, tails)[0], model.stay)
    return pd.Series(_backward(known, model.stay)[0][0, :, 1], index=changes.index)


def live(changes: pd.Series, window: int = WINDOW, tails: float | None = TAILS) -> pd.DataFrame:
    """Chance of stress as it could have been known at each close.

    Refitted on the last trading day of each month to the past ``window`` days, then used
    for the following month. Columns: known (today) and ahead (tomorrow), with the fit.
    """
    x = changes.to_numpy()
    month = changes.index.tz_localize(None).to_period("M")
    ends = np.flatnonzero(month[1:] != month[:-1])  # the newest month is unfinished
    ends = ends[ends >= window - 1]
    if not len(ends):
        return pd.DataFrame(columns=["known", "ahead"], dtype=float)
    models = fit(np.stack([x[e - window + 1: e + 1] for e in ends]), tails)
    rows = []
    for i, end in enumerate(ends):
        until = ends[i + 1] if i + 1 < len(ends) else len(x) - 1
        one = Fit(*(np.asarray(v)[i: i + 1] for v in (models.mean, models.spread, models.stay, models.score)))
        known = filtered(x[end - window + 1: until + 1], one, tails)[0][window:]
        stay = one.stay[0]
        rows.append(pd.DataFrame({
            "known": known, "ahead": known * stay[1] + (1 - known) * (1 - stay[0]),
            "calm_mean": one.mean[0, 0], "stress_mean": one.mean[0, 1], "calm_spread": one.spread[0, 0],
            "stress_spread": one.spread[0, 1], "calm_stay": stay[0], "stress_stay": stay[1],
        }, index=changes.index[end + 1: until + 1]))
    return pd.concat(rows)
