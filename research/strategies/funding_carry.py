"""
WTI/Brent funding-carry research strategy (doc §1).

Enter the side that *receives* expected funding:
  rate > 0 → shorts receive → target short
  rate < 0 → longs receive → target long

Never sends orders — returns target positions only.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from margin.decimal_util import to_decimal
from research.strategies.base import StrategyContext
from research.strategies.overlays import apply_friday_flatten
from research.types import MarketEvent, StrategyIntent

_ZERO = Decimal("0")


@dataclass(frozen=True)
class FundingCarryConfig:
    ticker: str = "KXWTIFUTURE"
    fallback_ticker: str = "KXBRENTFUTURE"
    target_contracts: Decimal = Decimal("10")
    edge_multiple_k: Decimal = Decimal("2")
    # Round-trip taker fee assumption as fraction of notional (2 × 0.0080%).
    assumed_roundtrip_fee_rate: Decimal = Decimal("0.000160")
    assumed_spread_cost_per_contract: Decimal = Decimal("0.0001")
    # Enter when |estimate| clears deadband and edge vs costs.
    require_deadband_clear: bool = True
    # Exit after funding (when we see historical finalize or estimate resets).
    exit_after_funding: bool = True
    hold_through_funding: bool = True
    friday_flatten: bool = True
    friday_flatten_minutes: float = 30.0
    # Skip when halt_sources non-empty.
    skip_on_halt: bool = True


class FundingCarryStrategy:
    name = "funding_carry"

    def __init__(self, config: FundingCarryConfig | None = None) -> None:
        self.config = config or FundingCarryConfig()
        self._last_estimate: Decimal | None = None
        self._last_mark: Decimal | None = None
        self._entered_for_funding_time: str | None = None
        self._post_funding_flat_pending = False

    def on_event(self, event: MarketEvent, ctx: StrategyContext) -> StrategyIntent | None:
        cfg = self.config
        intent: StrategyIntent | None = None

        if cfg.skip_on_halt and ctx.halt_sources:
            intent = StrategyIntent(_ZERO, "halt_sources", reduce_only=True)
            return apply_friday_flatten(
                intent,
                ctx,
                flatten_minutes_before_close=cfg.friday_flatten_minutes,
                enabled=cfg.friday_flatten,
            )

        if event.record_type == "funding_estimate":
            intent = self._on_estimate(event, ctx)
        elif event.record_type == "funding_historical":
            intent = self._on_historical(event, ctx)
        elif event.record_type in ("ws_book", "ws_ticker", "market_snapshot", "trade"):
            # Re-evaluate with last estimate if we have one and are flat / managing.
            if self._last_estimate is not None and ctx.funding_rate_estimate is None:
                # Context may already carry estimate from engine state.
                pass
            if self._post_funding_flat_pending and ctx.position != _ZERO:
                intent = StrategyIntent(_ZERO, "post_funding_exit", reduce_only=True)
                self._post_funding_flat_pending = False
            elif ctx.funding_rate_estimate is not None:
                intent = self._decide_from_rate(
                    ctx.funding_rate_estimate,
                    ctx,
                    funding_mark=ctx.funding_mark or ctx.mark,
                )

        return apply_friday_flatten(
            intent,
            ctx,
            flatten_minutes_before_close=cfg.friday_flatten_minutes,
            enabled=cfg.friday_flatten,
        )

    def _on_estimate(self, event: MarketEvent, ctx: StrategyContext) -> StrategyIntent | None:
        payload = event.payload
        rate = to_decimal(payload.get("funding_rate"))
        mark = to_decimal(payload.get("mark_price"))
        next_ft = payload.get("next_funding_time")
        if rate is None:
            return None
        self._last_estimate = rate
        self._last_mark = mark
        return self._decide_from_rate(rate, ctx, funding_mark=mark, next_funding_time=str(next_ft) if next_ft else None)

    def _on_historical(self, event: MarketEvent, ctx: StrategyContext) -> StrategyIntent | None:
        if not self.config.exit_after_funding:
            return None
        # After a funding event lands in the tape, flatten (doc: exit post 2:30).
        if ctx.position != _ZERO:
            self._post_funding_flat_pending = True
            return StrategyIntent(_ZERO, "funding_historical_exit", reduce_only=True)
        return None

    def _decide_from_rate(
        self,
        rate: Decimal,
        ctx: StrategyContext,
        *,
        funding_mark: Decimal | None,
        next_funding_time: str | None = None,
    ) -> StrategyIntent | None:
        cfg = self.config
        deadband = ctx.funding_deadband or Decimal("0.0001")
        mark = funding_mark or ctx.mark or Decimal("1")

        # Expected payment per contract ≈ rate × mark (dollar terms when rate is fractional).
        edge_per = abs(rate * mark)
        if cfg.require_deadband_clear and edge_per <= deadband:
            if ctx.position != _ZERO:
                return StrategyIntent(_ZERO, "edge_inside_deadband", reduce_only=True)
            return StrategyIntent(_ZERO, "skip_deadband")

        cost = (cfg.assumed_roundtrip_fee_rate * abs(mark)) + cfg.assumed_spread_cost_per_contract
        if edge_per <= cfg.edge_multiple_k * cost:
            if ctx.position != _ZERO:
                return StrategyIntent(_ZERO, "edge_below_k_cost", reduce_only=True)
            return StrategyIntent(_ZERO, "skip_edge_too_small")

        # Receive funding: short if rate>0, long if rate<0.
        if rate > 0:
            target = -abs(cfg.target_contracts)
            reason = f"carry_short rate={rate}"
        elif rate < 0:
            target = abs(cfg.target_contracts)
            reason = f"carry_long rate={rate}"
        else:
            return StrategyIntent(_ZERO, "rate_zero")

        if next_funding_time:
            self._entered_for_funding_time = next_funding_time
        return StrategyIntent(target_position=target, reason=reason)
