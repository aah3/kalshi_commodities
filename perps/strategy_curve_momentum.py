"""Curve momentum strategy, in stages. The frozen rule is docs/perps/rules/strategy-curve-momentum.md.

python -m perps.strategy_curve_momentum build    July 2011 to December 2023
python -m perps.strategy_curve_momentum check    2024 to 2026; refuses unless the build stage passed
python -m perps.strategy_curve_momentum report   statistics table and chart of the stages run
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import curve_momentum as cm, strategy_supply_gap as gap, supply_gap as sg, tearsheet
from perps.stats import summary

NAME = "strategy_curve_momentum"
FIRST, BUILD_END, PAPER_END = pd.Period("2011-07", "M"), pd.Timestamp("2023-12-31"), pd.Period("2014-02", "M")
READINGS = {"A": ("A, nearby contracts", False), "B": ("B, nearby against next contract", True)}
SCORES = {"momentum": "Ranked on 12-month momentum", "slope": "Ranked on curve slope"}
CONTRACTS = {**sg.CONTRACTS, **{m + cm.SECOND: v for m, v in sg.CONTRACTS.items()}}
ACCOUNT, RANDOM_BOOKS = gap.ACCOUNT, 200


@dataclass
class Data:
    """What ``strategy_supply_gap.simulate`` needs, with the second contracts as markets of their own."""

    futures: dict[str, sg.Futures]
    chosen: pd.DataFrame  # day x market
    returns: pd.DataFrame  # only its days are used
    scores: dict[str, pd.DataFrame]  # month x market


def load(book: dict[str, sg.Futures] | None = None, until: pd.Timestamp | None = None) -> Data:
    """``until`` drops every later price before anything is computed."""
    book = book or gap.futures()
    if until is not None:
        book = {m: sg.Futures(f.settle.loc[:until], f.last_day) for m, f in book.items()}
    days = pd.DatetimeIndex(sorted(set().union(*(f.settle.index for f in book.values()))))
    chosen, found = {}, {k: {} for k in ("curve", *SCORES)}
    for market, f in book.items():
        table = cm.monthly(f)
        for name, column in cm.scores(table).items():
            found[name][market] = column
        for leg, name in (("first", market), ("second", market + cm.SECOND)):
            chosen[name] = pd.Series(table[leg].to_numpy(), index=pd.DatetimeIndex(table["day"])).reindex(days).ffill()
    futures = {**book, **{m + cm.SECOND: f for m, f in book.items()}}
    return Data(futures, pd.DataFrame(chosen), pd.DataFrame(index=days), {k: pd.DataFrame(v).sort_index() for k, v in found.items()})


def targets(data: Data, score: str, reading: str, markets=None, until: pd.Timestamp | None = None, rng=None) -> pd.DataFrame:
    """Share of the account wanted in each contract, by decision day. ``rng`` shuffles the scores among markets."""
    table = data.scores[score] if markets is None else data.scores[score][markets]
    rows = {}
    for day in sg.month_ends(data.returns.index):
        month = day.to_period("M")
        if month < FIRST - 1 or month not in table.index or (until is not None and day > until):
            continue
        row = table.loc[month].dropna()
        if rng is not None:
            row = pd.Series(rng.permutation(row.to_numpy()), row.index)
        if len(row) >= (cm.FEWEST if markets is None else 4):
            # Within energy or farm alone, the better half against the worse half.
            side = cm.sides(row) if markets is None else np.sign(row - row.median()).pipe(lambda s: s[s != 0])
            rows[day] = cm.shares(side, READINGS[reading][1])
    return pd.DataFrame(rows).T.reindex(columns=[c for c in data.chosen if c in {*table, *(m + cm.SECOND for m in table)}]).fillna(0.0)


def simulate(data: Data, wanted: pd.DataFrame, cost: float = 1.0, end: pd.Timestamp | None = None):
    return gap.simulate(data, wanted.loc[:, wanted.any()], cost, end, CONTRACTS)


def monthly_returns(data: Data, end: pd.Timestamp | None = None) -> pd.DataFrame:
    """Return of each contract from the fill after one decision to the fill after the next, before costs."""
    days = data.returns.index if end is None else data.returns.index[data.returns.index <= end]
    decided = [d for d in sg.month_ends(days) if d.to_period("M") >= FIRST - 1]
    fills = [days[days.get_loc(d) + 1] for d in decided] + [days[-1]]
    out = {}
    for m in data.chosen:
        prices = data.futures[m].settle.reindex(days.union(data.futures[m].settle.index)).ffill(limit=5)
        out[m] = [prices.at[b, c] / prices.at[a, c] - 1 if (c := data.chosen.at[d, m]) is not None and c == c else np.nan
                  for d, a, b in zip(decided, fills, fills[1:])]
    return pd.DataFrame(out, index=pd.DatetimeIndex(decided))


def random_sharpes(data: Data, reading: str, moves: pd.DataFrame, end: pd.Timestamp | None = None) -> tuple[float, np.ndarray]:
    """Sharpe before costs of the true ranking, and of the same scores shuffled among markets each month."""
    def ratio(rng=None):
        wanted = targets(data, "curve", reading, until=end, rng=rng)
        got = (wanted * moves.reindex(wanted.index)[wanted.columns].fillna(0.0)).sum(axis=1)
        return got.mean() / got.std() * np.sqrt(12)
    rng = np.random.default_rng(0)
    return ratio(), np.array([ratio(rng) for _ in range(RANDOM_BOOKS)])


def measure(data: Data, reading: str, stage: str) -> dict:
    end = BUILD_END if stage == "build" else None
    wanted = targets(data, "curve", reading, until=end)
    if stage == "check":
        # The first book of 2024 is decided at the end of December 2023.
        wanted = wanted.loc[wanted.index >= pd.Timestamp("2023-12-20")]
    main, double = simulate(data, wanted, end=end), simulate(data, wanted, cost=2.0, end=end)
    ratio, low, high = gap.sharpe_range(main.equity)
    parts, base = main.parts(), summary(main.equity)
    return {"reading": reading, "stage": stage, "from": main.equity.index[0].date(), "to": main.equity.index[-1].date(),
            "total_return": base["total_return"], "sharpe": ratio, "low_97.5": low, "high_97.5": high,
            "price_moves": parts["price_moves"] / ACCOUNT, "costs": (parts["fees"] + parts["spread"]) / ACCOUNT,
            "return_double_costs": double.equity.iloc[-1] / ACCOUNT - 1, "return_without_best_month": gap.without_best_month(main.equity),
            "worst_fall": base["worst_fall"], "months": len(wanted)}


def line(name: str, reading: str, equity: pd.Series) -> dict:
    ratio, low, high = gap.sharpe_range(equity)
    return {"reading": reading, "book": name, "total_return": equity.iloc[-1] / equity.iloc[0] - 1, "sharpe": ratio, "low_97.5": low, "high_97.5": high}


def beside(data: Data) -> pd.DataFrame:
    """Shown, not judged. Build years only."""
    energy = list(sg.ENERGY)
    farm = [m for m in data.scores["curve"] if m not in energy]
    rows, moves = [], monthly_returns(data, BUILD_END)
    for reading in READINGS:
        wanted = targets(data, "curve", reading, until=BUILD_END)
        rows.append(line("Before any cost", reading, simulate(data, wanted, 0.0, BUILD_END).equity))
        main = simulate(data, wanted, end=BUILD_END).equity
        month = main.index.tz_localize(None).to_period("M")
        rows += [line("Paper's own years, to February 2014", reading, main[month <= PAPER_END]), line("After the paper's data", reading, main[month > PAPER_END])]
        rows += [line(title, reading, simulate(data, targets(data, s, reading, until=BUILD_END), end=BUILD_END).equity) for s, title in SCORES.items()]
        rows += [line(n, reading, simulate(data, targets(data, "curve", reading, m, BUILD_END), end=BUILD_END).equity)
                 for n, m in (("Energy only", energy), ("Farm only", farm))]
        true, drawn = random_sharpes(data, reading, moves, BUILD_END)
        rows.append({"reading": reading, "book": f"Middle of {RANDOM_BOOKS} random rankings, before costs", "sharpe": np.median(drawn)})
        rows.append({"reading": reading, "book": "Share of random rankings beaten, before costs", "sharpe": np.mean(drawn < true)})
    table = data.scores["curve"]
    hold = pd.DataFrame({d: table.loc[d.to_period("M")].notna().astype(float) for d in sg.month_ends(data.returns.index)
                         if d <= BUILD_END and d.to_period("M") >= FIRST - 1}).T
    rows.append(line("Buy and hold every market, one times the account", "A", simulate(data, hold.div(hold.sum(axis=1), axis=0), end=BUILD_END).equity))
    return pd.DataFrame(rows)


def years(data: Data) -> pd.DataFrame:
    out = {}
    for reading in READINGS:
        equity = simulate(data, targets(data, "curve", reading, until=BUILD_END), end=BUILD_END).equity
        out[reading] = equity.groupby(equity.index.year).last().pct_change(fill_method=None).fillna(equity.groupby(equity.index.year).last().iloc[0] / ACCOUNT - 1)
    return pd.DataFrame(out).rename_axis("year").reset_index()


def write(table: pd.DataFrame, part: str) -> None:
    table.round(4).to_csv(tearsheet.TABLES / f"{NAME}_{part}.csv", index=False)
    print(table.round(3).to_string(index=False), "\n")


def run(stage: str) -> None:
    readings, until = list(READINGS), BUILD_END
    if stage == "check":
        before = pd.read_csv(tearsheet.TABLES / f"{NAME}_build.csv")
        readings, until = list(before.loc[before["passed"], "reading"]), None
        if not readings:
            raise SystemExit("No reading passed the build stage, so 2024 on stays closed.")
    data = load(until=until)
    write(pd.DataFrame([{**r, "passed": gap.passed(r)} for r in (measure(data, r, stage) for r in readings)]), stage)
    if stage == "build":
        write(beside(data), "beside")
        write(years(data), "years")


def report() -> None:
    checked = tearsheet.TABLES / f"{NAME}_check.csv"
    opened = set(pd.read_csv(checked)["reading"]) if checked.exists() else set()
    sheets = []
    for reading, (title, _) in READINGS.items():
        end = None if reading in opened else BUILD_END
        data = load(until=end)
        lines = {n: simulate(data, targets(data, s, reading, until=end), end=end).equity for s, n in SCORES.items()}
        sheets.append(tearsheet.Reading(title, simulate(data, targets(data, "curve", reading, until=end), end=end), lines=lines,
                                        paired=READINGS[reading][1]))
    tearsheet.save(NAME, "Curve momentum: cumulative P&L, share of starting account", sheets, main="Curve momentum")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=["build", "check", "report"])
    stage = parser.parse_args().stage
    report() if stage == "report" else run(stage)


if __name__ == "__main__":
    main()
