"""Markets, hosts and folder layout for the perps data set."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "perps"  # git-ignored
REPORT_DIR = ROOT / "docs" / "perps"  # committed

KALSHI = "https://external-api.kalshi.com/trade-api/v2/margin"
BINANCE = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
SPOT = "https://raw.githubusercontent.com/datasets"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart"
EASTERN = "America/New_York"

# Lowest tier, trades cleared through an FCM member, basis points of notional a side.
# CFTC filing of 2026-10-19 (rules10182634487.pdf); unchanged in that of 2026-12-15.
TAKER_FEE_BP = {"crypto": 12.0, "energy": 2.4, "metals": 0.72}
MAKER_FEE_BP = {"crypto": 2.0, "energy": 0.4, "metals": 0.12}

# Nothing on Kalshi margin predates this; it only bounds the first-candle probe.
EPOCH = "2026-05-01"
MAX_CANDLES = 5000


@dataclass(frozen=True)
class Market:
    ticker: str
    group: str
    binance: str | None = None  # closest Binance USD-M contract
    spot: str | None = None  # name in SPOT_SERIES


MARKETS = (
    Market("KXBTCPERP", "crypto", "BTCUSDT"),
    Market("KXETHPERP", "crypto", "ETHUSDT"),
    Market("KXSOLPERP", "crypto", "SOLUSDT"),
    Market("KXXRPPERP", "crypto", "XRPUSDT"),
    Market("KXGOLDPERP", "metals", "XAUUSDT"),
    Market("KXSILVERPERP", "metals", "XAGUSDT"),
    Market("KXPLATINUMPERP", "metals", "XPTUSDT"),
    Market("KXPALLADIUMPERP", "metals", "XPDUSDT"),
    Market("KXCOPPERPERP", "metals", "COPPERUSDT"),
    Market("KXWTIFUTURE", "energy", "CLUSDT", "wti"),
    Market("KXBRENTFUTURE", "energy", "BZUSDT", "brent"),
    Market("KXHHGASFUTURE", "energy", "NATGASUSDT", "henry_hub"),
    Market("KXRBOBFUTURE", "energy"),
    Market("KXDIESELFUTURE", "energy"),
    Market("KXTTFFUTURE", "energy"),
)
BY_TICKER = {m.ticker: m for m in MARKETS}

# Binance contracts also stored minute by minute, for the Sunday reopen.
MINUTE_SYMBOLS = ("CLUSDT", "BZUSDT")

SPOT_SERIES = {
    "wti": "oil-prices/main/data/wti-daily.csv",
    "brent": "oil-prices/main/data/brent-daily.csv",
    "henry_hub": "natural-gas/main/data/daily.csv",
}

# Funds that hold the futures or the metal: free, tradable, no roll jumps.
FUNDS = {
    "KXWTIFUTURE": "USO",
    "KXBRENTFUTURE": "BNO",
    "KXHHGASFUTURE": "UNG",
    "KXRBOBFUTURE": "UGA",
    "KXGOLDPERP": "GLD",
    "KXSILVERPERP": "SLV",
    "KXPLATINUMPERP": "PPLT",
    "KXPALLADIUMPERP": "PALL",
    "KXCOPPERPERP": "CPER",  # holds copper futures; the other metals funds hold the metal
}
BILL = "^IRX"  # 13-week Treasury bill, percent a year
OVX = "^OVX"  # Cboe crude oil volatility index: 30-day, from options on USO, from 2007-05

# What a hedged short holds instead of the asset: hourly history comes from Yahoo.
HEDGES = {"KXGOLDPERP": "GLDM", "KXSILVERPERP": "SIVR", "KXBTCPERP": "IBIT", "KXXRPPERP": "XRP"}

# Contract months behind the constant one-month indexes, nearest first, with the days
# between their last trading days. Yahoo drops a contract once it expires, so save them.
CURVE_PAIRS = {
    "KXHHGASFUTURE": ("NGF27.NYM", "NGG27.NYM", 30, "2026-11-27"),
    "KXBRENTFUTURE": ("BZG27.NYM", "BZH27.NYM", 29, "2026-12-01"),
    "KXWTIFUTURE": ("CLG27.NYM", "CLH27.NYM", 31, "2026-12-21"),
}
