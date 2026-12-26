"""Test of strategy 1. Stages: build, check, final. See docs/perps/rules/strategy-1-trend.md."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import config, tearsheet, trend
from perps.backtest import Config, random_direction, run
from perps.stats import by_period, daily_returns, part, sharpe, summary, weekly_range

CHECK_FROM = pd.Timestamp("2024-01-01", tz="UTC")
FINAL_FROM = pd.Timestamp("2026-01-01", tz="UTC")
STAGE_END = {"build": CHECK_FROM, "check": FINAL_FROM, "final": pd.Timestamp("2100-01-01", tz="UTC")}
READINGS = [("A", g) for g in trend.GROUPS] + [("B", "crypto")]
DRAWS = 200
TABLES = config.REPORT_DIR / "tables"


def load_days(group: str, stage: str) -> dict[str, pd.DataFrame]:
    """Nothing from a later stage is ever in memory with the signals."""
    days = {t: trend.days_for(t) for t in trend.GROUPS[group]}
    return {t: d[d["end"] < STAGE_END[stage]].reset_index(drop=True) for t, d in days.items()}


def simulate(days, targets, funding="source", cost_multiplier=1.0):
    markets = {t: trend.market_for(t, d, funding) for t, d in days.items()}
    return run(markets, targets, Config(cost_multiplier=cost_multiplier))


def rule_targets(rule: str, days) -> pd.DataFrame:
    return trend.trend_targets(days) if rule == "A" else trend.donchian_targets(days)


def measure(equity: pd.Series) -> dict:
    returns = daily_returns(equity)
    frame = pd.DataFrame({"day": returns.index, "r": returns.to_numpy()})
    low, high = weekly_range(frame, "day", "r")
    out = summary(equity)
    return {"return_a_year": out["return_a_year"], "total_return": out["total_return"],
            "mean_low95": low * 365.25, "mean_high95": high * 365.25, "sharpe": out["sharpe"],
            "sharpe_low95": out["sharpe_low95"], "sharpe_high95": out["sharpe_high95"],
            "worst_fall": out["worst_fall"]}


def active(result, targets) -> pd.Series:
    """Equity from the first decision on, so the warm-up year is not counted."""
    return part(result.equity, targets.index[0])


def without_best_month(equity: pd.Series) -> float:
    months = by_period(equity, "M")
    return float((1 + months.drop(months.idxmax())).prod() - 1)


def _draw(args) -> tuple[float, float]:
    days, targets, seed, start = args
    equity = active(simulate(days, random_direction(targets, seed)), targets)
    piece = part(equity, start)
    return sharpe(daily_returns(piece), draws=1)[0], piece.iloc[-1] / piece.iloc[0] - 1


def evaluate(rule: str, group: str, stage: str) -> tuple[dict, list[dict]]:
    days = load_days(group, stage)
    targets = rule_targets(rule, days)
    start = {"build": None, "check": CHECK_FROM, "final": CHECK_FROM}[stage]
    name = {"rule": rule, "group": group, "stage": stage}
    main = simulate(days, targets)
    equity = active(main, targets)
    p = main.parts()
    costs = p["fees"] + p["spread"] + p["slippage"]
    row = {**name, "from": (start or targets.index[0]).date(), "to": equity.index[-1].date(),
           "orders": len(main.fills), "liquidations": main.liquidations, **measure(part(equity, start))}
    if stage == "build":
        row["gain_over_cost"] = (p["price_moves"] - p["funding"]) / costs
    for funding in ("zero", "stressed"):
        row[f"return_{funding}_funding"] = part(active(simulate(days, targets, funding), targets), start).pipe(
            lambda e: e.iloc[-1] / e.iloc[0] - 1)
    row["return_1.5x_costs"] = part(active(simulate(days, targets, cost_multiplier=1.5), targets), start).pipe(
        lambda e: e.iloc[-1] / e.iloc[0] - 1)
    free = part(active(simulate(days, targets, cost_multiplier=1e-9), targets), start)
    row["return_no_trading_costs"] = free.iloc[-1] / free.iloc[0] - 1
    hold_targets = trend.trend_targets(days, long_only=True)
    hold = part(active(simulate(days, hold_targets), hold_targets), start)
    row["hold_return"], row["hold_sharpe"] = hold.iloc[-1] / hold.iloc[0] - 1, summary(hold)["sharpe"]
    row["return_without_best_month"] = without_best_month(part(equity, start))
    left_out = {}
    for t in days:
        rest = {k: v for k, v in days.items() if k != t}
        rest_targets = rule_targets(rule, rest)
        e = part(active(simulate(rest, rest_targets), rest_targets), start)
        left_out[t] = e.iloc[-1] / e.iloc[0] - 1
    worst = min(left_out, key=left_out.get)
    row["worst_left_out"], row["return_worst_left_out"] = worst, left_out[worst]
    with ProcessPoolExecutor() as pool:
        draws = list(pool.map(_draw, [(days, targets, s, start) for s in range(DRAWS)], chunksize=10))
    row["random_sharpe_median"] = np.median([s for s, _ in draws])
    row["random_beaten_pct"] = np.mean([row["sharpe"] > s for s, _ in draws]) * 100
    if stage == "final":
        y2026 = part(equity, FINAL_FROM)
        row["return_2026"] = y2026.iloc[-1] / y2026.iloc[0] - 1
    periods = [{**name, "period": str(k), "return": v} for k, v in by_period(part(equity, start), "Y" if stage == "build" else "Q").items()]
    return row, periods


REPORTED = {("A", "crypto"): "final", ("A", "together"): "final", ("B", "crypto"): "final",
            ("A", "energy"): "check", ("A", "metals"): "build"}  # the last stage each one reached
NAMES = {"A": "Trend", "B": "Donchian"}


def report() -> pd.DataFrame:
    """Statistics and chart of what was already opened. Runs no new stage."""
    readings = []
    for (rule, group), stage in REPORTED.items():
        days = load_days(group, stage)
        targets, hold = rule_targets(rule, days), trend.trend_targets(days, long_only=True)
        main = simulate(days, targets)
        readings.append(tearsheet.Reading(
            f"{NAMES[rule]}, {'all eight markets' if group == 'together' else group}", main, active(main, targets),
            None if stage == "build" else CHECK_FROM,
            {"Before fees and spread": active(simulate(days, targets, cost_multiplier=1e-9), targets),
             "Buy and hold at the same risk": active(simulate(days, hold), hold)}))
    return tearsheet.save("strategy1", "Strategy 1, trend following: cumulative P&L, share of starting account",
                          readings, main="Net of all costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGE_END, "report"])
    parser.add_argument("--readings", nargs="+", metavar="RULE:GROUP",
                        help="readings still alive; default all")
    args = parser.parse_args()
    if args.stage == "report":
        print(tearsheet.markdown(report()))
        return
    chosen = [tuple(r.split(":")) for r in args.readings] if args.readings else READINGS
    rows, periods = [], []
    for rule, group in chosen:
        row, by = evaluate(rule, group, args.stage)
        rows.append(row)
        periods += by
    table = pd.DataFrame(rows)
    table.round(4).to_csv(TABLES / f"strategy1_{args.stage}.csv", index=False)
    pd.DataFrame(periods).round(4).to_csv(TABLES / f"strategy1_{args.stage}_periods.csv", index=False)
    print(table.round(3).T.to_string())
    wide = pd.DataFrame(periods).pivot(index="period", columns=["rule", "group"], values="return")
    print(wide.round(3).to_string())


if __name__ == "__main__":
    main()
