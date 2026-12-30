"""Options by rising and falling volatility. Rule: docs/perps/rules/strategy-vol-direction.md.

Needs ``python -m perps.strategy_vol_regimes legs``. Nothing is downloaded.

python -m perps.strategy_vol_direction build     tables, statistics and the tearsheet
python -m perps.strategy_vol_direction charts    regimes, P&L of every kind of position, and against regimes on levels
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from perps import strategy_vol_regimes as vr, tearsheet, vol_regime

NAME = "strategy_vol_direction"
SPAN, SPANS, TRIES = 10, (5, 10, 20), 169
OLD = {"Own volatility when low, sell when high": "Calls when falling, put spread sold when rising", "Shares, insured when high": "Shares, insured when rising"}


def structures(d: float) -> dict[str, tuple[vr.Legs, vr.Legs]]:
    """Legs when volatility is falling and when it is rising."""
    out = {OLD.get(k, k): v for k, v in vr.structures(d).items()}
    return {**out, "Sell only when falling": (vr.SELL_SPREAD + [("C", d, 1)], [("P", d, 1)])}


def combinations(books: dict[int, vr.Book]) -> list[dict]:
    out = []
    for span in SPANS:
        for d in vr.LONG:
            for name, (low, high) in structures(d).items():
                out += [{"name": name, "deltas": f"{d:.2f}", "weeks": n, "low": low, "high": high, "span": span, "book": books[span],
                         "main": (span, d, n) == (SPAN, 0.30, 4)} for n in vr.WEEKS if span == SPAN or (d, n) == (0.30, 4)]
    return out


def _regime(job: tuple[str, int]) -> pd.DataFrame:
    return vol_regime.regime(*job)


def regimes() -> dict[int, dict[str, pd.DataFrame]]:
    jobs = [(i, s) for s in SPANS for i in vr.INDEX.values()]
    with ProcessPoolExecutor(3) as pool:
        done = dict(zip(jobs, pool.map(_regime, jobs), strict=True))
    return {s: {m: done[i, s] for m, i in vr.INDEX.items()} for s in SPANS}


def build() -> None:
    legs = vr.all_legs()
    books = {s: vr.Book(legs, r) for s, r in regimes().items()}
    vr.build(NAME, books[SPAN], combinations(books), TRIES, "Options by rising and falling volatility", "ETFs, only when volatility falls")


def charts() -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    found, legs, shares = regimes()[SPAN], vr.all_legs(), vr.etf_returns()
    by_level = {m: pd.read_parquet(vr.STORE / f"{i}.parquet") for m, i in vr.INDEX.items()}
    book = vr.Book(legs, found)
    begin, end = book.days[0], book.days[-1]
    found = {m: r[begin:end] for m, r in found.items()}
    rising = (pd.DataFrame({m: r["high"] for m, r in found.items()}).ffill().sum(axis=1) >= 2).astype(int)
    percent = lambda c: (c.set_axis(c.index.tz_localize(None)) / 1e4 - 1) * 100  # noqa: E731
    mix = vr.stamped(shares.mean(axis=1))
    etfs = percent(vr.pc.grow(mix.iloc[1:], mix.index[0]))
    blue, orange, _ = tearsheet.SERIES
    with plt.rc_context(vr.STYLE):
        vr.regime_chart(found, f"{NAME}_regimes", "Rising and falling volatility from a Markov switching model of 10-day changes (grey: rising)", ("rising volatility", "rising", "falling"))

        figure, axes = plt.subplots(2, 1, figsize=(12, 6.4), sharex=True, facecolor=tearsheet.SURFACE)
        for ax, r, title in ((axes[0], by_level["SPY"], "Regime on the level (first test). Grey: high"), (axes[1], found["SPY"], "Regime on 10-day changes (this test). Grey: rising")):
            r = r["2019-11":"2022-12"]
            vr.shade(ax, r["high"])
            ax.plot(r["level"], color=blue, lw=1.5)
            ax.set_xlim(r.index[0], r.index[-1])
            vr.dress(ax, title)
        vr.finish(figure, f"{NAME}_example", "VIX from late 2019 to 2022: the same prices, two regimes")

        panels = [("Buy calls when falling only", lambda d: ([("C", d, 1)], [])), ("Buy puts when rising only", lambda d: ([], [("P", d, 1)]))]
        panels += [(t, lambda d, n=n: structures(d)[n]) for n, t in (
            ("Regime options", "Calls when falling, puts when rising"), ("Put spread plus regime options", "Put spread always, plus calls when falling, puts when rising"),
            (OLD["Own volatility when low, sell when high"],) * 2, ("Paid-for call, cheaper put", "Put spread and calls when falling, put spread bought when rising"),
            ("Sell only when falling", "Put spread and calls when falling, puts when rising"), ("Shares, insured when rising", "ETFs held always, plus puts when rising"))]
        figure, axes = plt.subplots(4, 2, figsize=(12, 13), sharex=True, facecolor=tearsheet.SURFACE)
        for ax, (title, make) in zip(axes.flat, panels):
            vr.shade(ax, rising)
            held = title.startswith("ETFs")
            for d, color in zip(vr.LONG, tearsheet.SERIES):
                ax.plot(percent(vr.simulate(book, *make(d), 4, shares=shares if held else None)[0].equity), color=color, lw=1.6, label=f"{d:.2f} delta options bought")
            if held:
                ax.plot(etfs, color="#8a8a8a", lw=1.4)
                ax.annotate("ETFs alone", (etfs.index[-1], etfs.iloc[-1]), xytext=(-4, 5), textcoords="offset points", ha="right", color=tearsheet.QUIET, fontsize=8.5)
            else:
                ax.set_ylim(-48, 48)
            vr.dress(ax, title, percent=True)
        axes[0, 0].legend(loc="lower left", frameon=False)
        axes[0, 0].set_xlim(begin, end)
        vr.finish(figure, f"{NAME}_options", "Options by rising and falling volatility, 4 weeks to expiry: cumulative P&L (grey: rising)")

        new, old = (pd.read_parquet(vr.STORE / f"{n}_curves.parquet") for n in (NAME, vr.NAME))
        names = {"Regime options": "Calls in 0, puts in 1", "Put spread plus regime options": "Put spread always, plus calls in 0, puts in 1", "Same, closed when the regime changes": "Same, closed when the regime changes",
                 "Own volatility when low, sell when high": "Calls in 0, put spread sold in 1", "Paid-for call, cheaper put": "Put spread and calls in 0, put spread bought in 1", "Shares, insured when high": "ETFs held always, plus puts in 1"}
        figure, axes = plt.subplots(3, 2, figsize=(12, 9.6), sharex=True, facecolor=tearsheet.SURFACE)
        for ax, (name, title) in zip(axes.flat, names.items()):
            for table, key, color, label in ((new, OLD.get(name, name), blue, "Regimes on changes: 0 falling, 1 rising"), (old, name, orange, "Regimes on levels: 0 low, 1 high")):
                line = percent(table[key])
                ax.plot(line, color=color, lw=1.7, label=label)
                ax.annotate(f"{line.iloc[-1]:+.0f}%", (line.index[-1], line.iloc[-1]), xytext=(4, 0), textcoords="offset points", va="center", fontsize=8.5, annotation_clip=False)
            vr.dress(ax, title, percent=True)
        axes[0, 0].legend(loc="lower left", frameon=False)
        axes[0, 0].set_xlim(begin, end)
        vr.finish(figure, f"{NAME}_against_levels", "Regimes on changes against regimes on levels: cumulative P&L, 4 weeks, 0.30 delta")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["build", "charts"])
    {"build": build, "charts": charts}[parser.parse_args().step]()


if __name__ == "__main__":
    main()
