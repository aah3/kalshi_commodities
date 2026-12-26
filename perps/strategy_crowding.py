"""Test of betting against crowded crypto. Stages: build, check, final, kalshi, report.

See docs/perps/rules/strategy-crowding.md.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import config, crowding, load, tearsheet
from perps.backtest import Config, Market, run
from perps.stats import best_of_many, by_period, daily_returns, part, sharpe, summary, trade_table, weekly_range
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END, active, measure, without_best_month

DRAWS = 200
TABLES = config.REPORT_DIR / "tables"
NAME = "strategy_crowding"
AFTER_PAPER = pd.Timestamp("2026-08-11", tz="UTC")
KALSHI_FROM = pd.Timestamp("2026-06-04", tz="UTC")


def load_stage(stage: str) -> tuple[dict[str, Market], dict[str, Market], dict[str, Market], dict[str, pd.Series]]:
    """Markets with zero, Binance's and stressed funding, and the rates. Nothing from a later stage."""
    end = STAGE_END[stage]
    rates = {}
    for t in crowding.MARKETS:
        f = pd.read_parquet(load.CLEAN / "binance" / f"{config.BY_TICKER[t].binance}_fundingRate.parquet")
        f = f[f["time"] < end]
        rates[t] = pd.Series(f["rate"].to_numpy(), index=pd.DatetimeIndex(f["time"]).floor("h"))
    # Prices stop where the signal does, so no position outlives it.
    end = min(end, min(r.index[-1] for r in rates.values()) + pd.Timedelta(hours=8))

    def cut(m: Market) -> Market:
        paid = None if m.funding is None else m.funding[m.funding["time"] < end]
        return Market(m.bars[m.bars["end"] <= end].reset_index(drop=True), m.taker_bp, m.maintenance, paid)

    kinds = ({t: cut(load.outside_market(t, mode)) for t in crowding.MARKETS} for mode in load.FUNDING_MODES)
    zero, source, stressed = kinds
    return zero, source, stressed, rates


def grown(equity: pd.Series) -> float:
    return equity.iloc[-1] / equity.iloc[0] - 1


def curve(markets, wanted: pd.DataFrame, cost: float = 1.0) -> pd.Series:
    return active(run({t: markets[t] for t in wanted}, wanted, Config(cost_multiplier=cost)), wanted)


def price_move(trades: pd.DataFrame, side: int) -> dict:
    """Average move in the bet's favor on one side, in bp, with its range."""
    chosen = trades[trades["side"] == side]
    name = "long" if side > 0 else "short"
    low, high = weekly_range(chosen, "opened", "gross_bp") if len(chosen) else (np.nan, np.nan)
    return {f"{name}_trades": len(chosen), f"{name}_gross_bp": chosen["gross_bp"].mean(),
            f"{name}_gross_low95": low, f"{name}_gross_high95": high}


def _draw(args) -> float:
    markets, side, seed, start = args
    return sharpe(daily_returns(part(curve(markets, crowding.targets(crowding.random_sides(side, seed))), start)),
                  draws=1)[0]


def evaluate(rule: str, stage: str, data, pool) -> tuple[dict, list[dict], pd.Series, pd.DataFrame]:
    zero, source, stressed, rates = data
    side = crowding.sides(rule, rates)
    wanted = crowding.targets(side)
    start = None if stage == "build" else CHECK_FROM
    main = run(zero, wanted)
    equity = part(active(main, wanted), start)

    def result(markets=zero, orders=wanted, cost=1.0) -> float:
        return grown(part(curve(markets, orders, cost), start))

    p = main.parts()
    trades = trade_table(main)
    trades = trades if start is None else trades[trades["opened"] >= start]
    gross_low, gross_high = weekly_range(trades, "opened", "gross_bp")
    hold = pd.DataFrame(crowding.LEG, index=wanted.index[:1], columns=wanted.columns)
    held = part(curve(zero, hold), start)
    row = {"rule": rule, "stage": stage, "from": (start or wanted.index[0]).date(), "to": equity.index[-1].date(),
           "trades": len(trades), "liquidations": main.liquidations, **measure(equity)}
    if stage == "build":
        row["gain_over_cost"] = p["price_moves"] / (p["fees"] + p["spread"])
    row |= {"gross_bp": trades["gross_bp"].mean(), "gross_low95": gross_low, "gross_high95": gross_high,
            "cost_bp": trades["cost_bp"].mean(), **price_move(trades, 1), **price_move(trades, -1),
            "return_long_side": result(orders=crowding.targets(side.clip(lower=0))),
            "return_short_side": result(orders=crowding.targets(side.clip(upper=0))),
            **{f"return_{t[2:5]}_alone": result(orders=crowding.targets(side[[t]])) for t in crowding.MARKETS},
            "return_binance_funding": result(source), "return_stressed_funding": result(stressed),
            "return_1.5x_costs": result(cost=1.5), "return_no_costs": result(cost=1e-9),
            "return_no_delay": result(orders=crowding.targets(side, pd.Timedelta(0))),
            "return_without_best_month": without_best_month(equity),
            "hold_return": grown(held), "hold_sharpe": summary(held)["sharpe"]}
    others = list(pool.map(_draw, [(zero, side, s, start) for s in range(DRAWS)], chunksize=10))
    row["random_sharpe_median"] = np.median(others)
    row["random_beaten_pct"] = np.mean([row["sharpe"] > s for s in others]) * 100
    if stage == "final":
        row["return_2024_2025"] = grown(part(equity, None, FINAL_FROM))
        row["return_2026"] = grown(part(equity, FINAL_FROM))
        row["return_after_paper"] = grown(part(equity, AFTER_PAPER))
    periods = [{"rule": rule, "stage": stage, "period": str(k), "return": v}
               for k, v in by_period(equity, "Y" if stage == "build" else "Q").items()]
    return row, periods, daily_returns(equity).rename(rule), trades.assign(rule=rule)


def kalshi_window() -> pd.DataFrame:
    """For information only: both rules on Kalshi's own quotes and funding, against Binance."""
    zero, source, _, rates = load_stage("final")
    end = zero[crowding.MARKETS[0]].bars["end"].iloc[-1]

    def cut(m: Market, funding: bool) -> Market:
        bars = m.bars[(m.bars["start"] >= KALSHI_FROM) & (m.bars["end"] <= end)].reset_index(drop=True)
        paid = m.funding[m.funding["time"] < end] if funding else None
        return Market(bars, m.taker_bp, m.maintenance, paid, m.funding_tick)

    real = {t: load.kalshi_market(t) for t in crowding.MARKETS}
    rows = []
    for rule in crowding.RULES:
        side = crowding.sides(rule, rates)
        side = side[side.index >= KALSHI_FROM]
        wanted = crowding.targets(side)
        for name, markets, funding in (("Kalshi", real, True), ("Kalshi, no funding", real, False),
                                       ("Binance, no funding", zero, False), ("Binance", source, True)):
            result = run({t: cut(m, funding) for t, m in markets.items()}, wanted)
            size = result.equity.mean()
            rows.append({"rule": rule, "prices": name, "from": wanted.index[0].date(), "to": end.date(),
                         "trades": len(trade_table(result)), "return": grown(result.equity),
                         "fees_and_spread": (result.fills["fee"] + result.fills["spread"]).sum() / size,
                         "funding_received": -result.payments["paid"].sum() / size,
                         "liquidations": result.liquidations})
    return pd.DataFrame(rows)


def report(reached: dict[str, str]) -> pd.DataFrame:
    """Statistics and chart of what was already opened. Runs no new stage."""
    readings = []
    for rule, stage in reached.items():
        zero, _, _, rates = load_stage(stage)
        wanted = crowding.targets(crowding.sides(rule, rates))
        hold = pd.DataFrame(crowding.LEG, index=wanted.index[:1], columns=wanted.columns)
        main = run(zero, wanted)
        readings.append(tearsheet.Reading(
            crowding.RULES[rule], main, active(main, wanted), None if stage == "build" else CHECK_FROM,
            {"Before fees and spread": curve(zero, wanted, 1e-9), "Holding BTC and ETH": curve(zero, hold)}))
    return tearsheet.save(NAME, "Betting against crowded crypto: cumulative P&L, share of starting account",
                          readings, main="Net of all costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGE_END, "kalshi", "report"])
    parser.add_argument("--rules", nargs="+", choices=list(crowding.RULES), default=list(crowding.RULES),
                        help="rules still alive")
    parser.add_argument("--reached", nargs="+", metavar="RULE:STAGE", default=[],
                        help="for report: the last stage each rule was opened to")
    args = parser.parse_args()
    if args.stage == "kalshi":
        table = kalshi_window()
        table.round(4).to_csv(TABLES / f"{NAME}_kalshi.csv", index=False)
        print(table.round(4).to_string())
        return
    if args.stage == "report":
        print(tearsheet.markdown(report(dict(r.split(":") for r in args.reached))))
        return
    data = load_stage(args.stage)
    rows, periods, returns, trades = [], [], [], []
    with ProcessPoolExecutor() as pool:
        for rule in args.rules:
            row, by, daily, bets = evaluate(rule, args.stage, data, pool)
            rows.append(row)
            periods += by
            returns.append(daily)
            trades.append(bets)
    table = pd.DataFrame(rows)
    chance = best_of_many(pd.concat(returns, axis=1).dropna(), len(crowding.RULES))
    table["chance_of_luck"] = table["rule"].map(chance)
    table.round(4).to_csv(TABLES / f"{NAME}_{args.stage}.csv", index=False)
    pd.DataFrame(periods).round(4).to_csv(TABLES / f"{NAME}_{args.stage}_periods.csv", index=False)
    pd.concat(trades).round(2).to_csv(TABLES / f"{NAME}_{args.stage}_trades.csv", index=False)
    print(table.round(4).T.to_string())
    print(pd.DataFrame(periods).pivot(index="period", columns="rule", values="return").round(3).to_string())


if __name__ == "__main__":
    main()
