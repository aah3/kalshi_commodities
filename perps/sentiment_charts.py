"""Chart for the news sentiment study, from tables/study_sentiment_*.csv."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from perps import config

INK, SOFT, GRID, BLUE, ORANGE = "#191919", "#666666", "#e6e6e6", "#257de0", "#f47230"
CLAIM = 80
ROWS = [("training years", "same", "Same day,\non its own training articles"),
        ("new years", "same", "Same day,\nnew articles"),
        ("new years", "after", "Bought after the\narticle's day is over"),
        ("new years", "morning", "Bought 9:30 AM\nthe next morning")]
PANELS = (("paper", "The paper's test years, 2017 to 2019"), ("later", "Later years, 2020 to 2023"))


def draw() -> None:
    tables = config.REPORT_DIR / "tables"
    other = pd.read_csv(tables / "study_sentiment_explain.csv").set_index(["signal", "return"])
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.2), sharey=True, sharex=True, facecolor="white")
    fig.subplots_adjust(left=0.15, right=0.98, top=0.74, bottom=0.12, wspace=0.06)
    for ax, (window, title) in zip(axes, PANELS, strict=True):
        paper = pd.read_csv(tables / f"study_sentiment_{window}_rule.csv").query("score == 'SESTM'").set_index(["judged", "return"])
        for y, (judged, outcome, _) in enumerate(ROWS):
            points = [(paper.loc[(judged, outcome)], BLUE, "Paper's method, rebuilt", -0.15)]
            if judged == "new years":
                points.append((other.loc[(f"logistic regression, {window}", outcome)], ORANGE,
                               "Standard text classifier (added afterwards)", 0.15))
            for r, color, name, dy in points:
                ax.plot([r["low95_bp"], r["high95_bp"]], [y + dy] * 2, color=color, lw=2, alpha=0.45, solid_capstyle="round")
                ax.plot(r["mean_bp"], y + dy, "o", ms=8, color=color, label=name if y == 1 else None)
                ax.annotate(f"{r['mean_bp']:+.0f}", (r["high95_bp"], y + dy), xytext=(6, 0), textcoords="offset points",
                            va="center", fontsize=9, color=INK)
        ax.axvline(0, color="#b0b0b0", lw=1, zorder=0)
        ax.axvline(CLAIM, color=INK, lw=1.3, ls=(0, (4, 3)), zorder=0, label="Paper's claim, 80 bp a day")
        ax.set_title(title, loc="left", fontsize=11, weight="bold", color=INK)
        ax.set_yticks(range(len(ROWS)), [r[2] for r in ROWS], color=INK, fontsize=10)
        ax.set_xlabel("Average gain a day before costs, basis points (line: 95% range)", color=SOFT, fontsize=9)
        ax.grid(axis="x", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, colors=SOFT)
        ax.tick_params(axis="y", colors=INK)
    axes[0].set_ylim(len(ROWS) - 0.5, -0.5)
    axes[0].set_xlim(-45, 165)
    fig.suptitle("Oil news goes with the day's price move, then says nothing reliable about the next", x=0.02, y=0.97,
                 ha="left", fontsize=14, weight="bold", color=INK)
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, loc="upper left", bbox_to_anchor=(0.015, 0.91), ncols=3, frameon=False, fontsize=9.5)
    fig.savefig(config.REPORT_DIR / "charts" / "study_sentiment_timing.png", dpi=130, facecolor="white", metadata={"Software": None})
    plt.close(fig)
