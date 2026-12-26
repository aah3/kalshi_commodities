"""Test of gold overnight against daytime. Stages: build, check, final, kalshi, report.

See docs/perps/rules/strategy-overnight.md.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import config, load, overnight, tearsheet
from perps.backtest import Config, Market, run
from perps.stats import best_of_many, daily_returns, part, sharpe, summary, weekly_range
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END, measure, without_best_month

DRAWS = 200
TABLES = config.REPORT_DIR / "tables"
NAME = "strategy_overnight"
KALSHI_FROM = pd.Timestamp("2026-09-11")
SAMPLE_END = pd.Timestamp("2013-01-01")  # the 2014 paper's data stops before this


def load_stage(stage: str, bills: bool = False) -> pd.DataFrame:
    """Nothing from a later stage is ever in memory."""
    fund, bill = (pd.read_parquet(load.CLEAN / "funds" / f"{n}.parquet") for n in ("GLD", "IRX"))
    fund = fund[fund["date"] < STAGE_END[stage].tz_localize(None)]
    return overnight.halves(fund, bill if bills else None)


def simulate(half, targets, cost=1.0, stressed=False):
    return run({overnight.GOLD: overnight.market(half, stressed)}, targets, Config(cost_multiplier=cost))


def hold_targets(half: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({overnight.GOLD: [1.0]}, index=[half.index[0].tz_localize("UTC") + overnight.NIGHT])


def grown(equity: pd.Series) -> float:
    return equity.iloc[-1] / equity.iloc[0] - 1


def _draw(args) -> float:
    half, rule, seed, start = args
    flips = np.random.default_rng(seed).choice([-1.0, 1.0], len(half))
    equity = simulate(half, overnight.targets(rule, half.index, flips)).equity
    return sharpe(daily_returns(part(equity, start)), draws=1)[0]


def gains(rule: str, half: pd.DataFrame) -> dict:
    """Average price gain per date before costs, with its 95% range."""
    g = overnight.gains_bp(rule, half)
    low, high = weekly_range(pd.DataFrame({"day": g.index.tz_localize("UTC"), "bp": g.to_numpy()}), "day", "bp")
    return {"gain_bp": g.mean(), "gain_low95": low, "gain_high95": high}


def evaluate(rule: str, stage: str, pool) -> tuple[dict, pd.Series]:
    half, start = load_stage(stage), None if stage == "build" else CHECK_FROM
    judged = half if start is None else half[half.index >= start.tz_localize(None)]
    targets = overnight.targets(rule, half.index)
    main = simulate(half, targets)
    equity = part(main.equity, start)

    def result(**settings):
        return grown(part(simulate(half, targets, **settings).equity, start))

    cost = overnight.cost_bp(rule)
    row = {"rule": rule, "stage": stage, "from": judged.index[0].date(), "to": judged.index[-1].date(),
           "dates": len(judged), "liquidations": main.liquidations, **gains(rule, judged), "cost_bp": cost}
    row["gain_over_cost"] = row["gain_bp"] / cost
    row |= measure(equity)
    row["return_no_costs"] = result(cost=1e-9)
    row["return_1.5x_costs"] = result(cost=1.5)
    row["return_stressed_funding"] = result(stressed=True)
    row["return_less_bills"] = grown(part(simulate(load_stage(stage, bills=True), targets).equity, start))
    hold = part(simulate(half, hold_targets(half)).equity, start)
    row["hold_return"], row["hold_sharpe"] = grown(hold), summary(hold)["sharpe"]
    row["return_without_best_month"] = without_best_month(equity)
    others = list(pool.map(_draw, [(half, rule, s, start) for s in range(DRAWS)], chunksize=10))
    row["random_sharpe_median"] = np.median(others)
    row["random_beaten_pct"] = np.mean([row["sharpe"] > s for s in others]) * 100
    if stage == "final":
        row["return_2024_2025"] = grown(part(equity, None, FINAL_FROM))
        row["return_2026"] = grown(part(equity, FINAL_FROM))
    return row, daily_returns(equity).rename(rule)


def by_span(half: pd.DataFrame, start=None) -> pd.DataFrame:
    """Night and day apart, before costs: each year, then in and after the paper's sample."""
    if start is not None:
        half = half[half.index >= start.tz_localize(None)]
    spans = {str(y): h for y, h in half.groupby(half.index.year)}
    if start is None:
        spans |= {"2004-2012": half[half.index < SAMPLE_END], "2013-2023": half[half.index >= SAMPLE_END]}
    rows = []
    for name, h in spans.items():
        night, both = gains("N", h), gains("B", h)
        rows.append({"period": name, "dates": len(h), "night_bp": night["gain_bp"], "night_low95": night["gain_low95"],
                     "night_high95": night["gain_high95"], "day_bp": night["gain_bp"] - both["gain_bp"],
                     "both_bp": both["gain_bp"], "both_low95": both["gain_low95"], "both_high95": both["gain_high95"]})
    return pd.DataFrame(rows)


def kalshi_window() -> pd.DataFrame:
    """For information only: Kalshi's minute quotes and funding, next to GLD over the same hours."""
    half = load_stage("final")
    half = half[half.index >= KALSHI_FROM]
    real = load.kalshi_market(overnight.GOLD, 1)
    first, last = (overnight.clock_targets("N", half.index).index[i] for i in (0, -1))
    bars = real.bars[(real.bars["start"] >= first - pd.Timedelta(hours=1)) & (real.bars["end"] <= last + pd.Timedelta(hours=1))]
    real = Market(bars.reset_index(drop=True), real.taker_bp, real.maintenance, real.funding, real.funding_tick)
    # From the first close to the last open, as on Kalshi.
    nights, days = half["night"].iloc[1:], half["day"].iloc[1:-1]
    rows = []
    for name in (*overnight.RULES, "hold"):
        if name == "hold":
            table = pd.DataFrame({overnight.GOLD: [1.0, 0.0]}, index=[first, last])
            fund = nights.prod() * days.prod() - 1
        else:
            table = overnight.clock_targets(name, half.index)
            night, day = overnight.SIDES[name]
            fund = (1 + night * (nights - 1)).prod() * (1 + day * (days - 1)).prod() - 1
        result = run({overnight.GOLD: real}, table)
        p = result.parts()
        traded = (result.fills["quantity"].abs() * result.fills["mid"]).sum()
        rows.append({"rule": name, "nights": len(nights), "orders": len(result.fills), "kalshi_return": p["net"] / 1e4,
                     "price_moves": p["price_moves"] / 1e4, "fees_and_spread": (p["fees"] + p["spread"]) / 1e4,
                     "funding_received": -p["funding"] / 1e4, "round_trip_cost_bp": 2e4 * (p["fees"] + p["spread"]) / traded,
                     "last_fill_delay_min": (result.fills["time"].max() - last) / pd.Timedelta(minutes=1),
                     "gld_return_before_costs": fund, "liquidations": result.liquidations})
    return pd.DataFrame(rows)


# The last stage each rule reached.
REACHED = {"N": "build", "B": "build"}


def report() -> None:
    """Statistics and chart of what was already opened. Runs no new stage."""
    readings = []
    for rule, stage in REACHED.items():
        half = load_stage(stage)
        targets = overnight.targets(rule, half.index)
        result = simulate(half, targets)
        readings.append(tearsheet.Reading(
            overnight.RULES[rule], result, None, None if stage == "build" else CHECK_FROM,
            {"Before fees and spread": simulate(half, targets, cost=1e-9).equity,
             "Hold gold all the time": simulate(half, hold_targets(half)).equity}))
    table = tearsheet.save(NAME, "Gold overnight against daytime: cumulative P&L, share of starting account", readings,
                           main="Net of all costs")
    # The candles' clock times are made up, so anything measured in hours held is wrong.
    timed = ["time_in_market", "median_days_held"]
    table[timed] = np.nan
    table.round(4).to_csv(TABLES / f"{NAME}_stats.csv", index=False)
    page = config.REPORT_DIR / f"{NAME}-statistics.md"
    labels = tuple(f"| {tearsheet.LABELS[k][0]} |" for k in timed)
    page.write_text("".join(x for x in page.read_text().splitlines(keepends=True) if not x.startswith(labels)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGE_END, "kalshi", "report"])
    parser.add_argument("--rules", nargs="+", choices=list(overnight.RULES), default=list(overnight.RULES),
                        help="rules still alive; default both")
    args = parser.parse_args()
    if args.stage == "report":
        report()
        return
    if args.stage == "kalshi":
        table = kalshi_window()
        table.round(5).to_csv(TABLES / f"{NAME}_kalshi.csv", index=False)
        print(table.round(5).T.to_string())
        return
    with ProcessPoolExecutor() as pool:
        done = [evaluate(rule, args.stage, pool) for rule in args.rules]
    table = pd.DataFrame([d[0] for d in done])
    chances = best_of_many(pd.concat([d[1] for d in done], axis=1).fillna(0.0), tries=len(overnight.RULES))
    table["chance_if_no_edge"] = chances.to_numpy()
    spans = by_span(load_stage(args.stage), None if args.stage == "build" else CHECK_FROM)
    table.round(4).to_csv(TABLES / f"{NAME}_{args.stage}.csv", index=False)
    spans.round(2).to_csv(TABLES / f"{NAME}_{args.stage}_periods.csv", index=False)
    print(table.round(3).T.to_string())
    print(spans.round(2).to_string())


if __name__ == "__main__":
    main()
