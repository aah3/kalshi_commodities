"""Does the Gaussian process forecast of WTI in Jin and Xu (2025) work? Design: docs/perps/rules/study-gpr-paper.md.

python -m perps.study_gpr paper     the paper's own test, April 2022 to April 2024
python -m perps.study_gpr later     the same recipe on April 2024 to December 2026
python -m perps.study_gpr explain   after the fact: is the April 2020 crash to blame?
python -m perps.study_gpr charts
"""

from __future__ import annotations

import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):  # one core for each fit; the fits run side by side
    os.environ.setdefault(_name, "1")

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from scipy.stats import t as student

from perps import carry, config, gpr, load
from perps.stats import count_weeks, few_weeks_range

TABLES = config.REPORT_DIR / "tables"
SEARCH = TABLES / "study_gpr_search.csv"
LAGS = 10
OTHER_LAGS = (1, 5, 15, 20)
FIRST = "2014-04-11"
WINDOWS = {"paper": ("2022-04-06", "2024-04-10"), "later": ("2024-04-11", "2026-12-24")}
CLAIMED = 2.2743  # the paper's relative RMSE, percent
CLOSE = 0.15  # points of relative RMSE that still count as the same number
SERIES = {"futures": "First futures month", "spot": "Spot, Cushing"}
# Databento repeats the 20 April price here. The exchange settled at 18.27, as Yahoo has it.
FIXED = {("2020-04-17", 118): 18.27}


def prices(name: str) -> pd.DataFrame:
    """A row per trading day: the price, and the price the day before of the very same thing."""
    if name == "spot":
        spot = pd.read_parquet(load.CLEAN / "spot" / "wti.parquet").set_index("date")["price"].dropna()
        return pd.DataFrame({"price": spot, "same_before": spot.shift(1)})
    folder = load.CLEAN / "databento"
    spans, _ = carry.contract_calendar(json.loads((folder / "symbology.json").read_text()), "CL")
    table = carry.by_contract(pd.read_parquet(folder / "settlements.parquet"), spans, "price")
    for (day, contract), price in FIXED.items():
        table.at[pd.Timestamp(day), contract] = price
    table = table.dropna(how="all")
    first = table.notna().to_numpy().argmax(1)
    row = np.arange(len(table))
    values = table.to_numpy()
    # On a roll day the first contract is a new one, so its own move is not the move of the series.
    before = np.r_[np.nan, values[row[:-1], first[1:]]]
    return pd.DataFrame({"price": values[row, first], "same_before": before}, table.index)


def rows(frame: pd.DataFrame, lags: int) -> tuple[np.ndarray, pd.DataFrame]:
    x, y = gpr.lagged(frame["price"].to_numpy(), lags)
    return x, pd.DataFrame({"actual": y, "last": x[:, 0], "same_before": frame["same_before"].to_numpy()[lags:]},
                           frame.index[lags:])


def split(name: str, window: str, lags: int = LAGS):
    """Training rows end the day before the window begins."""
    start, end = WINDOWS[window]
    frame = prices(name)[FIRST:end]
    x, y = rows(frame, lags)
    train = y.index < start
    return x[train], y[train], x[~train], y[~train]


def _score(args) -> float:
    name, window, choice = args
    x, y, _, _ = split(name, window)
    return gpr.forward_folds(x, y["actual"].to_numpy(), choice)[0]


def _forecast(args) -> np.ndarray:
    name, window, choice, lags = args
    x, y, new, _ = split(name, window, lags)
    return gpr.average(gpr.forward_folds(x, y["actual"].to_numpy(), choice)[1], new)


def relative_rmse(guess, actual) -> float:
    return float(np.sqrt(np.mean((guess - actual)**2)) / np.mean(actual) * 100)


def regression(x: np.ndarray, y: np.ndarray, new: np.ndarray) -> np.ndarray:
    weights = np.linalg.lstsq(gpr.basis(x, "linear"), y, rcond=None)[0]
    return gpr.basis(new, "linear") @ weights


def weekly_sums(columns: np.ndarray, days: pd.DatetimeIndex, draws: int = 5000, seed: int = 0) -> np.ndarray:
    weeks = np.asarray(days.to_period("W"))
    sums = pd.DataFrame(columns).groupby(weeks).sum().to_numpy()
    picks = np.random.default_rng(seed).integers(0, len(sums), (draws, len(sums)))
    return sums[picks].sum(1)


def with_range(columns: list, days: pd.DatetimeIndex, measure) -> tuple[float, float, float]:
    table = np.column_stack(columns).astype(float)
    point = float(measure(table.sum(0)))
    drawn = measure(weekly_sums(table, days).T)
    return point, *few_weeks_range(drawn, point, count_weeks(days))


def compare(guess: np.ndarray, y: pd.DataFrame) -> dict:
    """Against no change: the error removed, the Diebold-Mariano test, and the direction."""
    actual, last = y["actual"].to_numpy(), y["last"].to_numpy()
    mine, plain = (guess - actual)**2, (last - actual)**2
    better, low, high = with_range([mine, plain], y.index, lambda s: 1 - s[0] / s[1])
    gap = plain - mine
    n = len(gap)
    dm = gap.mean() / np.sqrt(gap.var() / n) * np.sqrt((n - 1) / n) if gap.std() else 0.0
    said, moved = np.sign(guess - last), np.sign(y["actual"] - y["same_before"]).to_numpy()
    known = (said != 0) & (moved != 0)
    hit, up = said[known] == moved[known], moved[known] > 0
    out = {"days": n, "relative_rmse": relative_rmse(guess, actual), "no_change_relative_rmse": relative_rmse(last, actual),
           "mae": np.abs(guess - actual).mean(), "no_change_mae": np.abs(last - actual).mean(),
           "correlation": np.corrcoef(guess, actual)[0, 1], "no_change_correlation": np.corrcoef(last, actual)[0, 1],
           "error_removed": better, "error_removed_low95": low, "error_removed_high95": high,
           "dm": dm, "dm_chance": 1 - student.cdf(dm, n - 1)}
    if known.any():
        share, a, b = with_range([hit, np.ones(len(hit))], y.index[known], lambda s: s[0] / s[1])
        out |= {"direction_right": share, "direction_low95": a, "direction_high95": b,
                "said_up": (said[known] > 0).mean(), "went_up": up.mean(), "commoner_direction": max(up.mean(), 1 - up.mean()),
                "move_correlation": np.corrcoef(guess - last, y["actual"] - y["same_before"])[0, 1]}
    return out


def verdicts(row: dict) -> dict:
    return {"same_as_paper": abs(row["relative_rmse"] - CLAIMED) <= CLOSE,
            "beats_no_change": row["error_removed_low95"] > 0 and row["dm_chance"] < 0.05,
            "direction": row["direction_low95"] > max(0.5, row["commoner_direction"])}


def search(window: str, pool) -> pd.DataFrame:
    """Average fold error of every distinct set of choices."""
    jobs = [(name, window, c) for name in SERIES for c in gpr.DISTINCT]
    found = []
    for (name, _, c), score in zip(jobs, pool.map(_score, jobs, chunksize=1), strict=True):
        found.append({"series": name, **c, "fold_rmse": score})
        print(len(found), "of", len(jobs), name, *c.values(), round(score, 4), file=sys.stderr, flush=True)
    found = pd.DataFrame(found)
    found.round(5).to_csv(SEARCH, index=False)
    return found


def study(window: str) -> None:
    with ProcessPoolExecutor() as pool:
        found = search(window, pool) if window == "paper" else pd.read_csv(SEARCH)
        table, daily, choices = [], [], {}
        for name in SERIES:
            best = found[found["series"] == name].nsmallest(1, "fold_rmse").iloc[0]
            choices[name] = {k: best[k].item() if hasattr(best[k], "item") else best[k] for k in gpr.CONFIGS[0]}
        lags = [LAGS, *OTHER_LAGS]
        done = pool.map(_forecast, [(name, window, choices[name], n) for name in SERIES for n in lags])
        for name, choice in choices.items():
            guesses = [next(done) for _ in lags]
            x, y, new, out = split(name, window)
            row = {"series": name, "forecast": "GPR", "lags": LAGS, **choice, **compare(guesses[0], out)}
            table.append(row | verdicts(row))
            table.append({"series": name, "forecast": "GPR fitted once on all training days", "lags": LAGS,
                          **compare(gpr.fit(x, y["actual"].to_numpy(), choice).predict(new), out)})
            table.append({"series": name, "forecast": "Linear regression", "lags": LAGS,
                          **compare(regression(x, y["actual"].to_numpy(), new), out)})
            for n, guess in zip(lags[1:], guesses[1:], strict=True):
                table.append({"series": name, "forecast": "GPR", "lags": n, **compare(guess, split(name, window, n)[3])})
            daily.append(out.assign(series=name, forecast=guesses[0]))
    table = pd.DataFrame(table)
    table.round(5).to_csv(TABLES / f"study_gpr_{window}.csv", index=False)
    pd.concat(daily).round(4).to_csv(TABLES / f"study_gpr_{window}_days.csv", index_label="day")
    print(table.round(4).T.to_string())


def explain() -> None:
    """After the fact: folds against no change, and the April 2020 crash taken out. Decides nothing."""
    found, table = pd.read_csv(SEARCH), []
    for name in SERIES:
        best = found[found["series"] == name].nsmallest(1, "fold_rmse").iloc[0]
        choice = {k: best[k].item() if hasattr(best[k], "item") else best[k] for k in gpr.CONFIGS[0]}
        x, y, new, out = split(name, "paper")
        edges = np.linspace(0, len(y), gpr.BLOCKS + 1).astype(int)
        blocks = [y.iloc[a:b] for a, b in zip(edges[1:-1], edges[2:], strict=True)]
        plain = float(np.mean([np.sqrt(((b["actual"] - b["last"])**2).mean()) for b in blocks]))
        crash = (y["actual"].to_numpy() < 0) | (x < 0).any(1)
        models = gpr.forward_folds(x[~crash], y["actual"].to_numpy()[~crash], choice)[1]
        table.append({"series": name, "fold_rmse": best["fold_rmse"], "no_change_fold_rmse": plain,
                      "rows_left_out": int(crash.sum()), **compare(gpr.average(models, new), out)})
    table = pd.DataFrame(table)
    table.round(5).to_csv(TABLES / "study_gpr_explain.csv", index=False)
    print(table.round(4).T.to_string())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=[*WINDOWS, "explain", "charts"])
    stage = parser.parse_args().stage
    if stage == "charts":
        from perps import gpr_charts

        gpr_charts.draw()
    elif stage == "explain":
        explain()
    else:
        study(stage)


if __name__ == "__main__":
    main()
