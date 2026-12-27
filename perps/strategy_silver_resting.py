"""Test of silver reversal with resting orders. See docs/perps/rules/strategy-silver-resting.md.

python -m perps.strategy_silver_resting download   # Kalshi's trades and Binance minutes, a few minutes
python -m perps.strategy_silver_resting reversal   # step A
python -m perps.strategy_silver_resting fills      # step B, its tables and its chart
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import clean, config, load, resting, reversal, tape, tearsheet
from perps.rawstore import RawStore
from perps.sessions import session_minutes
from perps.stats import DAYS_A_YEAR, by_period, daily_returns, summary, trade_table, weekly_range

TICKER, SYMBOL = "KXSILVERPERP", "XAGUSDT"
KALSHI_START = pd.Timestamp("2026-09-10 14:00", tz="UTC")
KALSHI_END = pd.Timestamp("2026-12-26 02:12", tz="UTC")
TABLES = config.REPORT_DIR / "tables"
COSTS = resting.Costs(config.MAKER_FEE_BP["metals"], config.TAKER_FEE_BP["metals"], 0.91)
DRAWS, BATCH = 1000, 25
MIN_TRADES = 30


def download() -> None:
    tape.binance_download(SYMBOL)
    tape.download(TICKER, f"{KALSHI_START:%Y-%m-%d}", f"{KALSHI_END:%Y-%m-%d}")


# Step A

def outside() -> reversal.Series:
    close = tape.binance_minutes(SYMBOL)
    close = close[close.index <= KALSHI_START]
    slot = ((close.index - close.index[0]) // pd.Timedelta(minutes=1)).to_numpy()
    return reversal.Series("Silver", "metals", slot, close.index.tz_localize(None).to_numpy("datetime64[ns]"),
                           close.to_numpy(), resting.HALF_LIFE)


def draw(seeds: range) -> np.ndarray:
    s = outside()
    return reversal.measure(s, [resting.HORIZON], reversal.flips(s.time, seeds), skip=1)


def half(s: reversal.Series, second: bool) -> reversal.Series:
    cut = np.searchsorted(s.slot, (s.slot[0] + s.slot[-1]) // 2)
    p = slice(cut, None) if second else slice(None, cut)
    return reversal.Series(s.name, s.group, s.slot[p], s.time[p], s.price[p], s.half_life)


def step_a() -> dict:
    s, h = outside(), [resting.HORIZON]
    with ProcessPoolExecutor(4) as pool:
        null = np.concatenate(list(pool.map(draw, [range(a, a + BATCH) for a in range(0, DRAWS, BATCH)])))
    found = reversal.measure(s, h, skip=1)
    z, chance, _ = reversal.chances(found, null)
    large, every = reversal.bets(s, h[0], 1, True), reversal.bets(s, h[0], 1)
    weeks = pd.DatetimeIndex(large["time"]).to_period("W").asi8
    gain, low, high = reversal.mean_range(large["gross"].to_numpy(), weeks)
    row = {"from": s.time[0], "to": s.time[-1], "minutes": len(s.price), "given_back": found[0], "z": z[0], "chance": chance[0],
           "no_minute_skipped": reversal.measure(s, h)[0], "first_half": reversal.measure(half(s, False), h, skip=1)[0],
           "second_half": reversal.measure(half(s, True), h, skip=1)[0], "every_gross_bp": every["gross"].mean(),
           "large_moves": len(large), "large_gross_bp": gain, "large_low95": low, "large_high95": high}
    checks = {"chance": chance[0] < 0.05, "positive": found[0] > 0, "both halves": min(row["first_half"], row["second_half"]) > 0,
              "large moves gain": gain > 0}
    return row | {"fails_on": "; ".join(k for k, ok in checks.items() if not ok)}


# Step B

def silver_bars() -> pd.DataFrame:
    """Kalshi's minute quotes, built from the raw files if they are not clean yet."""
    path = load.CLEAN / "candles" / f"{TICKER}_1.parquet"
    if not path.exists():
        store = RawStore(config.DATA_DIR / "raw")
        rows = [c for k in store.keys(f"kalshi/candles/{TICKER}/1/") for c in json.loads(store.read(k))["candlesticks"]]
        frame = clean.candles_frame(rows, 1)
        frame["in_session"] = frame["start"].isin(session_minutes(frame["start"]))
        clean._write(frame, path)
        paid = [f for k in store.keys(f"kalshi/funding/{TICKER}/") for f in json.loads(store.read(k))["funding_rates"]]
        clean._write(clean.funding_frame(paid), load.CLEAN / "funding" / f"{TICKER}.parquet")
    bars = load.kalshi_bars(TICKER, 1)
    return bars[(bars["end"] > KALSHI_START) & (bars["end"] <= KALSHI_END)].reset_index(drop=True)


def after_signal(bars: pd.DataFrame, placed: pd.DataFrame) -> pd.DataFrame:
    """Move of the mid in the bet's favour over the horizon, from the mid when the order was placed."""
    mid = bars.set_index("end")["close"]
    then = mid.reindex(placed["time"] + pd.Timedelta(minutes=resting.HORIZON)).to_numpy()
    out = placed.assign(share=placed["filled"] / placed["size"])
    out["mid_move_bp"] = placed["side"] * (then / mid.reindex(placed["time"]).to_numpy() - 1) * 1e4
    return out


def total(result) -> float:
    return result.equity.iloc[-1] / result.equity.iloc[0] - 1


def group_row(name: str, t: pd.DataFrame) -> dict:
    low, high = weekly_range(t, "opened", "net_bp")
    return {"group": name, "trades": len(t), "win_rate": (t["net_bp"] > 0).mean(), "gross_bp": t["gross_bp"].mean(),
            "cost_bp": t["cost_bp"].mean(), "funding_bp": t["funding_bp"].mean(), "net_bp": t["net_bp"].mean(),
            "net_low95": low, "net_high95": high,
            "median_minutes": ((t["closed"] - t["opened"]) / pd.Timedelta(minutes=1)).median()}


def judge(name: str, bars, trades, funding, mode: str):
    def go(**kwargs):
        return resting.simulate(bars, trades, funding, kwargs.pop("costs", COSTS), mode, **kwargs)

    result, placed = go()
    dearer, _ = go(costs=resting.Costs(COSTS.maker_bp, COSTS.taker_bp, COSTS.slippage_bp, 1.5))
    late, _ = go(delay=1)
    table, months, stats = trade_table(result), by_period(result.equity, "M"), summary(result.equity)
    returns = daily_returns(result.equity)
    low, high = weekly_range(pd.DataFrame({"day": returns.index, "r": returns.to_numpy()}), "day", "r")
    seen = after_signal(bars, placed)
    filled, forced = seen["share"] > 0, result.fills["reason"].eq("forced").sum()
    p = result.parts()
    row = {
        "reading": name, "from": bars["end"].iloc[0], "to": bars["end"].iloc[-1], "orders": len(placed),
        "orders_filled_any": filled.mean(), "average_share_filled": seen["share"].mean(), "trades": len(table),
        "forced_exit_share": forced / max(len(table), 1),
        "mid_move_bp_all": seen["mid_move_bp"].mean(), "mid_move_bp_filled": seen.loc[filled, "mid_move_bp"].mean(),
        "mid_move_bp_missed": seen.loc[~filled, "mid_move_bp"].mean(),
        "gross_bp": table["gross_bp"].mean(), "cost_bp": table["cost_bp"].mean(), "net_bp": table["net_bp"].mean(),
        "gross_over_cost": table["gross_bp"].mean() / table["cost_bp"].mean(), "net_total": total(result),
        "mean_low95_a_year": low * DAYS_A_YEAR, "mean_high95_a_year": high * DAYS_A_YEAR,
        "sharpe": stats["sharpe"], "sharpe_low95": stats["sharpe_low95"], "sharpe_high95": stats["sharpe_high95"],
        "worst_fall": stats["worst_fall"], "price_moves_usd": p["price_moves"], "fees_usd": p["fees"], "spread_usd": p["spread"],
        "slippage_usd": p["slippage"], "funding_usd": p["funding"], "net_usd": p["net"],
        "net_total_1.5x_costs": total(dearer), "net_total_without_best_month": (1 + months.drop(months.idxmax())).prod() - 1,
        "net_total_one_minute_later": total(late),
    }
    checks = {"cost check": row["gross_over_cost"] >= 2, "net return": row["net_total"] > 0, "range": low > 0,
              "1.5x costs": row["net_total_1.5x_costs"] > 0, "best month": row["net_total_without_best_month"] > 0,
              "one minute later": row["net_total_one_minute_later"] > 0}
    row["fails_on"] = "; ".join(k for k, ok in checks.items() if not ok)
    row["too_few"] = len(table) < MIN_TRADES
    eastern = table["opened"].dt.tz_convert(config.EASTERN)
    weekend = eastern.dt.dayofweek >= 5
    groups = [group_row("all", table), group_row("weekday", table[~weekend]), group_row("weekend", table[weekend]),
              group_row("long", table[table["side"] > 0]), group_row("short", table[table["side"] < 0])]
    groups += [group_row(str(m), t) for m, t in table.groupby(eastern.dt.tz_localize(None).dt.to_period("M"))]
    return row, pd.DataFrame(groups).assign(reading=name), table, result


def step_b() -> pd.DataFrame:
    bars = silver_bars()
    trades = tape.trades(TICKER, KALSHI_START, KALSHI_END + pd.Timedelta(minutes=1))
    funding = load.kalshi_funding(TICKER)
    names = {resting.STRICT: "Strict fills", resting.TOUCH: "Best-case fills", resting.MARKET: "Market orders"}
    runs = {mode: judge(name, bars, trades, funding, mode) for mode, name in names.items()}
    table = pd.DataFrame([r[0] for r in runs.values()])
    table.to_csv(TABLES / "strategy_silver_resting.csv", index=False, float_format="%.5g")
    pd.concat([r[1] for r in runs.values()]).round(4).to_csv(TABLES / "strategy_silver_resting_groups.csv", index=False)
    runs[resting.STRICT][2].to_csv(TABLES / "strategy_silver_resting_trades.csv", index=False, float_format="%.4f")
    readings = [tearsheet.Reading(names[m] + (", the verdict" if m == resting.STRICT else ", information only"), runs[m][3])
                for m in names]
    tearsheet.save("strategy_silver_resting", "Silver reversal with resting orders: cumulative P&L, share of starting account",
                   readings)
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["download", "reversal", "fills"])
    command = parser.parse_args().command
    if command == "download":
        download()
    elif command == "reversal":
        row = step_a()
        pd.DataFrame([row]).to_csv(TABLES / "strategy_silver_resting_reversal.csv", index=False, float_format="%.5g")
        print(pd.Series(row).to_string())
    else:
        print(step_b().T.to_string())


if __name__ == "__main__":
    main()
