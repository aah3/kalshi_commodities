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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["build"])
    {"build": build}[parser.parse_args().step]()


if __name__ == "__main__":
    main()
