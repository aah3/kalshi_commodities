"""Test of strategy 3. Stages: build, check, final, report. See docs/perps/rules/strategy-3-energy-carry.md."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import carry, config, tearsheet
from perps.backtest import Config, random_direction, run
from perps.stats import by_period, daily_returns, part, sharpe, summary
from perps.strategy1 import CHECK_FROM, DRAWS, FINAL_FROM, STAGE_END, active, measure, without_best_month

TABLES = config.REPORT_DIR / "tables"
FIVE = list(carry.ROOTS)
GAS = "KXHHGASFUTURE"
READINGS = {"C main three": ("C", carry.MAIN), "C all five": ("C", FIVE), "G gas": ("G", [GAS])}
SHOWN = {f"C {carry.ROOTS[t]} alone": ("C", [t]) for t in FIVE}  # decide nothing
RULES = {"C": carry.carry_side, "G": carry.seasonal_side}
REPORTED: dict[str, str] = {}  # the last stage each reading reached


def load_curves(tickers: list[str], stage: str) -> dict[str, carry.Curve]:
    """Nothing from a later stage is ever in memory with the signals."""
    return {t: carry.until(carry.curve(t), STAGE_END[stage]) for t in tickers}


def sides_for(rule: str, curves) -> dict[str, pd.Series]:
    return {t: RULES[rule](c.decisions["slope"]) for t, c in curves.items()}


def test(curves, sides, table=None, kalshi_case=False, cost=1.0):
    """Result and its equity from the first decision on."""
    table = carry.targets(curves, sides) if table is None else table
    markets = {t: carry.market(t, curves[t], sides[t], kalshi_case) for t in curves}
    result = run(markets, table, Config(cost_multiplier=cost))
    return result, active(result, table)


def grown(equity: pd.Series) -> float:
    return equity.iloc[-1] / equity.iloc[0] - 1


def _draw(args) -> float:
    curves, sides, table, seed, start = args
    flipped = random_direction(table, seed)
    # Weights are never zero, so the sign says which side each month is on.
    return sharpe(daily_returns(part(test(curves, {t: np.sign(flipped[t]) for t in sides}, flipped)[1], start)), draws=1)[0]


def evaluate(name: str, stage: str, draws: int = DRAWS) -> tuple[dict, list[dict]]:
    rule, tickers = {**READINGS, **SHOWN}[name]
    curves = load_curves(tickers, stage)
    sides = sides_for(rule, curves)
    table = carry.targets(curves, sides)
    start = None if stage == "build" else CHECK_FROM

    def curve(**options):
        return part(test(curves, sides, **options)[1], start)

    main, whole = test(curves, sides)
    equity, p = part(whole, start), main.parts()
    row = {"reading": name, "stage": stage, "from": equity.index[0].date(), "to": equity.index[-1].date(),
           "orders": len(main.fills), "liquidations": main.liquidations, **measure(equity)}
    if stage == "build":
        row["gain_over_cost"] = p["price_moves"] / (p["fees"] + p["spread"])
    row["return_kalshi_case"] = grown(curve(kalshi_case=True))
    row["return_1.5x_costs"], row["return_no_costs"] = grown(curve(cost=1.5)), grown(curve(cost=1e-9))
    row["return_without_best_month"] = without_best_month(equity)
    hold = {t: s.where(s.isna(), 1.0) for t, s in sides.items()}
    held = part(test(curves, hold)[1], start)
    row["hold_return"], row["hold_sharpe"] = grown(held), summary(held)["sharpe"]
    after_paper = part(whole, pd.Timestamp("2018-01-01", tz="UTC"))
    row["return_since_2018"] = grown(after_paper)
    if len(curves) > 1:
        left_out = {}
        for t in curves:
            rest = {k: v for k, v in curves.items() if k != t}
            left_out[t] = grown(part(test(rest, {k: sides[k] for k in rest})[1], start))
        row["worst_left_out"] = min(left_out, key=left_out.get)
        row["return_worst_left_out"] = min(left_out.values())
    if draws:
        with ProcessPoolExecutor() as pool:
            others = list(pool.map(_draw, [(curves, sides, table, s, start) for s in range(draws)], chunksize=10))
        row["random_sharpe_median"] = np.median(others)
        row["random_beaten_pct"] = np.mean([row["sharpe"] > s for s in others]) * 100
    if stage == "final":
        row["return_2024_2025"], row["return_2026"] = grown(part(equity, None, FINAL_FROM)), grown(part(equity, FINAL_FROM))
    row["long_share"] = float(np.mean([(s.dropna() > 0).mean() for s in sides.values()]))
    row["days_without_settlement"] = sum(c.gaps for c in curves.values())
    periods = [{"reading": name, "stage": stage, "period": str(k), "return": v}
               for k, v in by_period(equity, "Y" if stage == "build" else "Q").items()]
    return row, periods


def report() -> pd.DataFrame:
    """Statistics and chart of what was already opened. Runs no new stage."""
    readings = []
    for name, stage in REPORTED.items():
        rule, tickers = READINGS[name]
        curves = load_curves(tickers, stage)
        sides = sides_for(rule, curves)
        result, equity = test(curves, sides)
        hold = {t: s.where(s.isna(), 1.0) for t, s in sides.items()}
        readings.append(tearsheet.Reading(
            {"C main three": "Carry, WTI, Brent and gas", "C all five": "Carry, all five energy markets",
             "G gas": "Gas slope against its usual level"}[name], result, equity,
            None if stage == "build" else CHECK_FROM,
            {"If Kalshi funding left the slope unpaid as in December 2026": test(curves, sides, kalshi_case=True)[1],
             "Buy and hold at the same risk": test(curves, hold)[1]}))
    return tearsheet.save("strategy3", "Strategy 3, energy carry: cumulative P&L, share of starting account",
                          readings, main="Net of all costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGE_END, "report"])
    parser.add_argument("--readings", nargs="+", choices=list(READINGS), default=list(READINGS),
                        help="readings still alive")
    parser.add_argument("--shown", action="store_true", help="also each market alone, for comparison")
    args = parser.parse_args()
    if args.stage == "report":
        print(tearsheet.markdown(report()))
        return
    rows, periods = [], []
    for name in args.readings:
        row, by = evaluate(name, args.stage)
        rows.append(row)
        periods += by
    if args.shown:
        rows += [evaluate(name, args.stage, draws=0)[0] for name in SHOWN]
    table = pd.DataFrame(rows)
    table.round(4).to_csv(TABLES / f"strategy3_{args.stage}.csv", index=False)
    pd.DataFrame(periods).round(4).to_csv(TABLES / f"strategy3_{args.stage}_periods.csv", index=False)
    print(table.round(3).T.to_string())
    print(pd.DataFrame(periods).pivot(index="period", columns="reading", values="return").round(3).to_string())


if __name__ == "__main__":
    main()
