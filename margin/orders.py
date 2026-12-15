"""
margin/orders.py

DRY-RUN margin order builder. Builds and validates the create-order JSON
payload but **never** POSTs to ``/margin/orders`` (or any write endpoint).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

from margin.client import MarketFacts
from margin.decimal_util import dec, fmt_decimal
from margin.pricing import PricingError, format_fp_dollars, normalize_side, round_limit_price_for_market
from margin.sizing import SizingError, format_fp_count, minimum_order_quantity, order_quantum, round_down_to_quantum

TimeInForce = Literal["good_till_canceled", "immediate_or_cancel", "fill_or_kill"]
StpType = Literal["taker_at_cross", "maker"]


class DryRunError(ValueError):
    """Order payload failed local validation."""


@dataclass(frozen=True)
class DryRunOrder:
    """Validated create-order body that would be sent — not submitted."""

    endpoint: str
    method: str
    payload: dict[str, Any]
    side_input: str
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def would_submit(self) -> bool:
        """Always False in Phase 3 — no live submission path exists here."""
        return False


# Assumed from https://docs.kalshi.com/margin-rest/orders/create-order
# Required: client_order_id, side (bid|ask), count, price, time_in_force,
# self_trade_prevention_type; ticker or market_id.
CREATE_ORDER_PATH = "/trade-api/v2/margin/orders"
CREATE_ORDER_METHOD = "POST"


def build_limit_order_dry_run(
    facts: MarketFacts,
    *,
    side: str,
    quantity: Decimal | str | int,
    price: Decimal | str | int | float,
    client_order_id: str | None = None,
    time_in_force: TimeInForce = "good_till_canceled",
    self_trade_prevention_type: StpType = "taker_at_cross",
    post_only: bool | None = None,
    reduce_only: bool | None = None,
    subaccount: int | None = None,
    market_version: int | None = None,
    round_price: bool = True,
) -> DryRunOrder:
    """
    Build a margin limit-order request body without sending it.

    Side accepts buy/sell (mapped to bid/ask). Quantity is API contracts.
    Price is dollars per API contract.
    """
    warnings: list[str] = []
    try:
        book_side = normalize_side(side)
    except PricingError as exc:
        raise DryRunError(str(exc)) from exc

    qty = abs(dec(quantity))
    quantum = order_quantum(facts)
    minimum = minimum_order_quantity(facts)
    qty_rounded = round_down_to_quantum(qty, quantum)
    if qty_rounded != qty:
        warnings.append(f"quantity rounded down {qty} → {qty_rounded} (quantum={quantum})")
    if qty_rounded < minimum:
        raise DryRunError(
            f"quantity {qty_rounded} below minimum_quantity {minimum} for {facts.ticker}"
        )

    if round_price:
        tick_result = round_limit_price_for_market(facts, price, book_side)
        if not tick_result.ok or tick_result.rounded_price is None:
            raise DryRunError(tick_result.reason or "tick rounding failed")
        if tick_result.rounded_price != tick_result.raw_price:
            warnings.append(
                f"price rounded {fmt_decimal(tick_result.raw_price)} → "
                f"{fmt_decimal(tick_result.rounded_price)} "
                f"(tick={fmt_decimal(tick_result.tick_size)}, side={book_side})"
            )
        px = tick_result.rounded_price
    else:
        px = dec(price)

    if time_in_force not in ("good_till_canceled", "immediate_or_cancel", "fill_or_kill"):
        raise DryRunError(f"invalid time_in_force: {time_in_force!r}")
    if self_trade_prevention_type not in ("taker_at_cross", "maker"):
        raise DryRunError(f"invalid self_trade_prevention_type: {self_trade_prevention_type!r}")

    payload: dict[str, Any] = {
        "client_order_id": client_order_id or str(uuid.uuid4()),
        "ticker": facts.ticker,
        "side": book_side,
        "count": format_fp_count(qty_rounded),
        "price": format_fp_dollars(px, places=4),
        "time_in_force": time_in_force,
        "self_trade_prevention_type": self_trade_prevention_type,
    }
    if post_only is not None:
        payload["post_only"] = bool(post_only)
    if reduce_only is not None:
        payload["reduce_only"] = bool(reduce_only)
    if subaccount is not None:
        payload["subaccount"] = int(subaccount)
    if market_version is not None:
        payload["market_version"] = int(market_version)

    return DryRunOrder(
        endpoint=CREATE_ORDER_PATH,
        method=CREATE_ORDER_METHOD,
        payload=payload,
        side_input=side,
        warnings=tuple(warnings),
    )


def assert_no_submit(order: DryRunOrder) -> None:
    """Guard used by CLI/tests — dry-run must never claim submission."""
    if order.would_submit:
        raise RuntimeError("dry-run order incorrectly marked as submitting")
    if order.method.upper() != "POST" or "orders" not in order.endpoint:
        # Still fine — we only document the intended endpoint.
        pass
