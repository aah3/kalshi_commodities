"""Research strategies — never send real orders."""

from __future__ import annotations

from decimal import Decimal

from research.strategies.base import Strategy, StrategyContext
from research.strategies.baselines import BuyAndHoldStrategy, FlatStrategy
from research.strategies.brent_wti_spread import BrentWtiSpreadConfig, BrentWtiSpreadStrategy
from research.strategies.commodity_zscore import CommodityZScoreConfig, CommodityZScoreStrategy
from research.strategies.funding_carry import FundingCarryConfig, FundingCarryStrategy

STRATEGY_REGISTRY: dict[str, type] = {
    "funding_carry": FundingCarryStrategy,
    "brent_wti_spread": BrentWtiSpreadStrategy,
    "commodity_zscore": CommodityZScoreStrategy,
    "flat": FlatStrategy,
    "buy_and_hold": BuyAndHoldStrategy,
}

MULTI_LEG_STRATEGIES = frozenset({"brent_wti_spread"})


def build_strategy(name: str, **kwargs) -> Strategy | BrentWtiSpreadStrategy:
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
    if key == "brent_wti_spread":
        from dataclasses import fields

        allowed = {f.name for f in fields(BrentWtiSpreadConfig)}
        raw = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
        for dec_key in (
            "base_notional_usd",
            "hedge_ratio",
            "z_enter",
            "z_exit",
            "take_profit",
            "stop_loss",
            "take_profit_pct",
            "stop_loss_pct",
        ):
            if dec_key in raw and not isinstance(raw[dec_key], Decimal):
                raw[dec_key] = Decimal(str(raw[dec_key]))
        # Map common CLI aliases.
        if "target_contracts" in kwargs and "base_notional_usd" not in raw:
            # Interpret target_contracts as rough notional proxy when marks ~0.77.
            tc = Decimal(str(kwargs["target_contracts"]))
            raw.setdefault("base_notional_usd", tc * Decimal("0.77"))
        if kwargs.get("momentum") or kwargs.get("mode") == "momentum":
            raw["mode"] = "momentum"
        return BrentWtiSpreadStrategy(BrentWtiSpreadConfig(**raw))
    if key == "commodity_zscore":
        from dataclasses import fields

        allowed = {f.name for f in fields(CommodityZScoreConfig)}
        raw = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
        for dec_key in (
            "target_contracts",
            "z_enter",
            "z_exit",
            "take_profit",
            "stop_loss",
            "take_profit_pct",
            "stop_loss_pct",
            "stop_vol_mult",
            "take_profit_vol_mult",
            "tick_size",
            "taker_fee_rate",
        ):
            if dec_key in raw and not isinstance(raw[dec_key], Decimal):
                raw[dec_key] = Decimal(str(raw[dec_key]))
        for int_key in ("lookback", "vol_lookback", "vol_bar_seconds"):
            if int_key in raw and not isinstance(raw[int_key], int):
                raw[int_key] = int(raw[int_key])
        if kwargs.get("momentum") or kwargs.get("mode") == "momentum":
            raw["mode"] = "momentum"
        return CommodityZScoreStrategy(CommodityZScoreConfig(**raw))
    if key == "buy_and_hold":
        qty = kwargs.get("quantity") or kwargs.get("target_quantity") or kwargs.get("target_contracts") or "10"
        return BuyAndHoldStrategy(target_quantity=qty)
    return FlatStrategy()


__all__ = [
    "STRATEGY_REGISTRY",
    "MULTI_LEG_STRATEGIES",
    "BuyAndHoldStrategy",
    "FlatStrategy",
    "BrentWtiSpreadConfig",
    "BrentWtiSpreadStrategy",
    "CommodityZScoreConfig",
    "CommodityZScoreStrategy",
    "FundingCarryConfig",
    "FundingCarryStrategy",
    "Strategy",
    "StrategyContext",
    "build_strategy",
]
