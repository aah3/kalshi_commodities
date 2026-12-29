"""How a news index relates to prices: regressions, corrections for many tries, forecasts, shocks. Knows no factor by name."""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests

PERIODS = {"build": (None, "2023-12-31"), "check": ("2024-01-01", "2025-12-31"), "final": ("2026-01-01", None)}
FREQUENCIES = {"daily": None, "weekly": "W-FRI", "monthly": "M"}
HAC_LAGS = {"daily": 5, "weekly": 4, "monthly": 3}
LAGS = {"daily": (1, 2, 3), "weekly": (1, 2), "monthly": (1,)}
CONTROLS = ["shares", "dollar", "rates", "vix"]
FEWEST = {"daily": 120, "weekly": 40, "monthly": 11}  # observations needed for a regression
FALSE_SHARE = 0.05  # Benjamini-Hochberg: share of claimed links allowed to be false
BETA_WINDOW, BETA_SHORTEST = 250, 120
FORECAST_START = 500  # sessions of history before the first forecast


def change(level: pd.Series) -> pd.Series:
    """One session's change. Missing when either day is."""
    return level.diff()


def by_frequency(frame: pd.DataFrame, frequency: str, whole: float = 0.6) -> pd.DataFrame:
    """Sums of daily returns or changes over weeks or months. A period with too many days missing is missing."""
    rule = FREQUENCIES[frequency]
    if rule is None:
        return frame
    groups = frame.groupby(frame.index.to_period(rule))
    size = groups.size()
    out = groups.sum(min_count=1).where(groups.count().ge(whole * size, axis=0))
    out.index = out.index.to_timestamp(how="end").normalize()
    return out


def fit(y: pd.Series, x: pd.DataFrame, lags: int):
    use = pd.concat([y.rename("y"), x], axis=1).dropna()
    model = sm.OLS(use["y"], sm.add_constant(use.drop(columns="y")))
    return model.fit(cov_type="HAC", cov_kwds={"maxlags": lags, "use_correction": True}, use_t=True), use


def link(returns: pd.Series, move: pd.Series, others: pd.DataFrame, frequency: str, lag: int) -> dict | None:
    """Effect on a return, in basis points, of a one standard deviation move in the index ``lag`` periods earlier.

    lag 0: the same period, with other markets' moves held fixed. It explains; it cannot be traded.
    lag 1 or more: a forecast. The return just before and the index moves in between are held fixed, so a link at
    lag 2 is what it adds to lag 1.
    """
    x = move.shift(lag).rename("index").to_frame()
    if lag == 0:
        x = x.join(others)
    else:
        x = x.assign(before=returns.shift(1), **{f"between_{k}": move.shift(k) for k in range(1, lag)})
    use = pd.concat([returns, x], axis=1).dropna()
    if len(use) < FEWEST[frequency] or use["index"].std() == 0:
        return None
    size = use["index"].std()
    result, use = fit(returns, x.assign(index=x["index"] / size), HAC_LAGS[frequency])
    low, high = result.conf_int().loc["index"]
    rest = sm.OLS(use["y"], sm.add_constant(use.drop(columns=["y", "index"]))).fit().ssr
    return {"n": len(use), "effect_bp": 1e4 * result.params["index"], "low95_bp": 1e4 * low, "high95_bp": 1e4 * high,
            "t": result.tvalues["index"], "p": result.pvalues["index"], "extra_r2": 1 - result.ssr / rest}


def links(returns: pd.DataFrame, level: pd.Series, controls: pd.DataFrame, period: str, only: pd.DataFrame | None = None,
          frequencies=tuple(FREQUENCIES), lags=None, held=CONTROLS) -> pd.DataFrame:
    """Every instrument, frequency and lag in one period. ``only`` keeps the combinations listed in it."""
    first, last = PERIODS[period]
    move = change(level).rename("index").to_frame()
    rows = []
    for f in frequencies:
        # Cut first, then sum, so that no week or month mixes two periods.
        r, m, c = (by_frequency(t[first:last], f) for t in (returns, move, controls[list(held)]))
        for lag in (0, *LAGS[f]) if lags is None else [k for k in lags if k == 0 or k in LAGS[f]]:
            for name in returns:
                if only is not None and not ((only["instrument"] == name) & (only["frequency"] == f) & (only["lag"] == lag)).any():
                    continue
                got = link(r[name], m["index"], c, f, lag)
                if got:
                    rows.append({"period": period, "instrument": name, "frequency": f, "lag": lag, **got})
    return pd.DataFrame(rows)


def correct(table: pd.DataFrame) -> pd.DataFrame:
    """Benjamini-Hochberg within two families: explaining the same period, and forecasting."""
    out = table.copy()
    out["family"] = np.where(out["lag"] == 0, "same period", "forecast")
    for _, rows in out.groupby("family"):
        keep, adjusted, *_ = multipletests(rows["p"], alpha=FALSE_SHARE, method="fdr_bh")
        out.loc[rows.index, "p_adjusted"], out.loc[rows.index, "kept"] = adjusted, keep
    out["kept"] = out["kept"].astype(bool)
    return out


def tally(corrected: pd.DataFrame) -> pd.DataFrame:
    """Hits against the number chance alone would give."""
    g = corrected.groupby("family")
    return pd.DataFrame({"tests": g.size(), "p_below_5pct": g["p"].agg(lambda p: (p < 0.05).sum()),
                         "expected_by_chance": g.size() * 0.05, "kept_after_correction": g["kept"].sum()}).reset_index()


def rolling_effect(returns: pd.Series, move: pd.Series, others: pd.DataFrame, window: int = BETA_WINDOW,
                   shortest: int = BETA_SHORTEST, every: int = 5) -> pd.Series:
    """Slope on the index from the last ``window`` sessions, today's included. Per unit of index."""
    table = pd.concat([returns.rename("y"), move.rename("index"), others], axis=1)
    values = np.column_stack([np.ones(len(table)), table[["index", *others.columns]].to_numpy()])
    y = table["y"].to_numpy()
    good = np.isfinite(values).all(1) & np.isfinite(y)
    out = {}
    for end in range(shortest, len(table) + 1, every):
        rows = slice(max(end - window, 0), end)
        use = good[rows]
        if use.sum() >= shortest:
            out[table.index[end - 1]] = np.linalg.lstsq(values[rows][use], y[rows][use], rcond=None)[0][1]
    return pd.Series(out, dtype=float)


def forecasts(returns: pd.Series, move: pd.Series, start: int = FORECAST_START) -> pd.DataFrame:
    """Walk forward: each period's forecast comes from a line fitted to all earlier periods. ``usual`` is the plain average."""
    use = pd.concat([returns.rename("y"), move.shift(1).rename("x")], axis=1).dropna()
    n = np.arange(len(use))
    s = pd.DataFrame({"x": use["x"], "y": use["y"], "xx": use["x"]**2, "xy": use["x"] * use["y"]}).cumsum().shift(1)
    slope = (s["xy"] - s["x"] * s["y"] / n) / (s["xx"] - s["x"]**2 / n)
    usual = s["y"] / n
    out = pd.DataFrame({"y": use["y"], "usual": usual, "forecast": usual + slope * (use["x"] - s["x"] / n)})
    return out.iloc[start:]


def forecast_skill(table: pd.DataFrame) -> dict:
    """Out-of-sample R-squared against the plain average, and the Clark-West t value (above 1.64 is skill at 5%)."""
    plain, model = (table["y"] - table["usual"])**2, (table["y"] - table["forecast"])**2
    gain = plain - model + (table["usual"] - table["forecast"])**2
    return {"n": len(table), "oos_r2": 1 - model.sum() / plain.sum(), "clark_west_t": gain.mean() / gain.std() * np.sqrt(len(gain)),
            "right_direction": (np.sign(table["forecast"]) == np.sign(table["y"])).mean()}


def shocks(level: pd.Series, above: float = 2.0, quiet: int = 20) -> pd.DatetimeIndex:
    """Sessions when the index passes ``above`` after at least ``quiet`` sessions below it."""
    high = level > above
    recent = high.shift(1, fill_value=False).rolling(quiet, min_periods=1).max().astype(bool)
    return level.index[high & ~recent]


def around(returns: pd.DataFrame, days: pd.DatetimeIndex, before: int = 5, after: int = 20) -> pd.DataFrame:
    """Average return path around the given sessions, less each instrument's usual drift. Day 0 is the shock's session."""
    spare = returns - returns.mean()
    spots = [i for i in returns.index.get_indexer(days) if i >= before and i + after < len(returns)]
    paths = np.stack([spare.iloc[i - before:i + after + 1].fillna(0).to_numpy() for i in spots])
    return pd.DataFrame(paths.mean(0), index=range(-before, after + 1), columns=returns.columns), len(spots)


def shock_table(returns: pd.DataFrame, days: pd.DatetimeIndex, spans=((0, 0), (1, 5), (1, 20)), draws: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Average move over each span after a shock, against the same number of sessions picked at random."""
    spare = (returns - returns.mean()).fillna(0)
    total = np.vstack([np.zeros(spare.shape[1]), spare.cumsum().to_numpy()])
    longest = max(b for _, b in spans)
    spots = np.array([i for i in returns.index.get_indexer(days) if 0 <= i < len(returns) - longest])
    picks = np.random.default_rng(seed).integers(0, len(returns) - longest, (draws, len(spots)))
    rows = []
    for a, b in spans:
        def moved(i, a=a, b=b):
            return total[i + b + 1] - total[i + a]
        real, chance = moved(spots).mean(0), moved(picks).mean(1)
        for k, name in enumerate(returns):
            rows.append({"instrument": name, "from": a, "to": b, "shocks": len(spots), "average_bp": 1e4 * real[k],
                         "up": (moved(spots)[:, k] > 0).mean(), "p": (np.abs(chance[:, k]) >= abs(real[k])).mean()})
    return pd.DataFrame(rows)
