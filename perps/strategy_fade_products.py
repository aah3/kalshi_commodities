"""The scheduled-news bet on gasoline and diesel futures. See docs/perps/rules/strategy-fade-products.md.

python -m perps.strategy_fade_products run      # all years, then the comparisons
python -m perps.strategy_fade_products report   # statistics and P&L chart
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from perps import carry, events, load, tearsheet, trend
from perps.backtest import Config, Result, run
from perps.stats import part, trade_table, weekly_range
from perps.strategy1 import CHECK_FROM, STAGE_END
from perps.strategy_events import SPANS, TABLES, Study, always_held, event_table, judge, stage_run
from perps.strategy_fade import FadeDaily

NAME = "strategy_fade_products"
RBOB, DIESEL, WTI = "KXRBOBFUTURE", "KXDIESELFUTURE", "KXWTIFUTURE"
READINGS = {"products": "Gasoline and diesel futures, five days"}
GROUPS = {"products": [RBOB, DIESEL], "crude-gas": carry.MAIN}


class FadeFutures(FadeDaily):
    """The same bet on dated futures, traded at settlements."""

    def __init__(self, reading: str, stage: str):
        self.rule, self.family, self.hold = "F", "scheduled", events.FAMILIES["scheduled"]
        self.markets = GROUPS[reading]
        self.curves = {m: carry.until(carry.curve(m), STAGE_END[stage]) for m in self.markets}
        self.days = {m: c.days for m, c in self.curves.items()}
        ends = [pd.DatetimeIndex(d["end"]) for d in self.days.values()]
        self.calendar = ends[0]
        for other in ends[1:]:
            self.calendar = self.calendar.union(other)
        self.close = events.closes(self.days, self.calendar)
        table = event_table(self.family)
        self.seen = events.reactions(table[table["since"] > self.calendar[0].tz_localize(None)], self.close)
        followed = events.follow(self.seen, self.markets)
        self.signals = followed.assign(side=-followed["side"])
        self.moves = events.later_moves(self.days, self.calendar, self.hold)

    def simulate(self, cost: float = 1.0, funding: str = "zero", signals=None, markets=None) -> Result:
        markets = markets or self.markets
        wanted = events.targets(self.signals if signals is None else signals, self.days, self.calendar, self.hold,
                                self.markets)
        built = {}
        for m in markets:
            side = np.sign(wanted[m].reindex(self.calendar)).ffill().fillna(0.0)
            built[m] = carry.market(m, self.curves[m], side)
            if funding == "stressed":
                built[m].funding = pd.DataFrame({"time": self.days[m]["end"], "rate": load.stress_rate(m), "against": True})
        return run(built, wanted[markets].dropna(how="all"), Config(cost_multiplier=cost))


class FadeFund(FadeDaily):
    """Gasoline on the fund UGA, with closes and next opens, as the first energy test did."""

    def __init__(self, reading: str, stage: str):
        self.rule, self.family, self.hold, self.markets = "F", "scheduled", events.FAMILIES["scheduled"], [RBOB]
        every = trend.days_for(RBOB)
        self.days = {RBOB: every[every["end"] < STAGE_END[stage]].reset_index(drop=True)}
        self.calendar = pd.DatetimeIndex(self.days[RBOB]["end"])
        self.close = events.closes(self.days, self.calendar)
        table = event_table(self.family)
        self.seen = events.reactions(table[table["since"] > self.calendar[0].tz_localize(None)], self.close)
        followed = events.follow(self.seen, self.markets)
        self.signals = followed.assign(side=-followed["side"])
        self.moves = events.later_moves(self.days, self.calendar, self.hold)


STUDY = Study(NAME, READINGS, FadeFutures)


def own_trades(products: pd.DataFrame, crude: pd.DataFrame) -> pd.DataFrame:
    """Marks trades opened while the rule held no WTI on the same side."""
    wti = crude[crude["market"] == WTI]
    shared = [((wti["opened"] <= t.opened) & (wti["closed"] > t.opened) & (wti["side"] == t.side)).any()
              for t in products.itertuples()]
    return products.assign(own=~np.array(shared, dtype=bool))


def compare() -> None:
    """Information only: like for like with crude and gas, and trades crude did not make."""
    crude, rows = FadeFutures("crude-gas", "final"), []
    for name, kind in (("crude-gas", FadeFutures), ("UGA", FadeFund)):
        spans = {"before 2024": ("build", None), **{k: ("final", v) for k, v in SPANS["final"].items()}}
        rows += [{"reading": name, "period": k, **judge(kind(name, stage), start)} for k, (stage, start) in spans.items()]
    table = pd.DataFrame(rows)
    table.to_csv(TABLES / f"{NAME}_compare.csv", index=False, float_format="%.4f")
    print(table.round(3).T.to_string())
    marked = own_trades(trade_table(FadeFutures("products", "final").simulate()), trade_table(crude.simulate()))
    out = []
    for period, t in {"before 2024": marked[marked["opened"] < CHECK_FROM], "2024-2026": marked[marked["opened"] >= CHECK_FROM]}.items():
        for own, g in t.groupby("own"):
            low, high = weekly_range(g, "opened", "gross_bp")
            out.append({"period": period, "own": own, "trades": len(g), "gross_bp": g["gross_bp"].mean(), "low95": low, "high95": high,
                        "net_bp": g["net_bp"].mean()})
    out = pd.DataFrame(out)
    out.to_csv(TABLES / f"{NAME}_own.csv", index=False, float_format="%.2f")
    print(out.round(1).to_string())


def report() -> None:
    sheet = []
    for reading, title in (("products", READINGS["products"]), ("crude-gas", "For comparison: WTI, Brent and gas futures")):
        test = FadeFutures(reading, "final")
        result = test.simulate()
        began = part(result.equity, trade_table(result)["opened"].min())
        lines = {"Before costs": part(test.simulate(cost=1e-9).equity, began.index[0]),
                 "Markets held all the time, same average exposure": part(always_held(test, result), began.index[0])}
        sheet.append(tearsheet.Reading(title, result, equity=began, lines=lines, start=CHECK_FROM))
    tearsheet.save(NAME, "Against the first move after scheduled news, dated futures: cumulative P&L, share of starting account",
                   sheet, main="Net of all costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run", "report"])
    if parser.parse_args().command == "report":
        report()
    else:
        for stage in ("build", "check", "final"):
            stage_run(stage, list(READINGS), STUDY)
        compare()


if __name__ == "__main__":
    main()
