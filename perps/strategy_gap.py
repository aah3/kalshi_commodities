"""Test of the gold gap snapback. See docs/perps/rules/strategy-gold-gap.md.

python -m perps.strategy_gap download   # Binance one-minute gold prices
python -m perps.strategy_gap run        # the test, its tables and its chart
"""

from __future__ import annotations

import argparse
import hashlib

import numpy as np
import pandas as pd

from perps import config, gap, load, tearsheet
from perps.backtest import Config, Result, run
from perps.clean import binance_klines
from perps.download import list_s3
from perps.http import Client
from perps.rawstore import RawStore
from perps.stats import DAYS_A_YEAR, by_period, daily_returns, summary, trade_table, weekly_range

TICKER, SYMBOL = "KXGOLDPERP", "XAUUSDT"
FIRST_MONTH = "2026-09"  # Kalshi gold began on 2026-09-10
TABLES = config.REPORT_DIR / "tables"
SLIPPAGE_BP = 0.36
CONTRACTS_AN_OUNCE = 1000  # a Kalshi contract is 0.001 oz; Binance quotes one ounce
MIN_TRADES = 30
COINS = 10_000
KEYS = "binance_minute/"  # apart from the hourly files, which clean.py finds by prefix


def download(log=print) -> None:
    client, store, base = Client(), RawStore(config.DATA_DIR / "raw"), "data/futures/um"
    months = {k: v for k, v in list_s3(client, f"{base}/monthly/klines/{SYMBOL}/1m/").items()
              if k[-11:-4] >= FIRST_MONTH}
    newest = max(k[-11:-4] for k in months)
    days = {k: v for k, v in list_s3(client, f"{base}/daily/klines/{SYMBOL}/1m/").items()
            if k[-14:-7] > newest}
    for key, etag in {**months, **days}.items():
        name = KEYS + key.removeprefix(base + "/")
        if store.has_final(name):
            continue
        body = client.get(f"{config.BINANCE}/{key}").content
        if "-" not in etag and hashlib.md5(body).hexdigest() != etag:
            raise ValueError(f"checksum mismatch for {key}")
        store.save(name, body, f"{config.BINANCE}/{key}", True)
    log(f"{SYMBOL}: {len(months)} months, {len(days)} days of one-minute candles")


def reference() -> pd.Series:
    """Binance's last price at the close of each minute, for one Kalshi contract's worth."""
    store = RawStore(config.DATA_DIR / "raw")
    rows = binance_klines([store.read(k) for k in store.keys(KEYS)], minutes=1)
    return rows.set_index("end")["close"] / CONTRACTS_AN_OUNCE


def signal(market) -> tuple[pd.DataFrame, pd.Series]:
    kalshi = market.bars.set_index("end")["close"]
    table = gap.drift(kalshi, reference())
    return table, gap.decide(table["drift"])


def orders(wanted: pd.Series, delay: int = 0) -> pd.DataFrame:
    frame = wanted.to_frame(TICKER)
    frame.index = frame.index + pd.Timedelta(minutes=delay)
    return frame


def coin_flips(trades: pd.DataFrame, draws: int = COINS, seed: int = 0) -> np.ndarray:
    """Average net bp a trade with every side chosen by a coin: same times, same costs."""
    side = np.random.default_rng(seed).choice([-1.0, 1.0], (draws, len(trades)))
    return (side @ (trades["gross_bp"] - trades["funding_bp"]).to_numpy() / len(trades)
            - trades["cost_bp"].mean())


def who_moved(trades: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    """Split each trade's price move, in the trade's favour, into the gap closing and Binance moving.

    Measured between the last minute closes before each fill, so it leaves out the first
    instant after the decision and does not add up exactly to gross_bp.
    """
    seen = table.loc[:, ["kalshi", "reference", "drift"]]
    at = lambda times: seen.iloc[seen.index.searchsorted(times, "right") - 1]  # noqa: E731
    a, b = at(trades["opened"]), at(trades["closed"])
    side = trades["side"].to_numpy()
    out = trades.copy()
    out["entry_drift"] = a["drift"].to_numpy()
    kalshi = side * (b["kalshi"].to_numpy() / a["kalshi"].to_numpy() - 1) * 1e4
    out["binance_bp"] = side * (b["reference"].to_numpy() / a["reference"].to_numpy() - 1) * 1e4
    out["gap_closed_bp"] = kalshi - out["binance_bp"]
    out["minutes"] = (trades["closed"] - trades["opened"]) / pd.Timedelta(minutes=1)
    return out


def total(result: Result) -> float:
    return result.equity.iloc[-1] / result.equity.iloc[0] - 1


def group_row(name: str, t: pd.DataFrame) -> dict:
    low, high = weekly_range(t, "opened", "net_bp")
    closed = weekly_range(t, "opened", "gap_closed_bp")
    return {"group": name, "trades": len(t), "win_rate": (t["net_bp"] > 0).mean(),
            "gross_bp": t["gross_bp"].mean(), "cost_bp": t["cost_bp"].mean(),
            "funding_bp": t["funding_bp"].mean(), "net_bp": t["net_bp"].mean(),
            "net_low95": low, "net_high95": high, "gap_closed_bp": t["gap_closed_bp"].mean(),
            "gap_closed_low95": closed[0], "gap_closed_high95": closed[1],
            "binance_bp": t["binance_bp"].mean(), "median_minutes": t["minutes"].median()}


def evaluate() -> tuple[dict, pd.DataFrame, pd.DataFrame, Result, dict[str, pd.Series]]:
    market = load.kalshi_market(TICKER, 1)
    table, wanted = signal(market)
    markets, base = {TICKER: market}, Config(slippage_bp=SLIPPAGE_BP)
    result = run(markets, orders(wanted), base)
    trades = who_moved(trade_table(result), table)
    dearer = run(markets, orders(wanted), Config(slippage_bp=SLIPPAGE_BP, cost_multiplier=1.5))
    late = run(markets, orders(wanted, 1), base)
    late_trades = who_moved(trade_table(late), table)
    hold = run(markets, orders(pd.Series(1.0, index=table["drift"].dropna().index[:1])), base)

    stats, months = summary(result.equity), by_period(result.equity, "M")
    returns = daily_returns(result.equity)
    low, high = weekly_range(pd.DataFrame({"day": returns.index, "r": returns.to_numpy()}), "day", "r")
    p, coins = result.parts(), coin_flips(trades)
    drifted = table["drift"].dropna()
    row = {
        "from": result.equity.index[0].date(), "to": result.equity.index[-1].date(), "minutes_with_signal": len(drifted),
        "drift_std_bp": drifted.std(), "share_of_minutes_past_entry": (drifted.abs() >= gap.ENTRY_BP).mean(),
        "trades": len(trades), "timed_out_share": (trades["minutes"] >= 60).mean(),
        "gross_bp": trades["gross_bp"].mean(), "cost_bp": trades["cost_bp"].mean(),
        "gross_over_cost": trades["gross_bp"].mean() / trades["cost_bp"].mean(),
        "net_total": total(result), "return_a_year": stats["return_a_year"],
        "mean_low95_a_year": low * DAYS_A_YEAR, "mean_high95_a_year": high * DAYS_A_YEAR,
        "sharpe": stats["sharpe"], "sharpe_low95": stats["sharpe_low95"], "sharpe_high95": stats["sharpe_high95"],
        "worst_fall": stats["worst_fall"], "liquidations": result.liquidations,
        "price_moves_usd": p["price_moves"], "fees_usd": p["fees"], "spread_usd": p["spread"],
        "slippage_usd": p["slippage"], "funding_usd": p["funding"], "net_usd": p["net"],
        "net_total_1.5x_costs": total(dearer),
        "net_total_without_best_month": (1 + months.drop(months.idxmax())).prod() - 1,
        "net_total_one_minute_later": total(late), "gross_bp_one_minute_later": late_trades["gross_bp"].mean(),
        "hold_gold_total": total(hold), "beats_coin_flips": (trades["net_bp"].mean() > coins).mean(),
        "coin_flip_net_bp": coins.mean(),
    }
    passes = {"cost check": row["gross_over_cost"] >= 2, "net return": row["net_total"] > 0, "range": low > 0,
              "1.5x costs": row["net_total_1.5x_costs"] > 0,
              "best month": row["net_total_without_best_month"] > 0,
              "one minute later": row["net_total_one_minute_later"] > 0}
    row["fails_on"] = "; ".join(k for k, ok in passes.items() if not ok)
    row["too_few"] = len(trades) < MIN_TRADES

    eastern = trades["opened"].dt.tz_convert(config.EASTERN)
    weekend = eastern.dt.dayofweek >= 5
    groups = [group_row("all", trades), group_row("one minute later", late_trades),
              group_row("weekday", trades[~weekend]), group_row("weekend", trades[weekend])]
    groups += [group_row(str(m), t) for m, t in trades.groupby(eastern.dt.tz_localize(None).dt.to_period("M"))]
    return row, pd.DataFrame(groups), trades, result, {"Every order one minute later": late.equity}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["download", "run"])
    if parser.parse_args().command == "download":
        return download()
    row, groups, trades, result, lines = evaluate()
    pd.DataFrame([row]).round(5).to_csv(TABLES / "strategy_gap.csv", index=False)
    groups.round(4).to_csv(TABLES / "strategy_gap_groups.csv", index=False)
    trades.to_csv(TABLES / "strategy_gap_trades.csv", index=False, float_format="%.4f")
    reading = tearsheet.Reading("Gold gap snapback", result, lines=lines)
    tearsheet.save("strategy_gap", "Gold gap snapback: cumulative P&L, share of starting account", [reading])
    print(pd.Series(row).to_string(), "\n", groups.round(2).to_string())


if __name__ == "__main__":
    main()
