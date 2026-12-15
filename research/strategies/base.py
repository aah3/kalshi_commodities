"""Strategy protocol for research backtest / paper."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from research.types import MarketEvent, StrategyIntent


@dataclass
class StrategyContext:
    """Read-only view of sim state passed into strategies."""

    position: Decimal
    cash: Decimal
    equity: Decimal
    mark: Decimal | None
    best_bid: Decimal | None
    best_ask: Decimal | None
    session_open: bool
    funding_rate_estimate: Decimal | None
    funding_mark: Decimal | None
    premium_index: Decimal | None
    funding_deadband: Decimal | None
    funding_cap: Decimal | None
    halt_sources: list[Any]
    ts_ms: int
    ticker: str


class Strategy(Protocol):
    name: str

    def on_event(self, event: MarketEvent, ctx: StrategyContext) -> StrategyIntent | None:
        """Return desired target position, or None to leave unchanged."""
        ...
