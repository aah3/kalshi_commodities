"""Charts for the volatility shock study, from tables/vol_shock_*.csv."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from perps import config

INK, SOFT, BLUE, ORANGE, AQUA, LINE = "#191919", "#666666", "#257de0", "#f47230", "#00b894", "#cccccc"
GROUPS = {"shares": ["S&P 500", "Nasdaq-100", "Russell 2000"], "oil": ["WTI", "Brent"], "metals": ["Gold", "Silver"]}
MARKETS = [m for g in GROUPS.values() for m in g]


def table(name: str) -> pd.DataFrame:
    return pd.read_csv(config.REPORT_DIR / "tables" / f"vol_shock_{name}.csv")


def grid(title: str, words: str):
    fig, axes = plt.subplots(2, 4, figsize=(13.5, 8), facecolor="white")
    fig.subplots_adjust(left=0.05, right=0.985, top=0.785, bottom=0.08, hspace=0.42, wspace=0.24)
    fig.text(0.02, 0.957, title, fontsize=16, weight="bold", color=INK)
    fig.text(0.02, 0.928, words, fontsize=10.5, color=SOFT, va="top", linespacing=1.4)
    for ax in axes.flat:
        ax.tick_params(length=0, colors=SOFT, labelsize=9)
        ax.grid(axis="y", color="#eeeeee")
        ax.set_axisbelow(True)
        for s in ax.spines.values():
            s.set_visible(False)
    return fig, axes.flat


def heading(ax, text: str) -> None:
    ax.set_title(text, loc="left", fontsize=11.5, weight="bold", color=INK, pad=8)


def paths() -> None:
    t = table("returns")
    t = t[(t["source"] == "fund") & (t["what"] == "shock")]
    fig, axes = grid("Volatility falls back within weeks. Prices mostly just resume their usual drift",
                     "Average return after a day when the price fell and its volatility index jumped, both by 1.5 standard deviations or more, to 2023.\n"
                     "Percent, above Treasury bills. Shading: 95% range. Horizontal axis: trading days after the shock.")
    for ax, m in zip(axes, MARKETS, strict=False):
        d = t[t["market"] == m]
        x = [0, *d["days"]]
        ax.fill_between(x, [0, *d["low95"]], [0, *d["high95"]], color=BLUE, alpha=0.13, lw=0)
        ax.plot(x, [0, *d["average_day"]], color=SOFT, lw=2, ls=(0, (3, 2)), label="After an average day")
        ax.plot(x, [0, *d["mean"]], color=BLUE, lw=2, label="After a shock")
        ax.axhline(0, color=LINE, lw=1, zorder=0)
        ax.set_xticks([0, 5, 21, 42, 63])
        heading(ax, f"{m}, {d['events'].max()} shocks")
    axes = list(fig.axes)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles[::-1], labels[::-1], loc="upper left", bbox_to_anchor=(0.012, 0.878), ncols=2, frameon=False, fontsize=10, labelcolor=SOFT)
    v, ax, days = table("reversion").set_index("market"), axes[7], [1, 5, 10, 21, 63]
    for (g, members), color in zip(GROUPS.items(), (BLUE, ORANGE, AQUA), strict=True):
        ax.plot([0, *days], [0, *(v.loc[members, f"jump_undone_{h}d_pct"].mean() for h in days)], color=color, lw=2,
                marker="o", ms=5, mec="white", label=g.capitalize())
    ax.set(xticks=[0, 5, 21, 42, 63], ylim=(0, 105))
    ax.legend(loc="lower right", frameon=False, fontsize=9, labelcolor=SOFT)
    heading(ax, "Volatility jump undone, %")
    fig.savefig(config.REPORT_DIR / "charts" / "study_vol_shock.png", dpi=160)


def fifths() -> None:
    t = table("fifths")
    fig, axes = grid("High volatility today is a weak guide to next month's return",
                     "Average return over the next 21 trading days, by how high the volatility index is against its own past year, to 2023.\n"
                     "Percent, above Treasury bills. 1 = lowest fifth of days, 5 = highest. Lines: 95% range.")
    axes = list(axes)
    for ax, m in zip(axes, MARKETS, strict=False):
        d = t[t["market"] == m]
        ax.vlines(d["fifth"], d["low95"], d["high95"], color=BLUE, lw=2, alpha=0.4)
        ax.plot(d["fifth"], d["mean"], "o", color=BLUE, ms=9, mec="white", mew=1.5)
        ax.axhline(0, color=LINE, lw=1, zorder=0)
        ax.set(xticks=range(1, 6), xlim=(0.5, 5.5))
        heading(ax, m)
    axes[7].set_visible(False)
    fig.savefig(config.REPORT_DIR / "charts" / "study_vol_shock_levels.png", dpi=160)


def draw() -> None:
    paths()
    fifths()
