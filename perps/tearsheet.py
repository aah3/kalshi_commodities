"""The full statistics table and cumulative P&L chart every strategy reports.

Build one ``Reading`` per line of a results table and call ``save``. It writes
docs/perps/tables/<name>_stats.csv, docs/perps/charts/<name>.png and a page with both,
docs/perps/<name>-statistics.md. Reporting only: nothing here feeds a rule or a verdict.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from perps import config
from perps.backtest import Result
from perps.stats import DAYS_A_YEAR, by_period, daily_returns, part, summary, trade_table

TABLES = config.REPORT_DIR / "tables"
CHARTS = config.REPORT_DIR / "charts"
PAGES = config.REPORT_DIR
NOTE = """The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md)."""
PERCENT, DAYS, NUMBER, DOLLARS = "{:.1%}", "{:,.0f} days", "{:.2f}", "${:,.0f}"

# Column in the CSV: (name in the printed table, format).
LABELS = {
    "from": ("From", "{}"), "to": ("To", "{}"),
    "net_dollars": ("Net P&L on $10,000", DOLLARS),
    "total_return": ("Total return", PERCENT),
    "return_a_year": ("Return a year", PERCENT),
    "volatility": ("Volatility a year", PERCENT),
    "sharpe": ("Sharpe", NUMBER), "sharpe_low95": ("Sharpe, low end of 95% range", NUMBER),
    "sharpe_high95": ("Sharpe, high end of 95% range", NUMBER),
    "sortino": ("Sortino", NUMBER), "calmar": ("Return / worst fall", NUMBER),
    "worst_fall": ("Worst fall", PERCENT),
    "longest_under_peak_days": ("Longest time below a peak", DAYS),
    "worst_day": ("Worst day", PERCENT), "bad_day": ("1-in-20 bad day", PERCENT),
    "best_month": ("Best month", PERCENT), "worst_month": ("Worst month", PERCENT),
    "months_up": ("Months up", "{:.0%}"), "weeks_up": ("Weeks up", "{:.0%}"),
    "skew": ("Skew of daily returns", NUMBER),
    "time_in_market": ("Time in the market", "{:.0%}"),
    "turnover_a_year": ("Turnover a year, x account", "{:.1f}"),
    "trading_costs_a_year": ("Fees and spread a year", PERCENT),
    "funding_a_year": ("Funding received a year", PERCENT),
    "trades": ("Trades opened and closed", "{:,.0f}"), "win_rate": ("Winning trades", "{:.0%}"),
    "average_win_bp": ("Average win, bp", "{:,.0f}"), "average_loss_bp": ("Average loss, bp", "{:,.0f}"),
    "profit_factor": ("Profit factor", NUMBER),
    "median_days_held": ("Median days held", "{:.1f}"),
}


@dataclass
class Reading:
    """One backtest to report.

    equity: replaces the result's own curve, for example to take off lost interest.
    start: statistics count from here; the chart still shows everything run.
    lines: other curves to draw for comparison, by name.
    paired: legs that hedge each other, so wins and losses leg by leg mean nothing.
    """

    title: str
    result: Result
    equity: pd.Series | None = None
    start: pd.Timestamp | None = None
    lines: dict[str, pd.Series] = field(default_factory=dict)
    paired: bool = False

    @property
    def curve(self) -> pd.Series:
        return self.result.equity if self.equity is None else self.equity


def longest_under_peak(equity: pd.Series) -> float:
    """Most days between a peak and getting back to it, or to the end if it never did."""
    at_peak = equity.index[equity >= equity.cummax()]
    marks = at_peak.append(equity.index[-1:])
    return float((np.diff(marks) / pd.Timedelta(days=1)).max(initial=0.0))


def time_in_market(trades: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> float:
    """Share of the period with any position open."""
    covered, reached = pd.Timedelta(0), start
    for t in trades.sort_values("opened").itertuples():
        opened, closed = max(t.opened, reached), min(t.closed, end)
        if closed > opened:
            covered += closed - opened
            reached = closed
    return covered / (end - start)


def statistics(reading: Reading) -> dict:
    """Every number in ``LABELS``. Sharpe and Sortino assume cash earns nothing."""
    equity = part(reading.curve, reading.start)
    start, end = equity.index[0], equity.index[-1]
    returns, base = daily_returns(equity), summary(equity)
    months, weeks = by_period(equity, "M"), by_period(equity, "W")
    downside = np.sqrt((returns.clip(upper=0) ** 2).mean())
    years, size = base["years"], equity.mean()
    result = reading.result
    fills = result.fills[result.fills["time"] >= start]
    paid = result.payments[pd.to_datetime(result.payments["time"], utc=True) > start]["paid"].sum()
    every = trade_table(result)
    # A trade opened before the period would bring in profit from outside it.
    trades = every[every["opened"] >= start]
    out = {
        "title": reading.title, "from": start.date(), "to": end.date(),
        "net_dollars": 10_000 * base["total_return"],
        **{k: base[k] for k in ("total_return", "return_a_year", "sharpe", "sharpe_low95",
                                "sharpe_high95", "worst_fall")},
        "volatility": returns.std() * np.sqrt(DAYS_A_YEAR),
        "sortino": returns.mean() / downside * np.sqrt(DAYS_A_YEAR) if downside else np.nan,
        "calmar": base["return_a_year"] / -base["worst_fall"] if base["worst_fall"] else np.nan,
        "longest_under_peak_days": longest_under_peak(equity),
        "worst_day": returns.min(), "bad_day": returns.quantile(0.05),
        "best_month": months.max(), "worst_month": months.min(),
        "months_up": (months > 0).mean(), "weeks_up": (weeks > 0).mean(), "skew": returns.skew(),
        "time_in_market": time_in_market(every, start, end),
        "turnover_a_year": (fills["quantity"].abs() * fills["mid"]).sum() / size / years,
        "trading_costs_a_year": fills[["fee", "spread", "slippage"]].sum().sum() / size / years,
        "funding_a_year": -paid / size / years,
    }
    if not reading.paired and len(trades):
        net = trades["net_bp"]
        # Dollars, so that a big trade counts for more than a small one.
        dollars = net * trades["size"]
        lost = -dollars[dollars < 0].sum()
        out |= {
            "trades": len(trades), "win_rate": (net > 0).mean(),
            "average_win_bp": net[net > 0].mean(), "average_loss_bp": net[net <= 0].mean(),
            "profit_factor": dollars[dollars > 0].sum() / lost if lost else np.nan,
            "median_days_held": ((trades["closed"] - trades["opened"]) / pd.Timedelta(days=1)).median(),
        }
    return {k: out.get(k, np.nan) for k in ("title", *LABELS)}


def markdown(table: pd.DataFrame) -> str:
    """One column a reading, one row a statistic."""
    def show(value, form):
        if pd.isna(value):
            return "n/a"
        if form == PERCENT and abs(value) < 0.001:
            form = "{:.2%}"
        return form.format(value).replace("$-", "-$")

    lines = ["| | " + " | ".join(table["title"]) + " |", "|---|" + "---|" * len(table)]
    for key, (label, form) in LABELS.items():
        cells = [show(v, form) for v in table[key]]
        if any(c != "n/a" for c in cells):
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


SURFACE, INK, QUIET, GRID = "#ffffff", "#191919", "#666666", "#e6e6e6"
SERIES = ("#257de0", "#f47230", "#00b894")  # validated as a set for color blindness


def chart(readings: list[Reading], path, title: str, main: str = "Net") -> None:
    """A row for each reading: cumulative P&L on the left, distance below the peak on the right."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, MaxNLocator

    if any(len(r.lines) >= len(SERIES) for r in readings):
        raise ValueError(f"at most {len(SERIES) - 1} comparison lines")
    names = list(dict.fromkeys(n for r in readings for n in r.lines))
    if len(names) >= len(SERIES):
        raise ValueError("use the same comparison lines in every reading")
    color = dict(zip([main, *names], SERIES, strict=False))
    height = 2.5 * len(readings) + 1.3
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9, "text.color": INK,
                         "axes.labelcolor": QUIET, "xtick.color": QUIET, "ytick.color": QUIET}):
        figure, axes = plt.subplots(len(readings), 2, figsize=(12, height), squeeze=False,
                                    gridspec_kw={"width_ratios": [2, 1]}, facecolor=SURFACE)
        for (left, right), r in zip(axes, readings, strict=True):
            curves = {main: r.curve, **r.lines}
            for name, curve in reversed(curves.items()):
                gain = daily(curve) / curve.iloc[0] - 1
                left.plot(gain.index, gain, color=color[name], lw=2 if name == main else 1.3,
                          solid_capstyle="round", solid_joinstyle="round")
                if name == main:
                    left.annotate(f"{gain.iloc[-1]:+.1%}", (gain.index[-1], gain.iloc[-1]),
                                  xytext=(6, 0), textcoords="offset points", va="center", weight="bold")
            low = daily(r.curve) / daily(r.curve).cummax() - 1
            right.fill_between(low.index, low, 0, color=color[main], alpha=0.12, lw=0)
            right.plot(low.index, low, color=color[main], lw=1.2)
            left.set_title(r.title, loc="left", fontsize=10.5, weight="bold", color=INK)
            right.set_title("Below its peak", loc="left", fontsize=9, color=QUIET)
            for ax in (left, right):
                ax.set_facecolor(SURFACE)
                ax.axhline(0, color="#b0b0b0", lw=1, zorder=0)
                if r.start is not None and r.start > r.curve.index[0]:
                    ax.axvline(r.start, color=QUIET, lw=1.5, ls=(0, (6, 4)), zorder=0)
                ax.grid(axis="y", color=GRID, lw=0.8)
                ax.set_axisbelow(True)
                ax.spines[:].set_visible(False)
                ax.tick_params(length=0)
                ax.yaxis.set_major_locator(MaxNLocator(5, steps=[1, 2, 2.5, 5, 10]))
                span = np.ptp(ax.get_ylim())
                places = 0 if span > 0.06 else 1 if span > 0.006 else 2
                ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _, p=places: f"{v:.{p}%}"))
                locator = mdates.AutoDateLocator(minticks=3, maxticks=7)
                ax.xaxis.set_major_locator(locator)
                ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator, show_offset=False))
            if r.start is not None and r.start > r.curve.index[0]:
                left.annotate(f"judged from {r.start:%b %Y}", (r.start, 1), xycoords=("data", "axes fraction"),
                              xytext=(4, -2), textcoords="offset points", va="top", color=QUIET, fontsize=8,
                              bbox={"facecolor": SURFACE, "edgecolor": "none", "pad": 1})
        keys = [plt.Line2D([], [], color=c, lw=2, label=n) for n, c in color.items()]
        figure.suptitle(title, x=0.01, y=1 - 0.12 / height, ha="left", va="top", fontsize=13, weight="bold")
        if len(keys) > 1:
            figure.legend(handles=keys, loc="upper left", bbox_to_anchor=(0.005, 1 - 0.42 / height),
                          ncols=len(keys), frameon=False)
        figure.tight_layout(rect=(0, 0, 1, 1 - 0.65 / height), h_pad=1.6, w_pad=2.5)
        path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(path, dpi=130, facecolor=SURFACE, metadata={"Software": None})
        plt.close(figure)


def daily(equity: pd.Series) -> pd.Series:
    """Last value of each day, so long hourly curves stay light to draw."""
    return equity.groupby(equity.index.normalize()).last()


def save(name: str, title: str, readings: list[Reading], main: str = "Net") -> pd.DataFrame:
    table = pd.DataFrame([statistics(r) for r in readings])
    table.round(4).to_csv(TABLES / f"{name}_stats.csv", index=False)
    chart(readings, CHARTS / f"{name}.png", title, main)
    page = f"# {title.split(':')[0]}: statistics\n\n![Cumulative P&L](charts/{name}.png)\n\n{NOTE}\n\n{markdown(table)}\n"
    (PAGES / f"{name}-statistics.md").write_text(page)
    return table
