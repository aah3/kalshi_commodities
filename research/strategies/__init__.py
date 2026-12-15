"""Research strategies — never send real orders."""

from __future__ import annotations

from decimal import Decimal

from research.strategies.base import Strategy, StrategyContext
from research.strategies.baselines import BuyAndHoldStrategy, FlatStrategy
from research.strategies.funding_carry import FundingCarryConfig, FundingCarryStrategy

STRATEGY_REGISTRY: dict[str, type] = {
    "funding_carry": FundingCarryStrategy,
    "flat": FlatStrategy,
    "buy_and_hold": BuyAndHoldStrategy,
}


def build_strategy(name: str, **kwargs) -> Strategy:
    key = name.strip().lower().replace("-", "_")
    if key not in STRATEGY_REGISTRY:
        known = ", ".join(sorted(STRATEGY_REGISTRY))
        raise ValueError(f"unknown strategy {name!r}; choose from: {known}")
    if key == "funding_carry":
        from dataclasses import fields

        allowed = {f.name for f in fields(FundingCarryConfig)}
        raw = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
        if "target_contracts" in raw and not isinstance(raw["target_contracts"], Decimal):
            from decimal import Decimal as _D

            raw["target_contracts"] = _D(str(raw["target_contracts"]))
        return FundingCarryStrategy(FundingCarryConfig(**raw))
    if key == "buy_and_hold":
        qty = kwargs.get("quantity") or kwargs.get("target_quantity") or kwargs.get("target_contracts") or "10"
        return BuyAndHoldStrategy(target_quantity=qty)
    return FlatStrategy()


__all__ = [
    "STRATEGY_REGISTRY",
    "BuyAndHoldStrategy",
    "FlatStrategy",
    "FundingCarryConfig",
    "FundingCarryStrategy",
    "Strategy",
    "StrategyContext",
    "build_strategy",
]
