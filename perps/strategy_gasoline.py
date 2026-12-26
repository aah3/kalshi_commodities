"""Test of gasoline against crude. Stages: build, check, final, report. See docs/perps/rules/strategy-gasoline.md."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import config, gasoline, tearsheet, trend
from perps.stats import best_of_many, by_period, daily_returns, part, sharpe, summary
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END, active, measure, simulate, without_best_month
from perps.strategy_ovx import grown, years

TABLES = config.REPORT_DIR / "tables"
# The last stage each rule reached. Filled in once the verdicts are known.
REPORTED: dict[str, str] = {}


def load_pair(stage: str, crude: str = gasoline.WTI) -> dict[str, pd.DataFrame]:
    """Nothing from a later stage is ever in memory with the signals."""
    days = {t: trend.days_for(t) for t in (gasoline.GASOLINE, crude)}
    return {t: d[d["end"] < STAGE_END[stage]].reset_index(drop=True) for t, d in days.items()}


def test(days, side: pd.Series, funding: str = "zero", cost: float = 1.0):
    """Result and its equity from the first decision on."""
    table = gasoline.targets(side, gasoline.closes(days))
    result = simulate(days, table, funding, cost)
    return result, active(result, table)


def evaluate(job: tuple[str, str]) -> tuple[dict, list[dict], pd.Series]:
    rule, stage = job
    days = load_pair(stage)
    side = gasoline.sides(rule, gasoline.closes(days))
    start = None if stage == "build" else CHECK_FROM
    name = {"rule": rule, "stage": stage}

    def curve(wanted=side, **options):
        return part(test(days, wanted, **options)[1], start)

    main, equity = test(days, side)
    first, equity = equity.index[0], part(equity, start)
    p = main.parts()
    row = {**name, "from": (start or first).date(), "to": equity.index[-1].date(), "orders": len(main.fills),
           "liquidations": main.liquidations, **measure(equity)}
    if stage == "build":
        row["gain_over_cost"] = p["price_moves"] / (p["fees"] + p["spread"])
    row["return_long_gasoline_months"] = grown(curve(side.clip(lower=0)))
    row["return_short_gasoline_months"] = grown(curve(side.clip(upper=0)))
    row["return_stressed_funding"] = grown(curve(funding="stressed"))
    row["return_1.5x_costs"] = grown(curve(cost=1.5))
    row["return_no_costs"] = grown(curve(cost=1e-9))
    row["cost_a_year"] = np.log((1 + row["return_no_costs"]) / (1 + row["total_return"])) / years(equity)
    always = curve(pd.Series(1.0, index=side.index))
    row["always_long_return"], row["always_long_sharpe"] = grown(always), summary(always)["sharpe"]
    row["return_without_best_month"] = without_best_month(equity)
    brent = load_pair(stage, gasoline.BRENT)
    row["return_with_brent"] = grown(part(test(brent, gasoline.sides(rule, gasoline.closes(brent)))[1], start))
    others = [sharpe(daily_returns(curve(gasoline.shifted(side, m))), draws=1)[0] for m in range(1, 12)]
    row["shifted_sharpe_median"], row["shifted_sharpe_best"] = np.median(others), max(others)
    row["shifted_beaten_of_11"] = sum(row["sharpe"] > s for s in others)
    if stage == "final":
        row["return_2024_2025"] = grown(part(equity, None, FINAL_FROM))
        row["return_2026"] = grown(part(equity, FINAL_FROM))
    periods = [{**name, "period": str(k), "return": v}
               for k, v in by_period(equity, "Y" if stage == "build" else "Q").items()]
    return row, periods, daily_returns(equity).rename(rule)


def report() -> pd.DataFrame:
    """Statistics and chart of what was already opened. Runs no new stage."""
    readings = []
    for rule, stage in REPORTED.items():
        days = load_pair(stage)
        side = gasoline.sides(rule, gasoline.closes(days))
        result, equity = test(days, side)
        readings.append(tearsheet.Reading(
            f"{rule}, {gasoline.RULES[rule]}", result, equity, None if stage == "build" else CHECK_FROM,
            {"Before fees and spread": test(days, side, cost=1e-9)[1],
             "Long gasoline, short crude all the time": test(days, pd.Series(1.0, index=side.index))[1]},
            paired=True))
    return tearsheet.save("strategy_gasoline", "Gasoline against crude by season: cumulative P&L, share of starting account",
                          readings, main="Net of all costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGE_END, "report"])
    parser.add_argument("--rules", nargs="+", choices=gasoline.RULES, default=list(gasoline.RULES),
                        help="rules still alive; default all")
    args = parser.parse_args()
    if args.stage == "report":
        print(tearsheet.markdown(report()))
        return
    with ProcessPoolExecutor() as pool:
        done = list(pool.map(evaluate, [(r, args.stage) for r in args.rules]))
    table = pd.DataFrame([d[0] for d in done])
    chances = best_of_many(pd.concat([d[2] for d in done], axis=1).fillna(0.0), tries=len(gasoline.RULES))
    table["chance_if_no_edge"] = chances.to_numpy()
    periods = pd.DataFrame([p for d in done for p in d[1]])
    table.round(4).to_csv(TABLES / f"strategy_gasoline_{args.stage}.csv", index=False)
    periods.round(4).to_csv(TABLES / f"strategy_gasoline_{args.stage}_periods.csv", index=False)
    print(table.round(3).T.to_string())
    print(periods.pivot(index="period", columns="rule", values="return").round(3).to_string())


if __name__ == "__main__":
    main()
