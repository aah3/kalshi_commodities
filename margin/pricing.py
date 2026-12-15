"""
margin/pricing.py

Tick-size rounding for dollars-per-contract limit prices.
No 1–99 cent clamp (that is event-contract YES/NO only).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from typing import Literal

from margin.client import MarketFacts
from margin.decimal_util import dec, to_decimal

SideName = Literal["buy", "sell", "bid", "ask"]


class PricingError(ValueError):
    """Invalid tick or price input."""


@dataclass(frozen=True)
class TickRoundResult:
    ok: bool
    side: str
    raw_price: Decimal
    rounded_price: Decimal | None
    tick_size: Decimal
    reason: str | None = None


def normalize_side(side: str) -> Literal["bid", "ask"]:
    key = side.strip().lower()
    if key in ("buy", "bid", "long"):
        return "bid"
    if key in ("sell", "ask", "short"):
        return "ask"
    raise PricingError(f"side must be buy/sell (bid/ask), got {side!r}")


def round_limit_price(
    price: Decimal | str | int | float,
    tick_size: Decimal | str,
    side: SideName,
) -> TickRoundResult:
    """
    Round a limit price to the market tick.

    - bid/buy: round **down** (never pay more than intended)
    - ask/sell: round **up** (never sell for less than intended)

    Negative prices (e.g. Henry Hub) keep algebraic order: rounding "down"
    means toward −∞ for bids, "up" toward +∞ for asks.
    """
    raw = dec(price)
    tick = dec(tick_size)
    book_side = normalize_side(side)

    if tick <= 0:
        return TickRoundResult(
            ok=False,
            side=book_side,
            raw_price=raw,
            rounded_price=None,
            tick_size=tick,
            reason=f"tick_size must be positive, got {tick}",
        )

    steps = raw / tick
    if book_side == "bid":
        rounded_steps = steps.to_integral_value(rounding=ROUND_FLOOR)
    else:
        rounded_steps = steps.to_integral_value(rounding=ROUND_CEILING)
    rounded = rounded_steps * tick

    return TickRoundResult(
        ok=True,
        side=book_side,
        raw_price=raw,
        rounded_price=rounded,
        tick_size=tick,
        reason=None,
    )


def round_limit_price_for_market(
    facts: MarketFacts,
    price: Decimal | str | int | float,
    side: SideName,
) -> TickRoundResult:
    tick = to_decimal(facts.tick_size)
    if tick is None:
        raise PricingError(f"{facts.ticker}: missing tick_size")
    return round_limit_price(price, tick, side)


def format_fp_dollars(price: Decimal, *, places: int = 4) -> str:
    """Format a dollars-per-contract price for the create-order wire."""
    q = Decimal("1").scaleb(-places)  # 10**(-places)
    return format(price.quantize(q), "f")
