"""Supply gap strategy, in stages. The frozen rule is docs/perps/rules/strategy-supply-gap.md.

python -m perps.strategy_supply_gap agree    do forecasts and curve agree? reads no later return
python -m perps.strategy_supply_gap build    July 2013 to December 2023
python -m perps.strategy_supply_gap check    2024 to 2026; refuses unless the build stage passed
python -m perps.strategy_supply_gap report   statistics table and chart of the stages run
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import balances, config, supply_gap as sg, tearsheet
from perps.backtest import Result
from perps.stats import summary

NAME = "strategy_supply_gap"
FUTURES = config.DATA_DIR / "clean" / "databento" / "farm_energy_settlements.parquet"
FIRST, BUILD_END = pd.Period("2013-07", "M"), pd.Timestamp("2023-12-31")
READINGS = {"A": ("A, held one month", 1), "B": ("B, held three months", 3)}
SCORES = {"gap": "Supply gap", "ours": "Forecasts alone", "theirs": "Curve and move alone"}
LOW_TAIL = 1.25  # percent, each side: a 97.5% range, for two readings
ACCOUNT = 10_000.0
EPISODES = [("Oil glut 2015", ["CL", "BZ"], "2015-01", "2015-12", -1), ("Oil glut spring 2020", ["CL", "BZ"], "2020-03", "2020-06", -1),
            ("Oil tightness 2022", ["CL", "BZ", "HO"], "2022-01", "2022-12", 1), ("Gas glut 2020", ["NG"], "2020-03", "2020-10", -1),
            ("Gas tightness 2021-22", ["NG"], "2021-07", "2022-08", 1), ("Gas glut 2023", ["NG"], "2023-01", "2023-12", -1),
            ("Corn and soybeans 2021", ["ZC", "ZS"], "2021-01", "2021-08", 1), ("Wheat 2022", ["ZW", "KE"], "2022-03", "2022-09", 1),
            ("Hogs 2014", ["HE"], "2014-03", "2014-08", 1)]


@dataclass
class Data:
    futures: dict[str, sg.Futures]
    chosen: pd.DataFrame  # contract picked at each month end, carried forward: day x market
    returns: pd.DataFrame  # daily, chained
    scores: dict[str, pd.DataFrame]  # month x market: gap, ours, theirs
    parts: dict[str, pd.DataFrame]


def futures() -> dict[str, sg.Futures]:
    rows = pd.read_parquet(FUTURES)
    out = {}
    for market, g in rows.groupby("market"):
        g = g.assign(contract=pd.PeriodIndex(g["contract"], freq="M"))
        table = g.pivot(index="day", columns="contract", values="price").sort_index()
        out[market] = sg.Futures(table, g.drop_duplicates("contract").set_index("contract")["last_day"])
    return out


def load(book: dict[str, sg.Futures] | None = None, view=None) -> Data:
    book = book or futures()
    ours, parts = view or sg.view(pd.read_parquet(balances.CLEAN), pd.read_parquet(balances.CROP_CLEAN))
    curve, move, returns, chosen = {}, {}, {}, {}
    for market, f in book.items():
        p, returns[market], chosen[market] = sg.market_parts(f)
        curve[market], move[market] = p["curve"], p["move"]
    theirs = (sg.standardize(pd.DataFrame(curve)) + sg.standardize(pd.DataFrame(move))) / 2
    ours = ours.reindex(columns=list(book))
    ours, theirs = ours.align(theirs, join="inner")
    ready = ours.notna() & theirs.notna()
    ours, theirs = ours.where(ready), theirs.where(ready)
    return Data(book, pd.DataFrame(chosen).ffill(), pd.DataFrame(returns).sort_index(), {"gap": sg.gap(ours, theirs), "ours": ours, "theirs": theirs}, parts)


def targets(data: Data, score: str, months_held: int, markets=None, until: pd.Timestamp | None = None) -> pd.DataFrame:
    """Share of the account wanted in each market, by decision day."""
    table = data.scores[score]
    table = table if markets is None else table[markets]
    rows = {}
    for day in sg.month_ends(data.returns.index):
        month = day.to_period("M")
        # A position decided at the end of June is the first of July.
        if month < FIRST - 1 or month not in table.index or (until is not None and day > until):
            continue
        row = table.loc[month].dropna()
        if len(row) >= (sg.FEWEST if markets is None else 2):
            side = sg.sides(row) if markets is None else np.sign(row - row.median()).pipe(lambda s: s[s != 0])
            rows[day] = sg.weights(side, data.returns.loc[:day])
    each = pd.DataFrame(rows).T.reindex(columns=table.columns).fillna(0.0)
    return sum(each.shift(n).fillna(0.0) for n in range(months_held)) / months_held


def simulate(data: Data, wanted: pd.DataFrame, cost: float = 1.0, end: pd.Timestamp | None = None, contracts=sg.CONTRACTS) -> Result:
    """Fill at the settlement after each decision, whole book, rolls included. Fractions of a contract are allowed."""
    days = data.returns.index
    days = days[days >= wanted.index[0]]
    days = days if end is None else days[days <= end]
    prices = {m: data.futures[m].settle.reindex(days.union(data.futures[m].settle.index)).ffill(limit=5) for m in wanted.columns}
    equity, held, fills, curve, moves = ACCOUNT, {}, [], {days[0]: ACCOUNT}, 0.0
    decided = set(wanted.index)
    for before, day in zip(days, days[1:]):
        for m, (contract, size) in held.items():
            gain = size * (prices[m].at[day, contract] - prices[m].at[before, contract]) * contracts[m][1]
            equity, moves = equity + gain, moves + gain
        if before in decided:
            size_on = equity
            for m, share in wanted.loc[before].items():
                step, dollars = contracts[m]
                old, had = held.get(m, (None, 0.0))
                new = data.chosen.at[before, m] if share else old
                price = prices[m].at[day, new] if new is not None else np.nan
                want = share * size_on / (price * dollars) if share else 0.0
                trades = [(old, -had), (new, want)] if new != old else [(new, want - had)]
                for contract, quantity in trades:
                    if contract is None or abs(quantity) < 1e-12:
                        continue
                    fee, spread = abs(quantity) * sg.FEE * cost, abs(quantity) * step * dollars * cost
                    equity -= fee + spread
                    fills.append({"time": day, "market": m, "quantity": quantity * dollars, "mid": prices[m].at[day, contract], "fee": fee,
                                  "spread": spread, "slippage": 0.0, "reason": "roll" if new != old and had and want else "signal"})
                held[m] = (new, want)
            held = {m: h for m, h in held.items() if h[1]}
        curve[day] = equity
    stamp = lambda index: pd.DatetimeIndex(index).tz_localize("UTC") + pd.Timedelta(hours=21)
    fills = pd.DataFrame(fills)
    fills["time"] = stamp(fills["time"])
    line = pd.Series(curve)
    line.index = stamp(line.index)
    return Result(line, fills, pd.DataFrame({"time": pd.DatetimeIndex([], tz="UTC"), "market": [], "paid": []}), moves, 0, list(wanted.columns))


def sharpe_range(equity: pd.Series, tail: float = LOW_TAIL, draws: int = 10_000, seed: int = 0) -> tuple[float, float, float]:
    """Yearly Sharpe of monthly returns; whole quarters are resampled, since reading B holds that long."""
    monthly = equity.groupby(equity.index.tz_localize(None).to_period("M")).last().pct_change().dropna()
    quarters = [g.to_numpy() for _, g in monthly.groupby(monthly.index.asfreq("Q"))]
    sums = np.array([[len(q), q.sum(), (q**2).sum()] for q in quarters])
    picks = np.random.default_rng(seed).integers(0, len(sums), (draws, len(sums)))
    n, total, squares = sums[picks].sum(axis=1).T
    drawn = total / n / np.sqrt(squares / n - (total / n) ** 2) * np.sqrt(12)
    return float(monthly.mean() / monthly.std() * np.sqrt(12)), *map(float, np.percentile(drawn, [tail, 100 - tail]))


def without_best_month(equity: pd.Series) -> float:
    monthly = equity.groupby(equity.index.tz_localize(None).to_period("M")).last().pct_change().dropna()
    return float((1 + monthly.drop(monthly.idxmax())).prod() - 1)


def agree(data: Data) -> pd.DataFrame:
    ours, theirs = data.scores["ours"].loc[FIRST - 1:], data.scores["theirs"].loc[FIRST - 1:]
    both = pd.DataFrame({"ours": ours.stack(), "theirs": theirs.stack()}).dropna()
    rows = [{"check": "correlation of forecasts and market, all markets", "value": both.corr().iloc[0, 1], "mark": 0.2}]
    rows += [{"check": f"  {m}", "value": ours[m].corr(theirs[m]), "mark": np.nan} for m in ours]
    right = []
    for name, markets, a, b, sign in EPISODES:
        value = ours.loc[a:b, markets].mean().mean()
        right.append(value * sign > 0)
        rows.append({"check": name, "value": value, "mark": sign})
    rows.append({"check": "share of episodes with the right sign", "value": np.mean(right), "mark": 0.7})
    return pd.DataFrame(rows)


def measure(data: Data, reading: str, stage: str) -> dict:
    months = READINGS[reading][1]
    end = BUILD_END if stage == "build" else None
    wanted = targets(data, "gap", months, until=end)
    if stage == "check":
        # Books formed before 2024 carry over, but only 2024 on is judged.
        wanted = wanted.loc[wanted.index >= pd.Timestamp("2023-12-01")]
    main, double = simulate(data, wanted, end=end), simulate(data, wanted, cost=2.0, end=end)
    ratio, low, high = sharpe_range(main.equity)
    parts, base = main.parts(), summary(main.equity)
    return {"reading": reading, "stage": stage, "from": main.equity.index[0].date(), "to": main.equity.index[-1].date(),
            "total_return": base["total_return"], "sharpe": ratio, "low_97.5": low, "high_97.5": high,
            "price_moves": parts["price_moves"] / ACCOUNT, "costs": (parts["fees"] + parts["spread"]) / ACCOUNT,
            "return_double_costs": double.equity.iloc[-1] / ACCOUNT - 1, "return_without_best_month": without_best_month(main.equity),
            "worst_fall": base["worst_fall"], "months": len(wanted)}


def passed(row: dict) -> bool:
    if row["stage"] == "build":
        return row["low_97.5"] > 0 and row["return_double_costs"] > 0
    return row["total_return"] > 0 and row["return_without_best_month"] > 0


def beside(data: Data, stage: str) -> pd.DataFrame:
    """Shown, not judged."""
    end = BUILD_END if stage == "build" else None
    energy, farm = list(sg.ENERGY), [m for m in data.scores["gap"] if m not in sg.ENERGY]
    rows = []
    for reading, (_, months) in READINGS.items():
        for score, markets, name in [("ours", None, "Forecasts alone"), ("theirs", None, "Curve and move alone"),
                                     ("gap", energy, "Gap, energy only"), ("gap", farm, "Gap, farm only")]:
            equity = simulate(data, targets(data, score, months, markets, end), end=end).equity
            ratio, low, high = sharpe_range(equity)
            rows.append({"reading": reading, "book": name, "total_return": equity.iloc[-1] / ACCOUNT - 1, "sharpe": ratio, "low_97.5": low, "high_97.5": high})
    return pd.DataFrame(rows)


def held_fixed(data: Data, end: pd.Timestamp | None) -> pd.DataFrame:
    """Next one and three months' return on each score, across markets month by month (Fama-MacBeth)."""
    vol = data.returns.rolling(sg.VOL_DAYS).std() * np.sqrt(21)
    ends = [d for d in sg.month_ends(data.returns.index) if d.to_period("M") >= FIRST - 1 and (end is None or d <= end)]
    log = np.log1p(data.returns.fillna(0.0)).cumsum()
    where = {d: data.returns.index.get_loc(d) for d in ends}
    rows = []
    for ahead in (1, 3):
        for name, columns in {"forecasts, curve and move held fixed": ["ours", "theirs"], "level and revision": ["level", "revision"],
                              "supply and demand parts, crops": ["supply", "demand"]}.items():
            slopes = []
            for d in ends:
                stop = where[d] + 1 + 21 * ahead
                if stop >= len(log) or (end is not None and log.index[stop] > end):
                    continue
                y = (log.iloc[stop] - log.iloc[where[d] + 1]) / vol.loc[d]
                x = pd.DataFrame({c: (data.scores[c].loc[d.to_period("M")] if c in data.scores else
                                      pd.Series({m: p[c].get(d.to_period("M")) for m, p in data.parts.items() if c in p}, dtype=float)) for c in columns})
                both = x.assign(y=y).dropna()
                if len(both) >= len(columns) + 3:
                    fit = np.linalg.lstsq(np.column_stack([np.ones(len(both)), both[columns]]), both["y"], rcond=None)[0]
                    slopes.append(fit[1:])
            table = np.array(slopes)
            for i, c in enumerate(columns):
                s = table[:, i] - table[:, i].mean()
                lag = ahead - 1
                var = (s @ s + 2 * sum((1 - k / (lag + 1)) * (s[k:] @ s[:-k]) for k in range(1, lag + 1))) / len(s) ** 2
                rows.append({"months_ahead": ahead, "regression": name, "score": c, "effect_in_sd": table[:, i].mean(),
                             "t": table[:, i].mean() / np.sqrt(var), "months": len(s)})
    return pd.DataFrame(rows)


def write(table: pd.DataFrame, part: str) -> None:
    table.round(4).to_csv(tearsheet.TABLES / f"{NAME}_{part}.csv", index=False)
    print(table.round(3).to_string(index=False), "\n")


def run(stage: str) -> None:
    file = tearsheet.TABLES / f"{NAME}_{stage}.csv"
    readings = list(READINGS)
    if stage == "check":
        before = pd.read_csv(tearsheet.TABLES / f"{NAME}_build.csv")
        readings = list(before.loc[before["passed"], "reading"])
        if not readings:
            raise SystemExit("No reading passed the build stage, so 2024 on stays closed.")
    data = load()
    rows = [measure(data, r, stage) for r in readings]
    write(pd.DataFrame([{**r, "passed": passed(r)} for r in rows]), stage)
    if stage == "build":
        write(beside(data, stage), "beside")
        write(held_fixed(data, BUILD_END), "regressions")
    print("written", file)


def report() -> None:
    data = load()
    checked = tearsheet.TABLES / f"{NAME}_check.csv"
    opened = set(pd.read_csv(checked)["reading"]) if checked.exists() else set()
    sheets = []
    for reading, (title, months) in READINGS.items():
        end = None if reading in opened else BUILD_END
        lines = {SCORES[s]: simulate(data, targets(data, s, months, until=end), end=end).equity for s in ("ours", "theirs")}
        sheets.append(tearsheet.Reading(title, simulate(data, targets(data, "gap", months, until=end), end=end), lines=lines))
    tearsheet.save(NAME, "Supply gap: cumulative P&L, share of starting account", sheets, main="Supply gap")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=["agree", "build", "check", "report"])
    stage = parser.parse_args().stage
    if stage == "agree":
        write(agree(load()), "agree")
    elif stage == "report":
        report()
    else:
        run(stage)


if __name__ == "__main__":
    main()
