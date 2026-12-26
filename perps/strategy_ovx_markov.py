"""OVX regimes from a Markov switching model. Stages: regimes, compare. See docs/perps/rules/strategy-ovx-markov.md."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import config, fear, load, regimes, tearsheet, trend
from perps.stats import _week_draws, count_weeks, few_weeks_range
from perps.strategy1 import CHECK_FROM

MODELS = {"lasting": regimes.TAILS, "spikes": None}  # fat-tailed errors, normal errors
TREND_DAYS = 21
STORE = load.CLEAN / "regimes"
TABLES = config.REPORT_DIR / "tables"
DRAWS = 5000


def changes() -> pd.Series:
    """OVX's daily log changes, percent."""
    return np.log(fear.ovx()).diff().dropna() * 100


def build_regimes(name: str) -> None:
    table = regimes.live(changes(), tails=MODELS[name])
    STORE.mkdir(parents=True, exist_ok=True)
    table.to_parquet(STORE / f"{name}.parquet")


def chance(name: str, end: pd.Timestamp) -> pd.Series:
    """Tomorrow's chance of stress, as known at each close before ``end``."""
    ahead = pd.read_parquet(STORE / f"{name}.parquet")["ahead"]
    return ahead[ahead.index < end]


def next_moves(tickers: list[str], end: pd.Timestamp) -> pd.DataFrame:
    """What each close could still earn: next open to the open after, at equal risk, before costs.

    held: long the group. followed: long or short by the sign of the past month.
    """
    held, followed = {}, {}
    for t in tickers:
        frame = trend.days_for(t)
        frame = frame[frame["end"] < end].set_index("end")
        size = trend.RISK / trend.yearly_vol(frame["close"], trend.VOL_DAYS)
        move = (frame["open"].shift(-2) / frame["open"].shift(-1) - 1) * size
        held[t] = move
        followed[t] = move * np.sign(frame["close"] / frame["close"].shift(TREND_DAYS) - 1)
    return pd.DataFrame({"held": pd.DataFrame(held).mean(axis=1), "followed": pd.DataFrame(followed).mean(axis=1)})


def contrast(values: pd.Series, stress: pd.Series) -> dict:
    """Average in each regime and the gap between them, in bp a day, with 95% ranges by week."""
    v = values.dropna() * 1e4
    s = stress.reindex(v.index).dropna().astype(bool)
    v = v[s.index]
    y, on = v.to_numpy(), s.to_numpy().astype(float)
    off = 1 - on
    sums = _week_draws(v.index, np.column_stack([y * off, off, y**2 * off, y * on, on, y**2 * on]), DRAWS, 0)
    whole = np.array([[(y * off).sum(), off.sum(), (y**2 * off).sum(), (y * on).sum(), on.sum(), (y**2 * on).sum()]])

    def shapes(a):
        calm, wild = a[:, 0] / a[:, 1], a[:, 3] / a[:, 4]
        ratio = np.sqrt((a[:, 5] / a[:, 4] - wild**2) / (a[:, 2] / a[:, 1] - calm**2))
        return {"calm": calm, "stress": wild, "gap": wild - calm, "risk_ratio": ratio}

    out = {"days": len(v), "stress_days_pct": on.mean() * 100}
    point, drawn, weeks = shapes(whole), shapes(sums), count_weeks(v.index)
    for key, value in point.items():
        low, high = few_weeks_range(drawn[key], value[0], weeks)
        out |= {key: value[0], f"{key}_low95": low, f"{key}_high95": high}
    error = np.nanstd(drawn["gap"])
    out["gap_t"] = point["gap"][0] / error
    # The smallest true gap this much data would find four times in five.
    out["gap_needed"] = 2.8 * error
    return out


def compare() -> pd.DataFrame:
    """Do the regimes differ? Data before 2024 only."""
    rows = []
    past = changes()
    past = past[past.index < CHECK_FROM]
    for name, tails in MODELS.items():
        ahead = chance(name, CHECK_FROM)
        hindsight = regimes.smoothed(past, tails).reindex(ahead.index)
        names = {**fear.GROUPS, **{config.FUNDS[t]: [t] for t in fear.GROUPS["energy"]}}
        for group, tickers in names.items():
            moves = next_moves(tickers, CHECK_FROM)
            same_day = _same_day(tickers)
            for measure, values, stress in (
                ("held", moves["held"], ahead > 0.5), ("followed", moves["followed"], ahead > 0.5),
                ("hindsight", same_day, hindsight > 0.5)):
                rows.append({"model": name, "group": group, "measure": measure,
                             "decides": measure != "hindsight" and group in fear.GROUPS, **contrast(values, stress)})
    table = pd.DataFrame(rows)
    table["passes_gate"] = table["decides"] & (table["gap_low95"] * table["gap_high95"] > 0)
    return table


def _same_day(tickers: list[str]) -> pd.Series:
    """Close-to-close move of the same day, at equal risk. Not tradable: for description."""
    out = {}
    for t in tickers:
        close = trend.days_for(t).set_index("end")["close"]
        close = close[close.index < CHECK_FROM]
        size = (trend.RISK / trend.yearly_vol(close, trend.VOL_DAYS)).shift(1)
        out[t] = close.pct_change() * size
    return pd.DataFrame(out).mean(axis=1)


def regime_chart() -> None:
    """OVX with the stress chance, and what oil earned in each regime, before 2024."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    blue, orange, _ = tearsheet.SERIES
    index = fear.ovx()
    titles = {"lasting": "Lasting regimes (fat-tailed errors)", "spikes": "Spikes (normal errors)"}
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9, "text.color": tearsheet.INK,
                         "xtick.color": tearsheet.QUIET, "ytick.color": tearsheet.QUIET}):
        figure, axes = plt.subplots(2, 2, figsize=(13, 7), facecolor=tearsheet.SURFACE, sharex=True)
        for row, name in zip(axes, MODELS, strict=True):
            ahead = chance(name, CHECK_FROM)
            on = ahead > 0.5
            level = index.reindex(ahead.index)
            row[0].plot(level.index, level, color=tearsheet.INK, lw=0.9)
            row[0].set_yscale("log")
            row[0].set_yticks([20, 40, 80, 160, 320])
            row[0].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}"))
            row[0].minorticks_off()
            row[0].fill_between(level.index, 0, 1, where=on, transform=row[0].get_xaxis_transform(),
                                color=orange, alpha=0.25, lw=0, step="post")
            row[0].set_title(f"{titles[name]}: OVX, shaded when stress is likelier than not", loc="left",
                             fontsize=10, weight="bold")
            held = next_moves(fear.GROUPS["oil"], CHECK_FROM)["held"].reindex(ahead.index).fillna(0)
            for keep, color, word in ((~on, blue, "calm days"), (on, orange, "stressed days")):
                total = held.where(keep, 0).cumsum()
                row[1].plot(total.index, total, color=color, lw=1.6)
                row[1].annotate(f"{word} {total.iloc[-1]:+.0%}", (total.index[-1], total.iloc[-1]), xytext=(5, 0),
                                textcoords="offset points", va="center", color=color, weight="bold")
            row[1].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0%}"))
            row[1].axhline(0, color="#b0b0b0", lw=1, zorder=0)
            row[1].set_title("Holding oil next day, summed by regime, before costs", loc="left", fontsize=10,
                             weight="bold")
        for ax in axes.flat:
            ax.grid(axis="y", color=tearsheet.GRID, lw=0.8)
            ax.set_axisbelow(True)
            ax.spines[:].set_visible(False)
            ax.tick_params(length=0)
        figure.tight_layout(w_pad=3)
        figure.subplots_adjust(right=0.89)
        figure.savefig(tearsheet.CHARTS / "strategy_ovx_markov_regimes.png", dpi=130, metadata={"Software": None})
        plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["regimes", "compare"])
    if parser.parse_args().stage == "regimes":
        with ProcessPoolExecutor() as pool:
            list(pool.map(build_regimes, MODELS))
        return
    table = compare()
    table.round(3).to_csv(TABLES / "strategy_ovx_markov_compare.csv", index=False)
    regime_chart()
    print(table.round(2).to_string())


if __name__ == "__main__":
    main()
