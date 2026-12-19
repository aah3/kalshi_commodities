"""Venue protocol. Phase 0 is discovery and quotes only — no order sends."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Instrument:
    symbol: str
    venue_symbol: str
    description: str
    quote_unit: str = "USD/bbl"


@dataclass(frozen=True)
class Quote:
    symbol: str
    venue_symbol: str
    bid: float | None
    ask: float | None
    last: float | None
    ts_utc: str | None = None

    @property
    def mid(self) -> float | None:
        if self.bid is not None and self.ask is not None:
            return (self.bid + self.ask) / 2.0
        return self.last


class Venue(Protocol):
    name: str

    def list_instruments(self) -> list[Instrument]:
        ...

    def get_quote(self, symbol: str) -> Quote:
        ...

    def session_open(self) -> bool:
        ...
