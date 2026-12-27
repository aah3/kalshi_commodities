"""Test of moving average crossovers with and without RSI. Stages: build, check, final, explain, report.

See docs/perps/rules/strategy-crossover.md.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import config, crossover, tearsheet, trend
from perps.backtest import Config, Result, random_direction, run
from perps.stats import (
    best_of_many,
    by_period,
    count_weeks,
    daily_returns,
    few_weeks_range,
    part,
    sharpe,
    summary,
    trade_table,
    weekly_range,
)
from perps.strategy1 import CHECK_FROM, DRAWS, FINAL_FROM, STAGE_END, measure, without_best_month

NAME = "strategy_crossover"
TABLES = config.REPORT_DIR / "tables"
READINGS = {f"{r} {g}": (r, g) for g in crossover.GROUPS for r in crossover.RULES}
REACHED = {r: "check" if r in ("M energy", "C energy", "L energy") else "build" for r in READINGS}  # last stage opened
PAIRS = [(5, 20), (10, 30), (10, 50), (20, 50), (20, 100), (50, 100), (50, 200)]
LATE = (0, 5, 10, 20)
FREE = 1e-9


class Test:
    """One reading. No price from a later stage is loaded."""

    def __init__(self, rule: str, markets: list[str], stage: str, prices=None, **options):
        self.prices = prices or crossover.Prices(markets, STAGE_END[stage])
        self.days = {t: self.prices.days[t] for t in markets}
        self.sides = {t: crossover.position(self.prices.close(t), rule, **options) for t in markets}
        self.table = crossover.targets(self.sides, self.days)

    def simulate(self, table=None, cost: float = 1.0, funding: str = "zero", markets=None) -> Result:
        table, markets = self.table if table is None else table, markets or list(self.sides)
        built = {t: self.prices.market(t, self.sides[t], funding) for t in markets}
        return run(built, table[markets].dropna(how="all"), Config(cost_multiplier=cost))

    def without(self, market: str) -> Result:
        rest = {t: s for t, s in self.sides.items() if t != market}
        return self.simulate(crossover.targets(rest, self.days), markets=list(rest))

    def held(self) -> Result:
        """Always long at the same risk, resized once a month."""
        ones = {t: pd.Series(1.0, s.index) for t, s in self.sides.items()}
        vol = pd.DataFrame({t: trend.yearly_vol(self.prices.close(t), trend.VOL_DAYS) for t in ones}).ffill(limit=5)
        table = (trend.RISK / vol).div(vol.notna().sum(axis=1), axis=0)
        month = table.index.tz_localize(None).to_period("M")
        table = table[np.r_[month[1:] != month[:-1], False]].dropna(how="all")
        built = {t: self.prices.market(t, s) for t, s in ones.items()}
        return run(built, table, Config())


def grown(equity: pd.Series) -> float:
    return equity.iloc[-1] / equity.iloc[0] - 1


def _draw(args) -> float:
    test, seed, start = args
    flipped = random_direction(test.table.ffill().fillna(0.0), seed)
    flipped = flipped.where(flipped.ne(flipped.shift()))  # an unchanged share means no order
    return sharpe(daily_returns(part(test.simulate(flipped).equity, start)), draws=1)[0]


def begin(test: Test, stage: str) -> pd.Timestamp:
    return test.table.index[0] if stage == "build" else CHECK_FROM


def evaluate(reading: str, stage: str, pool) -> tuple[dict, list[dict], pd.Series, pd.DataFrame]:
    rule, group = READINGS[reading]
    test = Test(rule, crossover.GROUPS[group], stage)
    main, start = test.simulate(), begin(test, stage)
    equity, p = part(main.equity, start), main.parts()
    trades = trade_table(main)
    trades = trades[trades["opened"] >= start]
    low, high = weekly_range(trades, "opened", "net_bp")
    row = {"reading": reading, "stage": stage, "from": equity.index[0].date(), "to": equity.index[-1].date(),
           "trades": len(trades), "win_rate": (trades["net_bp"] > 0).mean(), "gross_bp": trades["gross_bp"].mean(),
           "cost_bp": trades["cost_bp"].mean(), "net_bp": trades["net_bp"].mean(), "net_bp_low95": low,
           "net_bp_high95": high, "liquidations": main.liquidations, **measure(equity)}
    if stage == "build":
        row["gain_over_cost"] = p["price_moves"] / (p["fees"] + p["spread"])

    def total(**options) -> float:
        return grown(part(test.simulate(**options).equity, start))

    left_out = {t: grown(part(test.without(t).equity, start)) for t in test.sides}
    others = list(pool.map(_draw, [(test, s, start) for s in range(DRAWS)], chunksize=10))
    row |= {"return_1.5x_costs": total(cost=1.5), "return_no_costs": total(cost=FREE),
            "return_stressed_funding": total(funding="stressed"), "return_without_best_month": without_best_month(equity),
            "worst_left_out": min(left_out, key=left_out.get), "return_worst_left_out": min(left_out.values()),
            "random_sharpe_median": np.nanmedian(others),
            "random_beaten_pct": np.mean([row["sharpe"] > s for s in others]) * 100}
    if stage == "final":
        row |= {"return_2024_2025": grown(part(equity, None, FINAL_FROM)), "return_2026": grown(part(equity, FINAL_FROM))}
    periods = [{"reading": reading, "stage": stage, "period": str(k), "return": v}
               for k, v in by_period(equity, "Y" if stage == "build" else "Q").items()]
    return row, periods, daily_returns(equity).rename(reading), trades.assign(reading=reading)


def sharpe_gap(new: pd.Series, base: pd.Series, draws: int = 5000, seed: int = 0) -> tuple[float, float, float]:
    """Sharpe ratio of one rule less another's, with a 95% range from drawing the same weeks for both."""
    both = pd.concat([new, base], axis=1, sort=True).fillna(0.0)
    weeks = both.index.tz_localize(None).to_period("W")
    values = both.to_numpy()
    sums = pd.DataFrame(np.column_stack([np.ones(len(both)), values, values**2])).groupby(np.asarray(weeks)).sum().to_numpy()

    def gap(total):
        n = total[..., :1]
        mean, square = total[..., 1:3] / n, total[..., 3:5] / n
        ratio = mean / np.sqrt(square - mean**2) * np.sqrt(365.25)
        return ratio[..., 0] - ratio[..., 1]

    picks = np.random.default_rng(seed).integers(0, len(sums), (draws, len(sums)))
    point = float(gap(sums.sum(axis=0)))
    return point, *few_weeks_range(gap(sums[picks].sum(axis=1)), point, count_weeks(both.index))


def stage(name: str, readings: list[str]) -> None:
    with ProcessPoolExecutor() as pool:
        done = [evaluate(r, name, pool) for r in readings]
    table = pd.DataFrame([d[0] for d in done])
    returns = {d[2].name: d[2] for d in done}
    table["chance_if_no_edge"] = best_of_many(pd.concat(returns.values(), axis=1, sort=True).fillna(0.0),
                                              tries=len(READINGS)).to_numpy()
    gaps = []
    for r in readings:
        base = f"M {READINGS[r][1]}"
        if r != base and base in returns:
            point, low, high = sharpe_gap(returns[r], returns[base])
            gaps.append({"reading": r, "stage": name, "sharpe_gap": point, "low95": low, "high95": high})
    periods = pd.DataFrame([p for d in done for p in d[1]])
    table.round(4).to_csv(TABLES / f"{NAME}_{name}.csv", index=False)
    periods.round(4).to_csv(TABLES / f"{NAME}_{name}_periods.csv", index=False)
    pd.DataFrame(gaps).round(4).to_csv(TABLES / f"{NAME}_{name}_rsi.csv", index=False)
    pd.concat([d[3] for d in done]).to_csv(TABLES / f"{NAME}_{name}_trades.csv", index=False, float_format="%.4f")
    print(table.round(3).T.to_string())
    print(pd.DataFrame(gaps).round(3).to_string())
    print(periods.pivot(index="period", columns="reading", values="return").round(3).to_string())


# Information only, before 2024. Nothing here decides anything.

def _line(args) -> dict:
    label, rule, markets, options = args
    test = Test(rule, markets, "build", **options)
    result = test.simulate()
    equity = part(result.equity, begin(test, "build"))
    s, p, trades = summary(equity), result.parts(), trade_table(result)
    return {**label, "trades": len(trades), "win_rate": (trades["net_bp"] > 0).mean(), "gain_over_cost":
            p["price_moves"] / (p["fees"] + p["spread"]), **{k: s[k] for k in ("total_return", "return_a_year", "sharpe",
            "sharpe_low95", "sharpe_high95", "worst_fall")}}


def explain() -> None:
    every = crossover.GROUPS["all ten"]
    jobs = {
        "markets": [({"market": t, "rule": r}, r, [t], {}) for t in every for r in crossover.RULES],
        "averages": [({"group": g, "fast": f, "slow": s}, "M", m, {"fast": f, "slow": s})
                     for g, m in crossover.GROUPS.items() for f, s in PAIRS],
        "late": [({"group": g, "days_late": n}, "M", m, {"late": n}) for g, m in crossover.GROUPS.items() for n in LATE],
    }
    with ProcessPoolExecutor() as pool:
        for name, work in jobs.items():
            table = pd.DataFrame(list(pool.map(_line, work)))
            table.round(4).to_csv(TABLES / f"{NAME}_{name}.csv", index=False)
            print(table.round(3).to_string())


def report() -> None:
    """Statistics and charts of what was already opened. Runs no new stage."""
    for group in crossover.GROUPS:
        sheet = []
        for reading, reached in REACHED.items():
            rule, its_group = READINGS[reading]
            if its_group != group:
                continue
            test = Test(rule, crossover.GROUPS[group], reached)
            result = test.simulate()
            start = test.table.index[0]
            lines = {"Before costs": part(test.simulate(cost=FREE).equity, start),
                     "Always long at the same risk": part(test.held().equity, start)}
            sheet.append(tearsheet.Reading(crossover.RULES[rule], result, part(result.equity, start),
                                           None if reached == "build" else CHECK_FROM, lines))
        table = tearsheet.save(f"{NAME}_{group.replace(' ', '_')}",
                               f"Moving average crossover, {group}: cumulative P&L, share of starting account",
                               sheet, main="Net of all costs")
        print(tearsheet.markdown(table))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGE_END, "explain", "report"])
    parser.add_argument("--readings", nargs="+", choices=list(READINGS), default=list(READINGS), help="readings still alive")
    args = parser.parse_args()
    if args.stage == "report":
        report()
    elif args.stage == "explain":
        explain()
    else:
        stage(args.stage, args.readings)


if __name__ == "__main__":
    main()
