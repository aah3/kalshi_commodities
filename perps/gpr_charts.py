"""Chart for the replication of the Gaussian process WTI paper, from tables/study_gpr_*.csv."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from perps import config

INK, SOFT, BLUE, ORANGE = "#191919", "#666666", "#257de0", "#f47230"
CLAIMED = 2.2743
ROWS = [("paper", "spot", "Spot\nApr 2022 to Apr 2024"), ("paper", "futures", "Futures\nApr 2022 to Apr 2024"),
        ("later", "spot", "Spot\nApr 2024 to Dec 2026"), ("later", "futures", "Futures\nApr 2024 to Dec 2026")]


def draw(headline: str = "The paper's recipe never beats repeating yesterday's price") -> None:
    tables = {w: pd.read_csv(config.REPORT_DIR / "tables" / f"study_gpr_{w}.csv") for w in ("paper", "later")}
    rows = [tables[w][(tables[w]["series"] == s) & (tables[w]["forecast"] == "GPR") & (tables[w]["lags"] == 10)].iloc[0]
            for w, s, _ in ROWS]
    fig, axes = plt.subplots(1, 3, figsize=(13, 5), sharey=True, facecolor="white")
    fig.subplots_adjust(left=0.13, right=0.98, top=0.7, bottom=0.12, wspace=0.12)
    errors, removed, direction = axes
    for y, r in enumerate(rows):
        for key, dy, color, name in (("no_change_relative_rmse", -0.14, ORANGE, "Same as yesterday"),
                                     ("relative_rmse", 0.14, BLUE, "Paper's recipe, rebuilt")):
            errors.plot(r[key], y + dy, "o", ms=9, color=color, label=None if y else name)
            errors.annotate(f"{r[key]:.2f}%", (r[key], y + dy), xytext=(9, 0), textcoords="offset points", va="center",
                            fontsize=9, color=INK)
        for ax, point, ends in ((removed, "error_removed", "error_removed"), (direction, "direction_right", "direction")):
            ax.plot([100 * r[f"{ends}_low95"], 100 * r[f"{ends}_high95"]], [y, y], color=BLUE, lw=2, alpha=0.45,
                    solid_capstyle="round")
            ax.plot(100 * r[point], y, "o", ms=9, color=BLUE)
            ax.annotate(f"{100 * r[point]:.1f}%", (100 * r[point], y), xytext=(0, 9), textcoords="offset points",
                        ha="center", fontsize=9, color=INK)
    low, high = errors.get_xlim()
    errors.set_xlim(min(low, CLAIMED) - 0.05, high + 0.2 * (high - low))
    errors.plot([CLAIMED] * 2, [-0.45, 1.45], color=INK, lw=1.5, ls=(0, (4, 3)), label="Paper's claim, 2.27%")
    removed.axvline(0, color=INK, lw=1)
    direction.axvline(50, color=INK, lw=1)
    errors.set_yticks(range(4), [r[2] for r in ROWS], fontsize=10)
    errors.set_ylim(3.6, -0.6)
    titles = (("Size of the error", "relative RMSE, lower is better"),
              ("Squared error removed", "against same as yesterday, above 0 is better"),
              ("Days with the right direction", "50% is a coin flip"))
    for ax, (title, note) in zip(axes, titles, strict=True):
        ax.text(0, 1.1, title, transform=ax.transAxes, fontsize=11, weight="bold", color=INK)
        ax.text(0, 1.03, note, transform=ax.transAxes, fontsize=9, color=SOFT)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, labelcolor=SOFT)
        ax.grid(axis="x", color="#e6e6e6", lw=0.8)
        ax.set_axisbelow(True)
        ax.xaxis.set_major_formatter(lambda v, _: f"{v:g}%")
    errors.tick_params(axis="y", labelcolor=INK)
    fig.legend(*errors.get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.012, 0.93), ncols=3, frameon=False, fontsize=9.5)
    fig.text(0.02, 0.945, headline, fontsize=15, weight="bold", color=INK)
    fig.text(0.98, 0.02, "Lines are 95% ranges, from drawing whole weeks.", fontsize=9, color=SOFT, ha="right")
    fig.savefig(config.REPORT_DIR / "charts" / "study_gpr.png", dpi=150, facecolor="white", metadata={"Software": None})
