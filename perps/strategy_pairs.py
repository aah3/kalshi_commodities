"""Test of pairs trading by cointegration and copula. Stages: build, check, final, links, report.

See docs/perps/rules/strategy-pairs.md.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import carry, config, load, pairs, tearsheet, trend
from perps.backtest import Config, Market, Result, run
from perps.stats import best_of_many, by_period, daily_returns, part, sharpe, summary
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END, active, measure, without_best_month
from perps.strategy_gold_silver import grown

NAME = "strategy_pairs"
TABLES = config.REPORT_DIR / "tables"
DRAWS = 200
GROUPS = {"wti-brent": ["wti-brent"], "gold-silver": ["gold-silver"], "all five": list(pairs.PAIRS),
          "three energy": ["wti-brent", "gasoline-wti", "diesel-wti"]}
# Rule Q came after the first six; metals and crypto have no curve, so it is energy only.
READINGS = {f"{m} {g}": (m, g) for m, groups in (("I", list(GROUPS)[:3]), ("U", list(GROUPS)[:3]), ("Q", ["wti-brent", "three energy"]))
            for g in groups}
TITLES = {"three energy": "three energy pairs", "wti-brent": "WTI against Brent", "gold-silver": "gold against silver", "all five": "all five pairs"}
TRADE_COLUMNS = ["pair", "decided", "ended", "side", "days", "return", "still_open"]


class Prices:
    """Daily prices of the markets in some pairs. Nothing from a later stage is loaded."""

    def __init__(self, names: list[str], stage: str):
        self.markets = list(dict.fromkeys(m for n in names for m in pairs.PAIRS[n]))
        self.curves = {m: carry.until(carry.curve(m), STAGE_END[stage]) for m in self.markets if m in carry.ROOTS}
        self.days = {}
        for m in self.markets:
            days = self.curves[m].days if m in self.curves else trend.days_for(m)
            self.days[m] = days[days["end"] < STAGE_END[stage]].reset_index(drop=True)
        self.close = pd.DataFrame({m: d.set_index("end")["close"] for m, d in self.days.items()})

    def signal(self, method: str, name: str) -> pd.DataFrame:
        """The prices a method reads for one pair."""
        markets = list(pairs.PAIRS[name])
        if method != "Q":
            return self.close[markets]
        return pd.DataFrame({m: pairs.quoted(settlements(m), self.curves[m].decisions["next"]) for m in markets}).reindex(self.close.index)

    def market(self, ticker: str, wanted: pd.Series, funding: str, rolls: bool) -> Market:
        if ticker not in self.curves:
            return trend.market_for(ticker, self.days[ticker], funding)
        curve = self.curves[ticker]
        if not rolls:
            curve = carry.Curve(curve.days.assign(roll=False), curve.decisions, curve.slope, curve.gaps)
        side = np.sign(wanted.reindex(self.days[ticker]["end"])).ffill().fillna(0.0)
        market = carry.market(ticker, curve, side)
        if funding == "stressed":
            market.funding = pd.DataFrame({"time": self.days[ticker]["end"], "rate": load.stress_rate(ticker), "against": True})
        return market

    def simulate(self, targets: pd.DataFrame, funding: str = "source", cost: float = 1.0, rolls: bool = True) -> Result:
        return run({m: self.market(m, targets[m], funding, rolls) for m in targets}, targets, Config(cost_multiplier=cost))


def settlements(ticker: str) -> pd.DataFrame:
    """A row per day, a column per contract, stamped like the daily candles."""
    folder, root = load.CLEAN / "databento", carry.ROOTS[ticker]
    spans, _ = carry.contract_calendar(json.loads((folder / "symbology.json").read_text()), root)
    table = carry.by_contract(pd.read_parquet(folder / "settlements.parquet"), spans, "price")
    return table.set_axis(table.index.tz_localize("UTC") + pd.Timedelta(hours=trend.DAY_END))


_weights_cache: dict = {}


def tables_for(method: str, names: list[str], prices: Prices, stage: str) -> dict[str, pd.DataFrame]:
    for n in names:
        if (method, n, stage) not in _weights_cache:
            _weights_cache[method, n, stage] = pairs.weights(method, prices.signal(method, n))
    return {n: _weights_cache[method, n, stage][0] for n in names}


def _fit(args):
    return pairs.weights(*args)


def fit_all(readings: list[str], stage: str, pool) -> None:
    """Fit every book once, in parallel: the copulas take a minute or two one by one."""
    names = list(dict.fromkeys(n for r in readings for n in GROUPS[READINGS[r][1]]))
    methods = list(dict.fromkeys(READINGS[r][0] for r in readings))
    prices = Prices(names, stage)
    jobs = [(m, n) for m in sorted(methods, reverse=True) for n in names
            if any(READINGS[r][0] == m and n in GROUPS[READINGS[r][1]] for r in readings)]
    done = pool.map(_fit, [(m, prices.signal(m, n)) for m, n in jobs])
    _weights_cache.update({(m, n, stage): d for (m, n), d in zip(jobs, done, strict=True)})


def trades(name: str, equity: pd.Series, weight: pd.DataFrame) -> pd.DataFrame:
    """One row per bet on a pair, both legs together, with the pair traded alone."""
    rows, run_of = [], pairs.spells(weight)
    for _, days in weight.groupby(run_of):
        side = np.sign(days.iloc[0, 0].round(12))
        if not side:
            continue
        start = max(equity.index.searchsorted(days.index[0], "right") - 1, 0)
        after = weight.index.searchsorted(days.index[-1], "right")
        closed = after < len(weight)
        flips = closed and weight.iloc[after, 0].round(12) != 0
        until = weight.index[after] if closed else equity.index[-1]
        # The order to close fills in the next candle.
        end = min(equity.index.searchsorted(until, "right") - 1 + (closed and not flips), len(equity) - 1)
        rows.append({"pair": name, "decided": days.index[0].date(), "ended": equity.index[end].date(),
                     "side": "long first" if side > 0 else "long second",
                     "days": (equity.index[end] - equity.index[start]) / pd.Timedelta(days=1),
                     "return": equity.iloc[end] / equity.iloc[start] - 1, "still_open": not closed})
    return pd.DataFrame(rows, columns=TRADE_COLUMNS)


def _draw(args) -> float:
    prices, tables, seed, start = args
    table = pairs.targets({n: pairs.random_side(t, seed * 100 + i) for i, (n, t) in enumerate(tables.items())})
    return sharpe(daily_returns(part(active(prices.simulate(table), table), start)), draws=1)[0]


def evaluate(reading: str, stage: str, pool) -> tuple[dict, list[dict], pd.Series, pd.DataFrame]:
    method, group = READINGS[reading]
    names = GROUPS[group]
    prices = Prices(names, stage)
    tables = tables_for(method, names, prices, stage)
    table = pairs.targets(tables)
    start = None if stage == "build" else CHECK_FROM

    def result(wanted=table, **options) -> float:
        return grown(part(active(prices.simulate(wanted, **options), wanted), start))

    main = prices.simulate(table)
    equity, p = part(active(main, table), start), main.parts()
    row = {"reading": reading, "stage": stage, "from": equity.index[0].date(), "to": equity.index[-1].date(),
           "orders": len(main.fills), "liquidations": main.liquidations, **measure(equity)}
    costs = p["fees"] + p["spread"]
    if stage == "build":
        row |= {"price_moves": p["price_moves"], "costs": costs, "gain_over_cost": p["price_moves"] / costs if costs else np.nan}
    row["share_of_costs_from_rolls"] = main.fills.loc[main.fills["reason"] == "roll", ["fee", "spread"]].sum().sum() / costs if costs else np.nan
    row |= {"return_1.5x_costs": result(cost=1.5), "return_no_costs": result(cost=1e-9), "return_no_roll_costs": result(rolls=False),
            "return_stressed_funding": result(funding="stressed"), "return_without_best_month": without_best_month(equity)}
    bets, alone = [], {}
    for n in names:
        one = {n: tables[n]}
        single = active(prices.simulate(pairs.targets(one)), pairs.targets(one))
        alone[n] = part(single, start)
        found = trades(n, single, tables[n])
        bets.append(found if start is None else found[pd.to_datetime(found["decided"], utc=True) >= start])
    bets = pd.concat(bets, ignore_index=True)
    won = bets["return"] > 0
    row |= {"trades": len(bets), "trades_won": won.mean(), "average_win": bets.loc[won, "return"].mean(),
            "average_loss": bets.loc[~won, "return"].mean(), "best_trade": bets["return"].max(), "worst_trade": bets["return"].min(),
            "median_days": bets["days"].median()}
    if len(names) > 1:
        left_out = {n: result(pairs.targets({k: v for k, v in tables.items() if k != n})) for n in names}
        row |= {"worst_left_out": min(left_out, key=left_out.get), "return_worst_left_out": min(left_out.values())}
        row |= {f"alone_{n}": grown(e) for n, e in alone.items()}
        row |= {f"alone_{n}_sharpe": summary(e)["sharpe"] for n, e in alone.items()}
    else:
        row["return_without_best_trade"] = (1 + grown(equity)) / (1 + bets["return"].max()) - 1 if len(bets) else np.nan
    others = list(pool.map(_draw, [(prices, tables, s, start) for s in range(DRAWS)], chunksize=5))
    row |= {"random_sharpe_median": np.nanmedian(others), "random_beaten_pct": np.mean([row["sharpe"] > s for s in others]) * 100}
    if stage == "final":
        row |= {"return_2024_2025": grown(part(equity, None, FINAL_FROM)), "return_2026": grown(part(equity, FINAL_FROM))}
    periods = [{"reading": reading, "stage": stage, "period": str(k), "return": v}
               for k, v in by_period(equity, "Y" if stage == "build" else "Q").items()]
    return row, periods, daily_returns(equity).rename(reading), bets.assign(reading=reading)


# The last stage each reading reached.
REACHED = {**dict.fromkeys(READINGS, "build"), "I gold-silver": "check", "Q wti-brent": "check", "Q three energy": "final"}


def report() -> None:
    """Statistics and charts of what was already opened. Runs no new stage."""
    with ProcessPoolExecutor() as pool:
        for stage in dict.fromkeys(REACHED.values()):
            fit_all([r for r, s in REACHED.items() if s == stage], stage, pool)
    for method, title in pairs.METHODS.items():
        sheet = []
        for reading, stage in REACHED.items():
            if READINGS[reading][0] != method:
                continue
            names = GROUPS[READINGS[reading][1]]
            prices = Prices(names, stage)
            table = pairs.targets(tables_for(method, names, prices, stage))
            result = prices.simulate(table)
            lines = {"Before costs": active(prices.simulate(table, cost=1e-9), table),
                     "Without roll costs, as a perp": active(prices.simulate(table, rolls=False), table)}
            sheet.append(tearsheet.Reading(f"{title}, {TITLES[READINGS[reading][1]]}", result, active(result, table),
                                           None if stage == "build" else CHECK_FROM, lines, paired=True))
        name = f"{NAME}_{title.lower().replace(' ', '_')}"
        table = tearsheet.save(name, f"{title} pairs trading: cumulative P&L, share of starting account", sheet, main="Net of all costs")
        print(tearsheet.markdown(table))


def fits(stage: str) -> pd.DataFrame:
    """One row per book: is the pair linked, which copula fits, did it trade."""
    return pd.concat([d[1].assign(method=m, pair=n) for (m, n, s), d in _weights_cache.items() if s == stage], ignore_index=True)


def links() -> pd.DataFrame:
    """Before 2024, for explanation only: how tied each pair is, and where rule Q's price gains went.

    chained is what holding and rolling earns; quoted is the price on the screen. The gains are
    sums of daily moves at the weights held, before costs.
    """
    prices, rows = Prices(list(pairs.PAIRS), "build"), []
    for name, markets in pairs.PAIRS.items():
        energy = all(m in carry.ROOTS for m in markets)
        moves = {}
        for kind in ("chained", "quoted") if energy else ("chained",):
            series = prices.signal("Q" if kind == "quoted" else "I", name).dropna()
            link = pairs.fit_link(series)
            gap = link.gap(series)
            row = {"pair": name, "prices": kind, "days": len(series), "hedge": link.hedge, "pvalue": link.pvalue,
                   "half_life_days": np.log(0.5) / np.log(np.polyfit(gap[:-1], gap[1:], 1)[0])}
            if energy:
                if not moves:
                    moves["held"] = pairs.weights("Q", prices.signal("Q", name))[0]
                # Decided one day, traded at the next settlement, earning from the day after.
                row["rule_q_gain"] = (moves["held"].shift(2) * series.pct_change()).sum().sum()
            rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGE_END, "links", "report"])
    parser.add_argument("--readings", nargs="+", choices=list(READINGS), default=list(READINGS), help="readings still alive")
    args = parser.parse_args()
    if args.stage == "report":
        report()
        return
    if args.stage == "links":
        table = links()
        table.round(4).to_csv(TABLES / f"{NAME}_links.csv", index=False)
        print(table.round(3).to_string())
        return
    with ProcessPoolExecutor() as pool:
        fit_all(args.readings, args.stage, pool)
        done = [evaluate(reading, args.stage, pool) for reading in args.readings]
    table = pd.DataFrame([d[0] for d in done])
    chances = best_of_many(pd.concat([d[2] for d in done], axis=1).fillna(0.0), tries=len(READINGS))
    table["chance_if_no_edge"] = chances.to_numpy()
    periods, bets = pd.DataFrame([p for d in done for p in d[1]]), pd.concat([d[3] for d in done])
    # Rule Q was added later and has its own files, so the first six stay as they were.
    name = f"{NAME}_quoted" if all(r[0] == "Q" for r in args.readings) else NAME
    out = [("", table), ("_periods", periods), ("_trades", bets)]
    if args.stage == "build":
        out.append(("_fits", fits("build")))
    for suffix, frame in out:
        frame.round(4).to_csv(TABLES / f"{name}_{args.stage}{suffix}.csv", index=False)
    print(table.round(3).T.to_string())
    print(periods.pivot(index="period", columns="reading", values="return").round(3).to_string())


if __name__ == "__main__":
    main()
