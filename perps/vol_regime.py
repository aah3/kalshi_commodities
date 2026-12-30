"""High and low volatility regimes from a volatility index. Rule: docs/perps/rules/strategy-vol-regimes.md.

A two-state Markov switching model of the index's log level (Hamilton 1989): each day belongs to a
low or a high state, each with its own average and spread, and states persist from day to day.

With ``span`` the model is of the log change over that many days instead, and the states are falling (0)
and rising (1). They share one spread, so that only the direction tells them apart: with two spreads a
very large fall can look most like the wide, rising state. Rule: docs/perps/rules/strategy-vol-direction.md.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps.regimes import _backward, _density, _forward
from perps.study_vol_shock import index_closes

WINDOW = 2000  # trading days in each fit, about eight years
STEPS, DONE = 300, 1e-4
STARTS = ((25, 75, 0.98, 0.95), (15, 60, 0.98, 0.98), (40, 90, 0.99, 0.95))  # percentiles for the averages, stay chances


def fit(x: np.ndarray, one_spread: bool = False) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Average, spread and chance of staying, (windows, 2), low state first. EM from three starts."""
    n = len(STARTS)
    many = np.repeat(np.atleast_2d(x), n, axis=0)
    start = np.tile(np.array(STARTS), (len(many) // n, 1))
    mean = np.stack([[np.percentile(row, s[0]), np.percentile(row, s[1])] for row, s in zip(many, start)])
    spread, stay = np.repeat(many.std(axis=1)[:, None], 2, axis=1) * 0.6, start[:, 2:].copy()
    before = np.full(len(many), -np.inf)
    for _ in range(STEPS):
        known, score = _forward(_density(many, mean, spread, None)[0], stay)
        if np.max(score - before) < DONE:
            break
        before = score
        smooth, counts = _backward(known, stay)
        mean = (smooth * many[..., None]).sum(1) / smooth.sum(1)
        square = (smooth * (many[..., None] - mean[:, None]) ** 2).sum(1)
        spread = np.sqrt(np.repeat(square.sum(1, keepdims=True) / many.shape[1], 2, axis=1) if one_spread else square / smooth.sum(1))
        spread = np.maximum(spread, 0.02)
        stay = np.clip(np.einsum("bii->bi", counts) / counts.sum(2), 0.5, 0.9995)
    best = score.reshape(-1, n).argmax(1) + np.arange(len(many) // n) * n
    order = np.argsort(mean[best], axis=1)
    return tuple(np.take_along_axis(a[best], order, axis=1) for a in (mean, spread, stay))


def live(level: pd.Series, window: int = WINDOW, span: int = 0) -> pd.DataFrame:
    """Chance of the high (with ``span``: rising) state at each close, from that day and earlier ones.

    Refitted on the last trading day of each year to the past ``window`` days and used in the next year.
    """
    x = np.log(level)
    if span:
        x = x.diff(span).iloc[span:]
    level, x = level.loc[x.index], x.to_numpy()
    year = level.index.year.to_numpy()
    ends = np.flatnonzero(year[1:] != year[:-1])
    ends = ends[ends >= window - 1]
    models = fit(np.stack([x[e - window + 1: e + 1] for e in ends]), span > 0)
    rows = []
    for i, end in enumerate(ends):
        until = ends[i + 1] if i + 1 < len(ends) else len(x) - 1
        mean, spread, stay = (m[i: i + 1] for m in models)
        known = _forward(_density(x[None, end - window + 1: until + 1], mean, spread, None)[0], stay)[0][0, window:, 1]
        low, high = np.exp(mean[0]) - (1 if span else 0)
        rows.append(pd.DataFrame({"level": level.to_numpy()[end + 1: until + 1], "chance": known, "low_average": low, "high_average": high}, index=level.index[end + 1: until + 1]))
    out = pd.concat(rows)
    out["high"] = (out["chance"] > 0.5).astype(int)
    return out


def regime(index: str, span: int = 0) -> pd.DataFrame:
    s = index_closes(index)
    s.index = s.index.tz_localize(None).normalize()
    return live(s[s > 0], span=span)
