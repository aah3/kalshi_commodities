"""Test of gold against silver. Stages: build, check, final, kalshi, report.

See docs/perps/rules/strategy-gold-silver.md.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import config, load, ratio, tearsheet, trend
from perps.backtest import run
from perps.stats import best_of_many, by_period, daily_returns, part, sharpe, summary
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END, active, measure, simulate, without_best_month

DRAWS = 200
TABLES = config.REPORT_DIR / "tables"
NAME = "strategy_gold_silver"
KALSHI_FROM = pd.Timestamp("2026-09-10 21:00", tz="UTC")


def load_stage(stage: str):
    """Nothing from a later stage is ever in memory with the signals."""
    days = {t: trend.days_for(t) for t in (ratio.GOLD, ratio.SILVER)}
    days = {t: d[d["end"] < STAGE_END[stage]] for t, d in days.items()}
    prices = pd.DataFrame({t: d.set_index("end")["close"] for t, d in days.items()}).dropna()
    return {t: d[d["end"].isin(prices.index)].reset_index(drop=True) for t, d in days.items()}, prices


def grown(equity: pd.Series) -> float:
    return equity.iloc[-1] / equity.iloc[0] - 1


def hold_targets(side: pd.Series, gold: float, silver: float) -> pd.DataFrame:
    """A fixed mix, put back to size each month."""
    month = side.index.tz_localize(None).to_period("M")
    first = side.index[np.r_[True, month[1:] != month[:-1]]]
    return pd.DataFrame({ratio.GOLD: gold, ratio.SILVER: silver}, index=first)


def curve(days, targets, funding="zero", cost=1.0) -> pd.Series:
    return active(simulate(days, targets, funding, cost), targets)


def _draw(args) -> float:
    days, side, seed, start = args
    equity = curve(days, ratio.targets(ratio.random_side(side, seed)))
    return sharpe(daily_returns(part(equity, start)), draws=1)[0]


def evaluate(rule: str, stage: str, pool) -> tuple[dict, list[dict], pd.Series, pd.DataFrame]:
    days, prices = load_stage(stage)
    side = ratio.side_for(rule, prices)
    targets = ratio.targets(side)
    start = None if stage == "build" else CHECK_FROM
    main = simulate(days, targets, "zero")
    equity = part(active(main, targets), start)

    def result(wanted=targets, funding="zero", cost=1.0):
        return grown(part(curve(days, wanted, funding, cost), start))

    p = main.parts()
    row = {"rule": rule, "stage": stage, "from": (start or targets.index[0]).date(), "to": equity.index[-1].date(),
           "orders": len(main.fills), "liquidations": main.liquidations, **measure(equity)}
    if stage == "build":
        row["gain_over_cost"] = p["price_moves"] / (p["fees"] + p["spread"])
    row["return_long_gold"] = result(ratio.targets(side.clip(lower=0)))
    row["return_long_silver"] = result(ratio.targets(side.clip(upper=0)))
    row["return_stressed_funding"] = result(funding="stressed")
    row["return_1.5x_costs"] = result(cost=1.5)
    row["return_no_costs"] = result(cost=1e-9)
    for name, mix in (("hold_both", (ratio.LEG, ratio.LEG)), ("always_long_silver", (-ratio.LEG, ratio.LEG))):
        held = part(curve(days, hold_targets(side, *mix)), start)
        row[f"{name}_return"], row[f"{name}_sharpe"] = grown(held), summary(held)["sharpe"]
    bets = ratio.trades(equity, part(side, start))
    row |= {"trades": len(bets), "trades_won": (bets["return"] > 0).mean(),
            "average_win": bets.loc[bets["return"] > 0, "return"].mean(),
            "average_loss": bets.loc[bets["return"] <= 0, "return"].mean(),
            "best_trade": bets["return"].max(), "worst_trade": bets["return"].min(),
            "median_days": bets["days"].median(), "longest_days": bets["days"].max(),
            "return_without_best_month": without_best_month(equity),
            "best_day": daily_returns(equity).idxmax().date(),
            "return_without_best_day": (1 + grown(equity)) / (1 + daily_returns(equity).max()) - 1,
            "return_without_best_trade": (1 + grown(equity)) / (1 + bets["return"].max()) - 1}
    others = list(pool.map(_draw, [(days, side, s, start) for s in range(DRAWS)], chunksize=10))
    row["random_sharpe_median"] = np.median(others)
    row["random_beaten_pct"] = np.mean([row["sharpe"] > s for s in others]) * 100
    if stage == "final":
        row["return_2024_2025"] = grown(part(equity, None, FINAL_FROM))
        row["return_2026"] = grown(part(equity, FINAL_FROM))
    periods = [{"rule": rule, "stage": stage, "period": str(k), "return": v}
               for k, v in by_period(equity, "Y" if stage == "build" else "Q").items()]
    return row, periods, daily_returns(equity).rename(rule), bets.assign(rule=rule, stage=stage)


def kalshi_window() -> pd.DataFrame:
    """For information only: both rules on Kalshi's own quotes and funding, against the funds."""
    days, prices = load_stage("final")
    real = {t: load.kalshi_market(t) for t in days}
    last = min(m.bars["end"].iloc[-1] for m in real.values())
    # One candle earlier, so there is a price to size the first order.
    window = {t: d[(d["end"] >= KALSHI_FROM) & (d["end"] <= last)] for t, d in days.items()}
    rows = []
    for name in (*ratio.RULES, "always long silver, short gold"):
        side = ratio.side_for(name, prices) if name in ratio.RULES else pd.Series(-1.0, index=prices.index)
        # Start with the position the rule already had.
        now = pd.concat([side[side.index <= KALSHI_FROM].tail(1).set_axis([KALSHI_FROM]), side[side.index > KALSHI_FROM]])
        table = ratio.targets(now)
        # An hour later on Kalshi, so that day's fund close is final.
        on_kalshi = run(real, table.set_axis(table.index + pd.Timedelta(hours=1)))
        on_funds = run({t: trend.market_for(t, w, "zero") for t, w in window.items()}, table)
        p = on_kalshi.parts()
        rows.append({"rule": name, "orders": len(on_kalshi.fills), "average_side": now.mean(),
                     "kalshi_return": p["net"] / 1e4, "price_moves": p["price_moves"] / 1e4,
                     "fees_and_spread": (p["fees"] + p["spread"]) / 1e4, "funding_paid": p["funding"] / 1e4,
                     "fund_return": grown(on_funds.equity), "liquidations": on_kalshi.liquidations})
    return pd.DataFrame(rows)


def report(reached: dict[str, str]) -> None:
    """Statistics and chart of what was already opened. Runs no new stage."""
    readings = []
    for rule, stage in reached.items():
        days, prices = load_stage(stage)
        side = ratio.side_for(rule, prices)
        targets, always = ratio.targets(side), hold_targets(side, -ratio.LEG, ratio.LEG)
        result = simulate(days, targets, "zero")
        readings.append(tearsheet.Reading(
            ratio.RULES[rule], result, active(result, targets), None if stage == "build" else CHECK_FROM,
            {"Always long silver, short gold": curve(days, always)}, paired=True))
    tearsheet.save(NAME, "Gold against silver: cumulative P&L, share of starting account", readings,
                   main="Net of all costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGE_END, "kalshi", "report"])
    parser.add_argument("--readings", nargs="+", choices=list(ratio.RULES), default=list(ratio.RULES),
                        help="rules still alive; default both")
    args = parser.parse_args()
    if args.stage == "report":
        report(REACHED)
        return
    if args.stage == "kalshi":
        table = kalshi_window()
        table.round(4).to_csv(TABLES / f"{NAME}_kalshi.csv", index=False)
        print(table.round(4).T.to_string())
        return
    with ProcessPoolExecutor() as pool:
        done = [evaluate(rule, args.stage, pool) for rule in args.readings]
    table = pd.DataFrame([d[0] for d in done])
    chances = best_of_many(pd.concat([d[2] for d in done], axis=1).fillna(0.0), tries=len(ratio.RULES))
    table["chance_if_no_edge"] = chances.to_numpy()
    periods, bets = pd.DataFrame([p for d in done for p in d[1]]), pd.concat([d[3] for d in done])
    for suffix, frame in (("", table), ("_periods", periods), ("_trades", bets)):
        frame.round(4).to_csv(TABLES / f"{NAME}_{args.stage}{suffix}.csv", index=False)
    print(table.round(3).T.to_string())
    print(periods.pivot(index="period", columns="rule", values="return").round(3).to_string())
    print(bets.round(3).to_string())


# The last stage each rule reached.
REACHED = {"R": "build", "G": "final"}


if __name__ == "__main__":
    main()
