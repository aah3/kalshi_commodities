"""Follow the hedgers, in stages. The frozen rule is docs/perps/rules/strategy-hedgers.md.

python -m perps.strategy_hedgers build    July 2010 to December 2023
python -m perps.strategy_hedgers check    2024 to 2026; refuses unless the build stage passed
python -m perps.strategy_hedgers report   statistics table and chart of the stages run
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import hedgers as hg, strategy_supply_gap as gap, supply_gap as sg, tearsheet
from perps.stats import summary

NAME = "strategy_hedgers"
FIRST, BUILD_END, PAPER_END = pd.Timestamp("2010-07-01"), pd.Timestamp("2023-12-31"), pd.Timestamp("2014-11-01")
READINGS = {"A": ("A, held one week", 1), "B": ("B, held three weeks", 3)}
WINDOWS = {"Days 1 to 4, before the report is out": (0, 4), "Days 5 to 10": (4, 10), "Days 11 to 20": (10, 20)}
ACCOUNT, RANDOM_BOOKS = gap.ACCOUNT, 200


@dataclass
class Data:
    """What ``strategy_supply_gap.simulate`` needs, plus the scores by report."""

    futures: dict[str, sg.Futures]
    chosen: pd.DataFrame  # day x market
    returns: pd.DataFrame  # only its days are used
    scores: dict[str, pd.DataFrame]  # report x market
    decided: pd.Series  # report -> decision day


def load(book: dict[str, sg.Futures] | None = None, positions: pd.DataFrame | None = None, until: pd.Timestamp | None = None) -> Data:
    """``until`` drops every later price and report before anything is computed."""
    book = book or gap.futures()
    positions = pd.read_parquet(hg.FILE) if positions is None else positions
    if until is not None:
        book = {m: sg.Futures(f.settle.loc[:until], f.last_day) for m, f in book.items()}
        positions = positions[positions["report"] <= until]
    days = pd.DatetimeIndex(sorted(set().union(*(f.settle.index for f in book.values()))))
    chosen = pd.DataFrame({m: hg.contracts(f) for m, f in book.items()}).reindex(days)
    chosen = chosen.ffill(limit=5)
    scores = {who: hg.net_buying(positions, who).reindex(columns=list(book)) for who in ("hedgers", "speculators")}
    reports = scores["hedgers"].index
    return Data(book, chosen, pd.DataFrame(index=days), scores, hg.decisions(reports, days))


def targets(data: Data, reading: str, markets=None, who: str = "hedgers", start: pd.Timestamp = FIRST) -> pd.DataFrame:
    """Share of the account wanted in each market, by decision day."""
    table = data.scores[who] if markets is None else data.scores[who][markets]
    rows = {}
    for report, day in data.decided.items():
        if day < start:
            continue
        priced = data.chosen.loc[day, table.columns].notna()
        row = table.loc[report].where(priced).dropna()
        side = pd.Series(dtype=float)  # nothing new when the report was late or too few markets have a score
        if hg.usable(report) and len(row) >= (hg.FEWEST if markets is None else 4):
            if markets is None:
                side = hg.shares(row)
            else:  # within energy or farm alone, the better half against the worse half
                side = np.sign(row - row.median()).pipe(lambda s: s / s.abs().sum() * 2)
        rows[day] = side.reindex(table.columns).fillna(0.0)
    each, weeks = pd.DataFrame(rows).T, READINGS[reading][1]
    return sum(each.shift(n).fillna(0.0) for n in range(weeks)) / weeks


def simulate(data: Data, wanted: pd.DataFrame, cost: float = 1.0):
    return gap.simulate(data, wanted.loc[:, wanted.any()], cost)


def weekly_moves(data: Data, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Return of each contract from the fill after one decision to the fill after the next, before costs."""
    index = data.returns.index
    fills = [index[index.get_loc(d) + 1] for d in days] + [index[-1]]
    out = {}
    for m, f in data.futures.items():
        prices = f.settle.reindex(index).ffill(limit=5)
        out[m] = [prices.at[b, c] / prices.at[a, c] - 1 if isinstance(c := data.chosen.at[d, m], pd.Period) else np.nan
                  for d, a, b in zip(days, fills, fills[1:])]
    return pd.DataFrame(out, index=days)


def random_sharpes(data: Data, reading: str) -> tuple[float, np.ndarray]:
    """Sharpe before costs of the true book, and of books whose sides are dealt at random among the same markets each week."""
    single, weeks = targets(data, "A"), READINGS[reading][1]
    moves = weekly_moves(data, single.index)[single.columns].fillna(0.0).to_numpy()
    scored = (data.chosen.loc[single.index, single.columns].notna().to_numpy()
              & data.scores["hedgers"].loc[data.decided[data.decided >= FIRST].index, single.columns].notna().to_numpy())
    empty = ~single.any(axis=1).to_numpy()

    def ratio(each):
        book = sum(np.vstack([np.zeros((n, each.shape[1])), each[:len(each) - n]]) for n in range(weeks)) / weeks
        got = (book * moves).sum(axis=1)
        return got.mean() / got.std() * np.sqrt(52)

    def dealt(rng):
        order = np.where(scored, rng.random(scored.shape), np.inf).argsort(axis=1)
        each = np.zeros(scored.shape)
        np.put_along_axis(each, order[:, :hg.SIDE], 1 / hg.SIDE, axis=1)
        np.put_along_axis(each, order[:, hg.SIDE:2 * hg.SIDE], -1 / hg.SIDE, axis=1)
        each[empty] = 0.0
        return each
    rng = np.random.default_rng(0)
    return ratio(single.to_numpy()), np.array([ratio(dealt(rng)) for _ in range(RANDOM_BOOKS)])


def after_reports(data: Data) -> pd.DataFrame:
    """The paper's own table: average return of the four bought most less the four sold most, before costs, by days since the report date."""
    index, rows = data.returns.index, []
    prices = {m: f.settle.reindex(index).ffill(limit=5) for m, f in data.futures.items()}
    for report, row in data.scores["hedgers"].iterrows():
        at = index.searchsorted(report, side="right") - 1
        if index[at] < FIRST or not hg.usable(report):
            continue
        chosen = data.chosen.iloc[at]
        row = row[chosen.reindex(row.index).notna()].dropna()
        if len(row) < hg.FEWEST:
            continue
        side = hg.shares(row)
        for name, (a, b) in WINDOWS.items():
            if at + b < len(index):
                got = sum(s * (prices[m].iloc[at + b][chosen[m]] / prices[m].iloc[at + a][chosen[m]] - 1) for m, s in side.items())
                rows.append({"window": name, "report": report, "spread": got})
    table, out = pd.DataFrame(rows).dropna(), []
    for years, part in (("All", table), ("To November 2014", table[table["report"] <= PAPER_END]), ("After", table[table["report"] > PAPER_END])):
        for name in WINDOWS:
            x = part.loc[part["window"] == name, "spread"].to_numpy()
            e, lag = x - x.mean(), 3  # weekly starts overlap in the longest window
            var = (e @ e + 2 * sum((1 - k / (lag + 1)) * (e[k:] @ e[:-k]) for k in range(1, lag + 1))) / len(e) ** 2
            out.append({"years": years, "window": name, "average_percent": x.mean() * 100, "t": x.mean() / np.sqrt(var), "weeks": len(x)})
    return pd.DataFrame(out)


def measure(data: Data, reading: str, stage: str) -> dict:
    # Books formed before 2024 are left out of the check.
    wanted = targets(data, reading, start=FIRST if stage == "build" else pd.Timestamp("2024-01-01"))
    main, double = simulate(data, wanted), simulate(data, wanted, 2.0)
    ratio, low, high = gap.sharpe_range(main.equity)
    parts, base = main.parts(), summary(main.equity)
    return {"reading": reading, "stage": stage, "from": main.equity.index[0].date(), "to": main.equity.index[-1].date(),
            "total_return": base["total_return"], "sharpe": ratio, "low_97.5": low, "high_97.5": high,
            "price_moves": parts["price_moves"] / ACCOUNT, "costs": (parts["fees"] + parts["spread"]) / ACCOUNT,
            "return_double_costs": double.equity.iloc[-1] / ACCOUNT - 1, "return_without_best_month": gap.without_best_month(main.equity),
            "worst_fall": base["worst_fall"], "weeks": len(wanted), "weeks_without_a_new_book": int((~wanted.any(axis=1)).sum())}


def line(name: str, reading: str, equity: pd.Series) -> dict:
    ratio, low, high = gap.sharpe_range(equity)
    return {"reading": reading, "book": name, "total_return": equity.iloc[-1] / equity.iloc[0] - 1, "sharpe": ratio, "low_97.5": low, "high_97.5": high}


def beside(data: Data) -> pd.DataFrame:
    """Shown, not judged. Build years only."""
    energy, rows = list(sg.ENERGY), []
    farm = [m for m in data.futures if m not in energy]
    for reading in READINGS:
        wanted = targets(data, reading)
        main, free = simulate(data, wanted).equity, simulate(data, wanted, 0.0).equity
        rows.append(line("Before any cost", reading, free))
        for name, equity in (("", main), (", before costs", free)):
            day = equity.index.tz_localize(None)
            rows += [line(f"Paper's own years, to October 2014{name}", reading, equity[day < PAPER_END]), line(f"After the paper's data{name}", reading, equity[day >= PAPER_END])]
        rows += [line(n, reading, simulate(data, targets(data, reading, m)).equity) for n, m in (("Energy only", energy), ("Farm only", farm))]
        rows.append(line("Against speculators instead", reading, simulate(data, -targets(data, reading, who="speculators")).equity))
        true, drawn = random_sharpes(data, reading)
        rows.append({"reading": reading, "book": f"Middle of {RANDOM_BOOKS} random rankings, before costs", "sharpe": np.median(drawn)})
        rows.append({"reading": reading, "book": "Share of random rankings beaten, before costs", "sharpe": np.mean(drawn < true)})
    hold = data.chosen.loc[targets(data, "A").index].notna().astype(float)
    rows.append(line("Buy and hold every market, one times the account", "A", simulate(data, hold.div(hold.sum(axis=1), axis=0)).equity))
    return pd.DataFrame(rows)


def years(data: Data) -> pd.DataFrame:
    out = {}
    for reading in READINGS:
        equity = simulate(data, targets(data, reading)).equity
        last = equity.groupby(equity.index.year).last()
        out[reading] = last / last.shift(1, fill_value=ACCOUNT) - 1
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
        write(after_reports(data), "days")
        write(beside(data), "beside")
        write(years(data), "years")


def report() -> None:
    checked = tearsheet.TABLES / f"{NAME}_check.csv"
    opened = set(pd.read_csv(checked)["reading"]) if checked.exists() else set()
    sheets = []
    for reading, (title, _) in READINGS.items():
        data = load(until=None if reading in opened else BUILD_END)
        wanted = targets(data, reading)
        sheets.append(tearsheet.Reading(title, simulate(data, wanted), lines={"Before any cost": simulate(data, wanted, 0.0).equity}))
    tearsheet.save(NAME, "Follow the hedgers: cumulative P&L, share of starting account", sheets, main="After costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=["build", "check", "report"])
    stage = parser.parse_args().stage
    report() if stage == "report" else run(stage)


if __name__ == "__main__":
    main()
