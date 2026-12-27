"""Chart for the study of mean reversion by horizon, from tables/reversal.csv."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

from perps import config

INK, SOFT, BLUE, RED, GRAY = "#191919", "#666666", "#257de0", "#ec4647", "#efefef"
COLUMNS = [("m", n) for n in (1, 5, 15, 30, 60, 240, 480)] + [("d", n) for n in (1, 2, 5, 21, 63, 126, 252)]
LABELS = ["1 min", "5 min", "15 min", "30 min", "1 hour", "4 hours", "8 hours",
          "1 day", "2 days", "1 week", "1 month", "3 months", "6 months", "1 year"]
ROWS = ["WTI", "Brent", "Natural gas", "Gasoline", "Diesel", "Gold", "Silver", "Platinum", "Palladium", "Copper"]
LONG = {"WTI": "WTI, futures 2010-23", "Natural gas": "Gas, futures 2010-23"}
MINUTES = 15


def draw() -> None:
    t = pd.read_csv(config.REPORT_DIR / "tables" / "reversal.csv").set_index(["set", "market", "bars"])
    rows = [("futures", m, LONG[m]) for m in LONG] + [("kalshi", m, m) for m in ROWS]
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(12, 11.4), height_ratios=[2.1, 1], facecolor="white")
    fig.subplots_adjust(left=0.17, right=0.97, top=0.885, bottom=0.07, hspace=0.42)
    colors = LinearSegmentedColormap.from_list("d", [RED, GRAY, BLUE])
    for y, (minutes, market, _) in enumerate(rows):
        for x, (kind, h) in enumerate(COLUMNS):
            key = (minutes if kind == "m" else "daily", market, h)
            if key not in t.index or (kind == "d" and minutes == "futures") or np.isnan(t.at[key, "given_back"]):
                continue
            c = t.loc[key]
            shade = colors(0.5 + np.clip(c["z"], -5, 5) / 10)
            passed = c["observed"] == "reversal"
            left = x + (0.18 if kind == "d" else 0)
            ax.add_patch(plt.Rectangle((left + 0.03, y + 0.04), 0.94, 0.92, facecolor=shade, zorder=3 if passed else 2,
                                       edgecolor=INK if passed else "none", linewidth=2))
            ax.text(left + 0.5, y + 0.5, f"{round(100 * c['given_back']) + 0:+d}%".replace("+0%", "0%"), ha="center", va="center",
                    fontsize=9.5, color="white" if abs(c["z"]) > 3.7 else INK, weight="bold" if passed else "normal", zorder=4)
    ax.set(xlim=(0, len(COLUMNS) + 0.2), ylim=(len(rows), 0))
    ax.set_xticks([i + 0.5 + (0.18 if k == "d" else 0) for i, (k, _) in enumerate(COLUMNS)], LABELS, fontsize=9.5, color=SOFT)
    ax.set_yticks(np.arange(len(rows)) + 0.5, [r[2] for r in rows], fontsize=10, color=INK)
    ax.xaxis.tick_top()
    fig.text(0.02, 0.972, "Commodities reverse only over minutes, and only by a sliver", fontsize=16, weight="bold", color=INK)
    fig.text(0.02, 0.943, "Share of a move undone over the next stretch of the same length. Blue: reverses. Red: continues. Stronger color: harder to put down to luck.\n"
             "Black border: passes the luck test. Minutes and hours: Kalshi quotes, autumn 2026, unless marked. Days on: dated futures and metal funds, to 2023.",
             fontsize=10, color=SOFT, va="top")

    names = [m for m in ROWS if ("kalshi", m, MINUTES) in t.index]
    for y, m in enumerate(names):
        c = t.loc[("kalshi", m, MINUTES)]
        bx.plot([c["large_low95"], c["large_high95"]], [y, y], color=BLUE, lw=2, alpha=0.45, solid_capstyle="round")
        bx.plot(c["large_gross_bp"], y, "o", color=BLUE, ms=9, mec="white", mew=1.5, label="Average gain, with 95% range" if not y else None)
        bx.plot([c["large_cost_bp"]] * 2, [y - 0.32, y + 0.32], color=INK, lw=2.5, label="Round-trip cost, taker fees and spread" if not y else None)
    bx.axvline(0, color="#cccccc", lw=1, zorder=0)
    bx.set_yticks(range(len(names)), names, fontsize=10, color=INK)
    bx.set_ylim(len(names) - 0.4, -0.6)
    bx.set_xlabel("Basis points of the position", fontsize=10, color=SOFT)
    bx.grid(axis="x", color="#eeeeee")
    bx.set_axisbelow(True)
    bx.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.0), ncols=2, frameon=False, fontsize=9.5, labelcolor=SOFT)
    bx.set_title(f"Betting against large {MINUTES}-minute moves on Kalshi: at best the gain matches the cost", loc="left",
                 fontsize=12.5, weight="bold", color=INK, pad=30)
    for a in (ax, bx):
        a.tick_params(length=0, colors=SOFT)
        a.tick_params(axis="y", labelcolor=INK)
        for s in a.spines.values():
            s.set_visible(False)
    fig.savefig(config.REPORT_DIR / "charts" / "study_reversal.png", dpi=160)
