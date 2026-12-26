"""Build backtest markets from the clean data set."""

from __future__ import annotations

import pandas as pd

from perps import config
from perps.backtest import Market, bars_from_prices, funding_against

CLEAN = config.DATA_DIR / "clean"
WIDE_BP = 50  # past this a quote is an emptied book: no trade, no mark, orders wait
INITIAL_TO_MAINTENANCE = 1.3  # Kalshi: initial margin is 1.3 x maintenance
KALSHI_TICK = 0.0001
FUNDING_MODES = ("zero", "source", "stressed")


def maintenance(ticker: str) -> float:
    """Share of notional below which Kalshi liquidates, for a small position today."""
    table = pd.read_parquet(CLEAN / "instruments.parquet").set_index("ticker")
    return 1 / (INITIAL_TO_MAINTENANCE * float(table.at[ticker, "leverage_estimate"]))


def kalshi_funding(ticker: str) -> pd.DataFrame:
    return pd.read_parquet(CLEAN / "funding" / f"{ticker}.parquet")[["time", "rate", "mark"]]


def kalshi_bars(ticker: str, period: int) -> pd.DataFrame:
    """Kalshi's own quotes. Missing or very wide ones stay missing."""
    raw = pd.read_parquet(CLEAN / "candles" / f"{ticker}_{period}.parquet")
    raw = raw[raw["in_session"]].reset_index(drop=True)
    out = raw[["start", "end"]].copy()
    for when in ("open", "close"):
        bid, ask = raw[f"bid_{when}"], raw[f"ask_{when}"]
        middle = (bid + ask) / 2
        usable = (ask > bid) & ((ask - bid) / middle * 1e4 <= WIDE_BP)
        out[f"bid_{when}"], out[f"ask_{when}"] = bid.where(usable), ask.where(usable)
        if when == "close":
            out["close"] = middle.where(usable)
    # The lowest ask and highest bid show real moves; a pulled quote cannot fake them.
    out["low"], out["high"] = raw["ask_low"], raw["bid_high"]
    out["trade_low"], out["trade_high"] = raw["price_low"], raw["price_high"]
    return out


def kalshi_market(ticker: str, period: int = 60) -> Market:
    return Market(kalshi_bars(ticker, period), config.TAKER_FEE_BP[config.BY_TICKER[ticker].group],
                  maintenance(ticker), kalshi_funding(ticker), KALSHI_TICK)


def assumed_spread_bp(ticker: str) -> float:
    """Kalshi's 90th-percentile spread, the dearer of all history and the last 30 days."""
    table = pd.read_csv(config.REPORT_DIR / "tables" / "spread.csv").set_index("ticker")
    return float(table.loc[ticker, ["p90_bp", "last30d_p90_bp"]].max())


def stress_rate(ticker: str) -> float:
    """90th percentile of the size of a day's Kalshi funding."""
    paid = kalshi_funding(ticker)
    day = paid["time"].dt.tz_convert(config.EASTERN).dt.date
    return float(paid.groupby(day)["rate"].sum().abs().quantile(0.9))


def outside_market(ticker: str, funding: str) -> Market:
    """Binance prices with Kalshi's costs. ``funding`` is one of FUNDING_MODES.

    "source" is Binance's own funding, which does not match Kalshi's. "stressed"
    makes every position pay a bad Kalshi day's funding, every day.
    """
    if funding not in FUNDING_MODES:
        raise ValueError(f"funding must be one of {FUNDING_MODES}")
    info = config.BY_TICKER[ticker]
    prices = pd.read_parquet(CLEAN / "binance" / f"{info.binance}_klines.parquet")
    prices.insert(0, "start", prices["end"] - pd.Timedelta(hours=1))
    paid = None
    if funding != "zero":
        paid = pd.read_parquet(CLEAN / "binance" / f"{info.binance}_fundingRate.parquet")[["time", "rate"]]
    if funding == "stressed":
        days = (paid["time"].iloc[-1] - paid["time"].iloc[0]) / pd.Timedelta(days=1)
        paid = funding_against(paid, stress_rate(ticker) * days / (len(paid) - 1))
    return Market(bars_from_prices(prices, assumed_spread_bp(ticker)),
                  config.TAKER_FEE_BP[info.group], maintenance(ticker), paid)
