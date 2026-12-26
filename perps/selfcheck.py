"""Run the backtester's three checks on real Kalshi candles.

These test the tool, not a strategy: entries are random, and the only edge is one
added to the prices on purpose.
"""

from __future__ import annotations

import json
from decimal import ROUND_DOWN, Decimal

import numpy as np
import pandas as pd

from perps import config, load
from perps.backtest import Config, run
from perps.rawstore import RawStore
from perps.stats import trade_table, weekly_range

SEEDS = 20
MIN_DAYS = 28


def by_hand() -> dict:
    """One real WTI trade, worked out from the raw responses in exact decimals."""
    ticker = "KXWTIFUTURE"
    enter, leave = pd.Timestamp("2026-12-21 15:00", tz="UTC"), pd.Timestamp("2026-12-22 21:00", tz="UTC")
    store = RawStore(config.DATA_DIR / "raw")
    candles = {c["end_period_ts"]: c for k in store.keys(f"kalshi/candles/{ticker}/60/")
               for c in json.loads(store.read(k))["candlesticks"]}
    paid = {f["funding_time"]: f for k in store.keys(f"kalshi/funding/{ticker}/")
            for f in json.loads(store.read(k), parse_float=Decimal)["funding_rates"]}

    def quote(end, side, field):
        return Decimal(candles[int(end.timestamp())][side][field])

    hour = pd.Timedelta(hours=1)
    middle = (quote(enter, "bid", "close") + quote(enter, "ask", "close")) / 2
    contracts = Decimal(10_000) / middle
    buy, sell = quote(enter + hour, "ask", "open"), quote(leave + hour, "bid", "open")
    fee = contracts * (buy + sell) * Decimal(str(config.TAKER_FEE_BP["energy"])) / 10_000
    funding = Decimal(0)
    for when, f in paid.items():
        if enter < pd.Timestamp(when) <= leave:
            each = (abs(Decimal(f["funding_rate"])) * Decimal(f["mark_price"])).quantize(
                Decimal("0.0001"), ROUND_DOWN)
            funding += contracts * each * (1 if f["funding_rate"] > 0 else -1)
    hand = float(contracts * (sell - buy) - fee - funding)
    result = run({ticker: load.kalshi_market(ticker)},
                 pd.DataFrame({ticker: [1.0, 0.0]}, index=[enter, leave]), Config())
    return {"check": "by hand", "market": ticker, "trades": 1, "expected": hand,
            "found": result.parts()["net"], "low95": np.nan, "high95": np.nan, "unit": "$",
            "ok": abs(hand - result.parts()["net"]) < 0.01}


def one_hour_trades(market, sides: np.ndarray, at: np.ndarray, name: str) -> pd.DataFrame:
    """Hold for one candle after each chosen candle closes."""
    ends = pd.DatetimeIndex(market.bars["end"])
    want = pd.concat([pd.DataFrame({name: sides}, index=ends[at]),
                      pd.DataFrame({name: 0.0}, index=ends[at + 1])]).sort_index()
    return trade_table(run({name: market}, want, Config()))


def expected_cost(market, at: np.ndarray) -> float:
    """Fees plus the quoted spread at the opens traded, straight from the candles."""
    b = market.bars
    half = ((b["ask_open"] - b["bid_open"]) / (b["ask_open"] + b["bid_open"]) * 1e4).to_numpy()
    return float(np.nanmean(half[at + 1]) + np.nanmean(half[at + 2]) + 2 * market.taker_bp)


def plant(market, at: np.ndarray, sides: np.ndarray, edge_bp: float):
    """Add ``edge_bp`` to the candle after each chosen one, in the chosen direction."""
    n = len(market.bars)
    step = np.zeros(n)
    step[at + 1] = sides * edge_bp / 1e4
    after = np.exp(np.cumsum(step))  # from that candle's close onward
    before = np.r_[1.0, after[:-1]]
    bars = market.bars.copy()
    for column in ("bid_open", "ask_open"):
        bars[column] *= before
    for column in ("bid_close", "ask_close", "close"):
        bars[column] *= after
    bars["low"] *= np.minimum(before, after)
    bars["high"] *= np.maximum(before, after)
    return type(market)(bars, market.taker_bp, market.maintenance)


def run_checks() -> pd.DataFrame:
    rows = [by_hand()]
    for info in config.MARKETS:
        t = info.ticker
        market = load.kalshi_market(t)
        market.funding = None  # random sides cancel funding; this isolates trading costs
        span = market.bars["end"].iloc[-1] - market.bars["end"].iloc[0]
        if span < pd.Timedelta(days=MIN_DAYS):
            continue
        at = np.arange(1, len(market.bars) - 3, 2)
        rng = np.random.default_rng(0)
        tables = [one_hour_trades(market, rng.choice([-1.0, 1.0], len(at)), at, t) for _ in range(SEEDS)]
        trades = pd.concat(tables)
        cost, found = -expected_cost(market, at), trades["net_bp"].mean()
        low, high = weekly_range(trades, "opened", "net_bp")
        rows.append({"check": "random entry", "market": t, "trades": len(trades), "expected": cost,
                     "found": found, "low95": low, "high95": high, "unit": "bp",
                     "ok": bool(low <= cost <= high and high < 0)})
        sides = rng.choice([-1.0, 1.0], len(at))
        # Each trade and its mirror image: price moves cancel, so only costs are left.
        both = pd.concat([one_hour_trades(market, s, at, t) for s in (sides, -sides)])["net_bp"].mean()
        rows.append({"check": "mirrored entry", "market": t, "trades": 2 * len(at), "expected": cost,
                     "found": both, "low95": np.nan, "high95": np.nan, "unit": "bp",
                     "ok": bool(abs(both - cost) < 0.05)})
        for edge in (0.0, -3 * cost):
            trades = one_hour_trades(plant(market, at, sides, edge), sides, at, t)
            low, high = weekly_range(trades, "opened", "net_bp")
            rows.append({"check": "planted signal" if edge else "nothing planted", "market": t,
                         "trades": len(trades), "expected": edge + cost, "found": trades["net_bp"].mean(),
                         "low95": low, "high95": high, "unit": "bp",
                         "ok": bool(low > 0 and low <= edge + cost <= high) if edge else bool(low <= 0)})
    return pd.DataFrame(rows)


def main() -> None:
    table = run_checks()
    out = config.REPORT_DIR / "tables" / "selfcheck.csv"
    table.round(4).to_csv(out, index=False)
    print(table.round(2).to_string())
