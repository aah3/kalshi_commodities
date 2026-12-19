"""Kalshi energy adapter. Maps framework symbols to existing margin tickers.

Quote lookup uses the paper fixture unless a live mark is injected. Live REST
quotes stay on the existing CLI (`python cli.py book`) so this adapter cannot
become a second order path.
"""

from __future__ import annotations

from energy.venues.base import Instrument, Quote
from energy.venues.paper import PaperVenue

KALSHI_SYMBOLS: dict[str, str] = {
    "BRENT": "KXBRENTFUTURE",
    "WTI": "KXWTIFUTURE",
    "HH": "KXHHGASFUTURE",
    "RBOB": "KXRBOBFUTURE",
    "DIESEL": "KXDIESELFUTURE",
}

_DESCRIPTIONS = {
    "BRENT": "Kalshi Brent constant 1-month",
    "WTI": "Kalshi WTI constant 1-month",
    "HH": "Kalshi Henry Hub constant 1-month",
    "RBOB": "Kalshi RBOB rolling two-month",
    "DIESEL": "Kalshi diesel rolling two-month",
}


class KalshiVenue:
    name = "kalshi"

    def __init__(self, marks: dict[str, float] | None = None) -> None:
        self._marks = {k.upper(): v for k, v in (marks or {}).items()}
        self._paper = PaperVenue()

    def list_instruments(self) -> list[Instrument]:
        return [
            Instrument(symbol, ticker, _DESCRIPTIONS[symbol])
            for symbol, ticker in KALSHI_SYMBOLS.items()
        ]

    def get_quote(self, symbol: str) -> Quote:
        key = symbol.strip().upper()
        if key not in KALSHI_SYMBOLS:
            raise KeyError(f"unknown Kalshi framework symbol {symbol!r}")
        ticker = KALSHI_SYMBOLS[key]
        if key in self._marks:
            last = self._marks[key]
            return Quote(key, ticker, last, last, last)
        if key in ("BRENT", "WTI"):
            paper = self._paper.get_quote(key)
            return Quote(key, ticker, paper.bid, paper.ask, paper.last, paper.ts_utc)
        return Quote(key, ticker, None, None, None)

    def session_open(self) -> bool:
        # Session calendar stays on the existing runner. Assume open for discovery.
        return True
