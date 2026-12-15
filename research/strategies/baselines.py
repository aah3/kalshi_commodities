"""Baseline strategies for comparison (flat / buy-and-hold)."""

from __future__ import annotations

from decimal import Decimal

from margin.decimal_util import dec
from research.strategies.base import StrategyContext
from research.strategies.overlays import apply_friday_flatten
from research.types import MarketEvent, StrategyIntent

_ZERO = Decimal("0")


class FlatStrategy:
    name = "flat"

    def on_event(self, event: MarketEvent, ctx: StrategyContext) -> StrategyIntent | None:
        if ctx.position != _ZERO:
            return StrategyIntent(_ZERO, "flat_baseline", reduce_only=True)
        return StrategyIntent(_ZERO, "flat_baseline")


class BuyAndHoldStrategy:
    name = "buy_and_hold"

    def __init__(self, target_quantity: Decimal | str | int = "10", *, friday_flatten: bool = True) -> None:
        self.target = abs(dec(target_quantity))
        self.friday_flatten = friday_flatten

    def on_event(self, event: MarketEvent, ctx: StrategyContext) -> StrategyIntent | None:
        intent = StrategyIntent(self.target, "buy_and_hold")
        return apply_friday_flatten(intent, ctx, enabled=self.friday_flatten)
