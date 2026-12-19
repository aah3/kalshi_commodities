"""Offline paper venue with fixture quotes. Never sends orders."""

from __future__ import annotations

from energy.venues.base import Instrument, Quote

_INSTRUMENTS = (
    Instrument("BRENT", "PAPER_BRENT", "Paper Brent"),
    Instrument("WTI", "PAPER_WTI", "Paper WTI"),
)

_QUOTES = {
    "BRENT": Quote("BRENT", "PAPER_BRENT", 89.90, 90.10, 90.02, "2026-12-18T21:00:00Z"),
    "WTI": Quote("WTI", "PAPER_WTI", 81.15, 81.35, 81.25, "2026-12-18T21:00:00Z"),
}


class PaperVenue:
    name = "paper"

    def list_instruments(self) -> list[Instrument]:
        return list(_INSTRUMENTS)

    def get_quote(self, symbol: str) -> Quote:
        key = symbol.strip().upper()
        if key not in _QUOTES:
            raise KeyError(f"unknown paper symbol {symbol!r}")
        return _QUOTES[key]

    def session_open(self) -> bool:
        return True
