"""Test of the OVX strategy. Stages: build, check, final, kalshi, report. See docs/perps/rules/strategy-ovx.md."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import config, fear, load, tearsheet, trend
from perps.backtest import run
from perps.stats import best_of_many, by_period, daily_returns, part, sharpe, summary
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END, active, measure, simulate, without_best_month

READINGS = [(r, g, f) for r in fear.RULES for g in fear.GROUPS for f in fear.FREQUENCIES]
DRAWS = 200
TABLES = config.REPORT_DIR / "tables"
KALSHI_FROM = pd.Timestamp("2026-10-14 21:00", tz="UTC")
PAPER_END = pd.Timestamp("2011-01-01", tz="UTC")


def load_stage(group: str, stage: str):
    """Nothing from a later stage is ever in memory with the signals."""
    end = STAGE_END[stage]
    days = {t: trend.days_for(t) for t in fear.GROUPS[group]}
    days = {t: d[d["end"] < end].reset_index(drop=True) for t, d in days.items()}
    index = fear.ovx()
    uso = trend.days_for("KXWTIFUTURE").set_index("end")["close"]
    return days, index[index.index < end], uso[uso.index < end]


def grown(equity: pd.Series) -> float:
    return equity.iloc[-1] / equity.iloc[0] - 1


def evaluate(job: tuple[str, str, str, str]) -> tuple[dict, list[dict], pd.Series]:
    rule, group, frequency, stage = job
    days, index, uso = load_stage(group, stage)
    side = fear.decisions(fear.sides(rule, index, uso), frequency)
    targets = fear.targets(side, days)
    start = None if stage == "build" else CHECK_FROM
    name = {"rule": rule, "group": group, "frequency": frequency, "stage": stage}

    def result(funding="zero", cost=1.0, markets=days, wanted=side):
        table = fear.targets(wanted, markets)
        return part(active(simulate(markets, table, funding, cost), table), start)

    main = simulate(days, targets, "zero")
    equity = part(active(main, targets), start)
    p, turns = main.parts(), int((side != side.shift()).sum() - 1)
    costs = p["fees"] + p["spread"]
    row = {**name, "from": (start or targets.index[0]).date(), "to": equity.index[-1].date(),
           "orders": len(main.fills), "side_changes": turns, "risk_on_pct": (side > 0).mean() * 100,
           "liquidations": main.liquidations, **measure(equity)}
    if stage == "build":
        row["gain_over_cost"] = p["price_moves"] / costs
        row["return_after_paper"] = grown(part(equity, PAPER_END))
    for kind, keep in (("long_side", side > 0), ("short_side", side < 0)):
        row[f"return_{kind}"] = grown(result(wanted=side.where(keep, 0.0)))
    row["return_stressed_funding"] = grown(result("stressed"))
    row["return_1.5x_costs"] = grown(result(cost=1.5))
    row["return_no_costs"] = grown(result(cost=1e-9))
    row["cost_a_year"] = np.log((1 + row["return_no_costs"]) / (1 + row["total_return"])) / years(equity)
    hold = result(wanted=pd.Series(1.0, index=side.index))
    row["hold_return"], row["hold_sharpe"] = grown(hold), summary(hold)["sharpe"]
    row["return_without_best_month"] = without_best_month(equity)
    left_out = {t: grown(result(markets={k: v for k, v in days.items() if k != t})) for t in days}
    worst = min(left_out, key=left_out.get)
    row["worst_left_out"], row["return_worst_left_out"] = worst, left_out[worst]
    others = [sharpe(daily_returns(result(wanted=fear.rotated(side, s))), draws=1)[0] for s in range(DRAWS)]
    row["random_sharpe_median"] = np.median(others)
    row["random_beaten_pct"] = np.mean([row["sharpe"] > s for s in others]) * 100
    if stage == "final":
        row["return_2024_2025"] = grown(part(equity, None, FINAL_FROM))
        row["return_2026"] = grown(part(equity, FINAL_FROM))
    periods = [{**name, "period": str(k), "return": v}
               for k, v in by_period(equity, "Y" if stage == "build" else "Q").items()]
    return row, periods, daily_returns(equity).rename("/".join(job[:3]))


def years(equity: pd.Series) -> float:
    return (equity.index[-1] - equity.index[0]) / pd.Timedelta(days=365.25)


def kalshi_window() -> pd.DataFrame:
    """For information only: every reading on WTI, on Kalshi's own quotes and funding, against USO."""
    ticker = "KXWTIFUTURE"
    fund = trend.days_for(ticker)
    index, uso = fear.ovx(), fund.set_index("end")["close"]
    real = load.kalshi_market(ticker)
    rows = []
    for rule in (*fear.RULES, "hold"):
        daily = pd.Series(1.0, index=index.index[fear.YEAR:]) if rule == "hold" else fear.sides(rule, index, uso)
        for frequency in fear.FREQUENCIES if rule != "hold" else ["daily"]:
            table = fear.targets(fear.decisions(daily, frequency), {ticker: fund}).ffill()
            # Start with the position the rule already had.
            now = pd.concat([table[table.index <= KALSHI_FROM].tail(1).set_axis([KALSHI_FROM]),
                             table[table.index > KALSHI_FROM]])
            now = now.where(now.ne(now.shift())).dropna()
            # An hour later on Kalshi, 5 PM ET in winter, so that day's OVX close is final.
            late = now.set_axis(now.index + pd.Timedelta(hours=1))
            on_kalshi = run({ticker: real}, late)
            window = fund[(fund["end"] > KALSHI_FROM) & (fund["end"] <= real.bars["end"].iloc[-1])]
            on_fund = run({ticker: trend.market_for(ticker, window, "zero")}, now)
            p = on_kalshi.parts()
            rows.append({"rule": rule, "frequency": frequency, "orders": len(on_kalshi.fills),
                         "side_changes": int((np.sign(late[ticker]).diff().fillna(0) != 0).sum()),
                         "kalshi_return": p["net"] / 1e4, "price_moves": p["price_moves"] / 1e4,
                         "fees_and_spread": (p["fees"] + p["spread"]) / 1e4, "funding_paid": p["funding"] / 1e4,
                         "fund_return": grown(on_fund.equity), "liquidations": on_kalshi.liquidations})
    return pd.DataFrame(rows)


# How far each reading got. The rest stopped at the cost check, before 2024.
CHECKED = {("L", "oil", "weekly"), ("L", "oil", "monthly"), ("L", "energy", "daily"), ("L", "energy", "weekly"),
           ("L", "energy", "monthly"), ("F", "oil", "weekly"), ("F", "energy", "weekly"), ("F", "energy", "monthly")}


def report() -> None:
    """Statistics and charts of what was already opened. Runs no new stage."""
    for rule, words in fear.RULES.items():
        readings = []
        for reading in (r for r in READINGS if r[0] == rule):
            _, group, frequency = reading
            stage = "check" if reading in CHECKED else "build"
            days, index, uso = load_stage(group, stage)
            side = fear.decisions(fear.sides(rule, index, uso), frequency)
            targets, hold = fear.targets(side, days), fear.targets(pd.Series(1.0, index=side.index), days)
            result = simulate(days, targets, "zero")
            readings.append(tearsheet.Reading(
                f"{group.capitalize()}, {frequency}", result, active(result, targets),
                CHECK_FROM if stage == "check" else None,
                {"Before fees and spread": active(simulate(days, targets, "zero", 1e-9), targets),
                 "Long all the time at the same risk": active(simulate(days, hold, "zero"), hold)}))
        tearsheet.save(f"strategy_ovx_{rule}", f"OVX {words}: cumulative P&L, share of starting account",
                       readings, main="Net of all costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGE_END, "kalshi", "report"])
    parser.add_argument("--readings", nargs="+", metavar="RULE:GROUP:FREQUENCY",
                        help="readings still alive; default all")
    args = parser.parse_args()
    if args.stage == "report":
        report()
        return
    if args.stage == "kalshi":
        table = kalshi_window()
        table.round(4).to_csv(TABLES / "strategy_ovx_kalshi.csv", index=False)
        print(table.round(4).to_string())
        return
    chosen = [tuple(r.split(":")) for r in args.readings] if args.readings else READINGS
    with ProcessPoolExecutor() as pool:
        done = list(pool.map(evaluate, [(*c, args.stage) for c in chosen]))
    table = pd.DataFrame([d[0] for d in done])
    chances = best_of_many(pd.concat([d[2] for d in done], axis=1).fillna(0.0), tries=len(READINGS))
    table["chance_if_no_edge"] = chances.to_numpy()
    periods = pd.DataFrame([p for d in done for p in d[1]])
    table.round(4).to_csv(TABLES / f"strategy_ovx_{args.stage}.csv", index=False)
    periods.round(4).to_csv(TABLES / f"strategy_ovx_{args.stage}_periods.csv", index=False)
    print(table.round(3).T.to_string())
    print(periods.pivot(index="period", columns=["rule", "group", "frequency"], values="return").round(2).to_string())


if __name__ == "__main__":
    main()
