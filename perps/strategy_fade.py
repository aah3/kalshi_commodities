"""Betting against the first move after scheduled news. See docs/perps/rules/strategy-fade.md.

python -m perps.strategy_fade check --readings B-scheduled-energy   # then final, report
"""

from __future__ import annotations

import argparse

from perps import tearsheet
from perps.stats import part, trade_table
from perps.strategy1 import CHECK_FROM
from perps.strategy_events import Daily, Intraday, Study, always_held, stage_run

NAME = "strategy_fade"
READINGS = {
    "B-scheduled-energy": "Five days, energy", "B-scheduled-metals": "Five days, metals",
    "B-scheduled-crypto": "Five days, crypto", "S-wti": "Same day, WTI", "S-gold": "Same day, gold",
    "S-crypto": "Same day, crypto",
}


class FadeDaily(Daily):
    """Rule F with the side turned round, on event days and on ordinary days alike."""

    def __init__(self, reading: str, stage: str):
        super().__init__("F" + reading[1:], stage)
        self.signals = self.signals.assign(side=-self.signals["side"])

    def ordinary(self):
        same = super().ordinary()
        return same.assign(side=-same["side"], move=-same["move"])


class FadeIntraday(Intraday):
    """Rule I with the side turned round."""

    def __init__(self, reading: str, stage: str):
        super().__init__("I" + reading[1:], stage)
        self.trades, self.quiet = ({m: t.assign(side=-t["side"]) for m, t in group.items()}
                                   for group in (self.trades, self.quiet))
        self.signals = self.gains(self.trades)


def make(reading: str, stage: str):
    return (FadeIntraday if reading.startswith("S-") else FadeDaily)(reading, stage)


STUDY = Study(NAME, READINGS, make)


def report(reached: dict[str, str]) -> None:
    """Statistics and chart of what was already opened. Runs no new stage."""
    sheet = []
    for reading, stage in reached.items():
        test = make(reading, stage)
        result = test.simulate()
        began = part(result.equity, trade_table(result)["opened"].min())
        lines = {"Before costs": part(test.simulate(cost=1e-9).equity, began.index[0])}
        if isinstance(test, Daily):
            lines["Markets held all the time, same average exposure"] = part(always_held(test, result), began.index[0])
        sheet.append(tearsheet.Reading(READINGS[reading], result, equity=began, lines=lines,
                                       start=None if stage == "build" else CHECK_FROM))
    tearsheet.save(NAME, "Against the first move after scheduled news: cumulative P&L, share of starting account",
                   sheet, main="Net of all costs")


# The last stage each reading reached. Before 2024 chose the rule, so "build" is no evidence.
REACHED = {"B-scheduled-energy": "final", "B-scheduled-metals": "final", "B-scheduled-crypto": "final",
           "S-wti": "check", "S-gold": "check", "S-crypto": "build"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["build", "check", "final", "report"])
    parser.add_argument("--readings", nargs="+", choices=list(READINGS), default=list(READINGS))
    args = parser.parse_args()
    if args.command == "report":
        report(REACHED)
    else:
        stage_run(args.command, args.readings, STUDY)


if __name__ == "__main__":
    main()
