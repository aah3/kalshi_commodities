"""Charts for the news risk studies, from the saved tables and the index itself."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from perps import config, news_index, news_markets, news_tests, study_news_risk
from perps.news_factors import Factor

INK, SOFT, GRID, BLUE, ORANGE, GREEN = "#191919", "#666666", "#e6e6e6", "#257de0", "#f47230", "#00b894"
TABLES, CHARTS = config.REPORT_DIR / "tables", config.REPORT_DIR / "charts"


def _clean(ax) -> None:
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=SOFT, labelsize=9)


def _save(figure, name: str) -> None:
    figure.savefig(CHARTS / f"{name}.png", dpi=130, facecolor="white", metadata={"Software": None})
    plt.close(figure)


def index(factor: Factor) -> None:
    """What the index is: attention to the factor, its standardized version, and the known shocks."""
    built = news_index.index(factor, news_markets.sessions())
    z = built[f"z_{study_news_risk.CHOSEN[factor.name]}"][news_index.WARM_UP_END:]
    figure, (top, low) = plt.subplots(2, 1, figsize=(12.5, 6.6), sharex=True, facecolor="white")
    figure.subplots_adjust(left=0.06, right=0.98, top=0.86, bottom=0.07, hspace=0.28)
    top.plot(built["attention"][news_index.WARM_UP_END:], color=BLUE, lw=0.9)
    top.set_title("Attention: strong headlines for each 10,000 pages of all news", loc="left", fontsize=10.5, color=INK)
    low.plot(z, color=BLUE, lw=0.7)
    low.axhline(0, color="#b0b0b0", lw=0.8)
    low.set_title("Risk index: distance from the past 120 sessions, in standard deviations", loc="left", fontsize=10.5, color=INK)
    known = study_news_risk.KNOWN.get(factor.name, {})
    seen = study_news_risk.spotted(z, pd.DatetimeIndex(list(known)))
    for number, (day, height) in enumerate(seen.items(), 1):
        if height == height:
            low.plot(day, height, "o", ms=5, color=ORANGE)
        low.annotate(str(number), (day, height if height == height else 0), xytext=(0, 6), textcoords="offset points", ha="center",
                     fontsize=8.5, color=INK, weight="bold")
    for ax in (top, low):
        _clean(ax)
    figure.suptitle(f"{factor.title}: news index", x=0.02, y=0.97, ha="left", fontsize=14, weight="bold", color=INK)
    figure.text(0.02, 0.905, "Numbers are the known shocks in tables/" + f"study_news_{factor.name}_known_shocks.csv, in order. Gaps are sessions with too few news files.",
                fontsize=9, color=SOFT)
    _save(figure, f"study_news_{factor.name}_index")


def effects(factor: Factor) -> None:
    """Same-day and next-day links before 2024, every instrument."""
    table = pd.read_csv(TABLES / f"study_news_{factor.name}_links_build.csv")
    names = list(news_markets.INSTRUMENTS)
    panels = (("daily", 0, "Same day (explains)"), ("daily", 1, "Next day (forecast)"), ("weekly", 1, "Next week (forecast)"))
    figure, axes = plt.subplots(1, 3, figsize=(12.5, 6.8), sharey=True, facecolor="white")
    figure.subplots_adjust(left=0.2, right=0.98, top=0.83, bottom=0.09, wspace=0.08)
    for ax, (frequency, lag, title) in zip(axes, panels, strict=True):
        rows = table[(table["frequency"] == frequency) & (table["lag"] == lag)].set_index("instrument").reindex(names)
        for y, r in enumerate(rows.itertuples()):
            color = ORANGE if r.kept is True or str(r.kept) == "True" else BLUE
            ax.plot([r.low95_bp, r.high95_bp], [y, y], color=color, lw=2, alpha=0.45, solid_capstyle="round")
            ax.plot(r.effect_bp, y, "o", ms=6, color=color)
        ax.axvline(0, color="#b0b0b0", lw=1, zorder=0)
        ax.set_title(title, loc="left", fontsize=11, weight="bold", color=INK)
        ax.set_xlabel("Basis points for a one standard deviation rise", color=SOFT, fontsize=9)
        _clean(ax)
        ax.grid(axis="x", color=GRID, lw=0.8)
        ax.grid(axis="y", visible=False)
    axes[0].set_yticks(range(len(names)), [news_markets.INSTRUMENTS[n][0] for n in names], fontsize=9.5)
    axes[0].tick_params(axis="y", colors=INK)
    axes[0].set_ylim(len(names) - 0.4, -0.6)
    figure.suptitle(f"{factor.title}: link with prices, 2016 to 2023", x=0.02, y=0.97, ha="left", fontsize=14, weight="bold", color=INK)
    figure.text(0.02, 0.905, "Dot: estimate. Line: 95% range. Orange: survives the correction for many tries.", fontsize=9.5, color=SOFT)
    _save(figure, f"study_news_{factor.name}_links")


def stability(factor: Factor) -> None:
    """Left: how the same-day link moves through time. Right: prices around jumps in the index."""
    z, r = study_news_risk.level(factor), news_markets.returns()
    move, others = news_tests.change(z), news_markets.controls()[news_tests.CONTROLS]
    chosen = {"brent": BLUE, "gold": ORANGE, "brent_wti": GREEN}
    figure, (left, right) = plt.subplots(1, 2, figsize=(12.5, 4.9), facecolor="white")
    figure.subplots_adjust(left=0.06, right=0.98, top=0.78, bottom=0.12, wspace=0.16)
    paths, count = news_tests.around(r.loc[z.first_valid_index():], news_tests.shocks(z))
    for name, color in chosen.items():
        title = news_markets.INSTRUMENTS[name][0]
        left.plot(1e4 * move.std() * news_tests.rolling_effect(r[name], move, others), color=color, lw=1.6, label=title)
        right.plot(paths.index, 1e2 * (paths[name].cumsum() - paths[name].cumsum()[-1]), color=color, lw=1.8, label=title)
    left.set_title("Same-day link, past 250 sessions, basis points per standard deviation", loc="left", fontsize=10.5, color=INK)
    right.set_title(f"Average price path around {count} jumps in the index, percent", loc="left", fontsize=10.5, color=INK)
    right.set_xlabel("Sessions from the jump", color=SOFT, fontsize=9)
    right.axvline(0, color="#b0b0b0", lw=1, zorder=0)
    right.set_xticks(np.arange(-5, 21, 5))
    for ax in (left, right):
        ax.axhline(0, color="#b0b0b0", lw=1, zorder=0)
        _clean(ax)
    figure.suptitle(f"{factor.title}: is the link steady, and does it last?", x=0.02, y=0.97, ha="left", fontsize=14, weight="bold", color=INK)
    handles, names = left.get_legend_handles_labels()
    figure.legend(handles, names, loc="upper left", bbox_to_anchor=(0.015, 0.92), ncols=3, frameon=False, fontsize=9.5)
    _save(figure, f"study_news_{factor.name}_stability")


def draw(factor: Factor) -> None:
    index(factor)
    effects(factor)
    stability(factor)
