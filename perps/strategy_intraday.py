"""Test of strategies 4 (gas report day) and 6 (oil's last half hour).

python -m perps.strategy_intraday build    # cost check; then check, final only if it passes
python -m perps.strategy_intraday report   # statistics and P&L chart
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from perps import carry, config, databento, tearsheet
from perps.backtest import Config, Market, Result, bars_from_prices, run
from perps.intraday import Quotes, gas_trades, oil_trades
from perps.stats import summary, trade_table, weekly_range
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END, without_best_month

TABLES = config.REPORT_DIR / "tables"
FEE_BP = config.TAKER_FEE_BP["energy"]
DRAWS = 10_000
PAPER_ENDS = pd.Timestamp("2019-01-01")
READINGS = {
    "Gas, report day": ("gas", "NG", 11.4, gas_trades),
    "Oil W, report days": ("oil", "CL", 3.7, lambda q, d: oil_trades(q, d, True)),
    "Oil O, other days": ("oil", "CL", 3.7, lambda q, d: oil_trades(q, d, False)),
}
JUDGED_FROM = {"Gas, report day": PAPER_ENDS}  # the paper's own years decide nothing
REPORTED = dict.fromkeys(READINGS, "build")


def trading_days(root: str, end: pd.Timestamp) -> pd.DatetimeIndex:
    """Days on which the market settled."""
    settle = pd.read_parquet(databento.CLEAN / "settlements.parquet")
    symbology = json.loads((databento.CLEAN / "symbology.json").read_text())
    ids = carry.contract_calendar(symbology, root)[0]["id"]
    days = pd.DatetimeIndex(sorted(settle[settle["id"].isin(ids)]["day"].unique()))
    return days[days < end.tz_localize(None)]


def trades_for(name: str, stage: str) -> pd.DataFrame:
    source, root, _, rule = READINGS[name]
    end = STAGE_END[stage]
    return rule(Quotes.load(source, root, end), trading_days(root, end))


def account(name: str, trades: pd.DataFrame, cost: float = 1.0, side: float | None = None) -> Result:
    """The trades as one $10,000 account at 1x, filled at the middle made worse by Kalshi's costs."""
    minute = pd.Timedelta(minutes=1)
    # The backtester sizes on the last price seen. The candle before entry makes that
    # today's price, not the one at which last week's trade closed.
    prices = pd.concat([pd.DataFrame({"start": trades["opened"] - minute, "close": trades["entry"]}),
                        pd.DataFrame({"start": trades["opened"], "close": trades["entry"]}),
                        pd.DataFrame({"start": trades["closed"], "close": trades["exit"]})])
    prices = prices.sort_values("start", ignore_index=True)
    prices["end"] = prices["start"] + minute
    prices["open"] = prices["low"] = prices["high"] = prices["close"]
    sides = trades["side"].to_numpy() if side is None else np.full(len(trades), side)
    wanted = pd.concat([pd.Series(sides, index=trades["opened"]),
                        pd.Series(0.0, index=trades["closed"])]).sort_index()
    market = Market(bars_from_prices(prices, READINGS[name][2]), FEE_BP, 0.0)
    return run({name: market}, wanted.to_frame(name), Config(cost_multiplier=cost))


def describe(name: str, trades: pd.DataFrame) -> dict:
    result = account(name, trades)
    table, base = trade_table(result), summary(result.equity)
    low, high = weekly_range(table, "opened", "net_bp")
    gross = table["gross_bp"].to_numpy()
    flips = np.random.default_rng(0).choice([-1.0, 1.0], (DRAWS, len(table)))
    return {"trades": len(table), "gross_bp": gross.mean(), "cost_bp": table["cost_bp"].mean(),
            "gain_over_cost": gross.mean() / table["cost_bp"].mean(), "net_bp": table["net_bp"].mean(),
            "low95": low, "high95": high, "win_rate": (table["net_bp"] > 0).mean(), "longs": (table["side"] > 0).mean(),
            **base, "return_1.5x_costs": summary(account(name, trades, 1.5).equity)["total_return"],
            "return_no_costs": summary(account(name, trades, 1e-9).equity)["total_return"],
            "return_always_long": summary(account(name, trades, side=1.0).equity)["total_return"],
            "return_without_best_month": without_best_month(result.equity),
            "random_beaten_pct": float((flips @ gross < gross.sum()).mean() * 100)}


def periods(name: str, stage: str, trades: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The judged period first, then every year, for description."""
    day = trades["day"]
    if stage == "build":
        start = JUDGED_FROM.get(name)
        out = {"judged": trades if start is None else trades[day >= start]}
        if start is not None:
            out["paper's own years"] = trades[day < start]
    else:
        check, final = (t.tz_localize(None) for t in (CHECK_FROM, FINAL_FROM))
        out = {"judged": trades[day >= check], "2024-2025": trades[(day >= check) & (day < final)]}
        if stage == "final":
            out["2026"] = trades[day >= final]
    return out | {str(y): trades[day.dt.year == y] for y in sorted(day.dt.year.unique())}


def evaluate(stage: str, names: list[str]) -> pd.DataFrame:
    rows = [{"reading": n, "stage": stage, "period": period, **describe(n, piece)}
            for n in names for period, piece in periods(n, stage, trades_for(n, stage)).items() if len(piece)]
    table = pd.DataFrame(rows)
    table.round(4).to_csv(TABLES / f"strategy_intraday_{stage}.csv", index=False)
    return table


def report() -> pd.DataFrame:
    readings = []
    for name, stage in REPORTED.items():
        trades = periods(name, stage, trades_for(name, stage))["judged"]
        readings.append(tearsheet.Reading(
            f"{name}, {trades['day'].iloc[0].year} to {trades['day'].iloc[-1].year}", account(name, trades),
            lines={"Before fees and spread": account(name, trades, 1e-9).equity,
                   "Always long": account(name, trades, side=1.0).equity}))
    return tearsheet.save("strategy_intraday", "Strategies 4 and 6, gas report day and oil's last half hour: "
                          "cumulative P&L, share of starting account", readings, main="Net of all costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=[*STAGE_END, "report"])
    parser.add_argument("--readings", nargs="+", default=list(READINGS), choices=list(READINGS))
    args = parser.parse_args()
    if args.stage == "report":
        print(tearsheet.markdown(report()))
    else:
        print(evaluate(args.stage, args.readings).round(3).T.to_string())


if __name__ == "__main__":
    main()
