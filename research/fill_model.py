"""Conservative walk-the-book fill model (research only — no live orders)."""

from __future__ import annotations

from decimal import Decimal
from typing import Sequence

from margin.decimal_util import to_decimal
from research.types import Aggressiveness, FillModelConfig

_ZERO = Decimal("0")
_BPS = Decimal("10000")


def _levels_from_book_payload(payload: dict) -> tuple[list[tuple[Decimal, Decimal]], list[tuple[Decimal, Decimal]]]:
    """Extract best-first bid/ask levels from a ws_book or similar payload."""
    bids_raw = payload.get("bids") or []
    asks_raw = payload.get("asks") or []
    bids: list[tuple[Decimal, Decimal]] = []
    asks: list[tuple[Decimal, Decimal]] = []
    for row in bids_raw:
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            p, q = to_decimal(row[0]), to_decimal(row[1])
            if p is not None and q is not None and q > 0:
                bids.append((p, q))
    for row in asks_raw:
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            p, q = to_decimal(row[0]), to_decimal(row[1])
            if p is not None and q is not None and q > 0:
                asks.append((p, q))
    bids.sort(key=lambda x: x[0], reverse=True)
    asks.sort(key=lambda x: x[0])
    return bids, asks


def mid_from_book(payload: dict | None, *, fallback: Decimal | None = None) -> Decimal | None:
    if not payload:
        return fallback
    best_bid = to_decimal(payload.get("best_bid"))
    best_ask = to_decimal(payload.get("best_ask"))
    if best_bid is not None and best_ask is not None:
        return (best_bid + best_ask) / Decimal("2")
    bids, asks = _levels_from_book_payload(payload)
    if bids and asks:
        return (bids[0][0] + asks[0][0]) / Decimal("2")
    if best_bid is not None:
        return best_bid
    if best_ask is not None:
        return best_ask
    return fallback


def resolve_aggressiveness(cfg: FillModelConfig, *, prefer_maker: bool = False) -> Aggressiveness:
    """
    Walk-the-book / mid-cross fills are always taker.
    Maker only when cfg.use_maker or strategy prefer_maker *and* we are not crossing.
    """
    if cfg.use_maker or prefer_maker:
        # Passive-crossing path still charges taker unless explicitly maker-only mode.
        if cfg.use_maker:
            return "maker"
    return "taker"


def walk_book(
    *,
    side: str,
    quantity: Decimal,
    bids: Sequence[tuple[Decimal, Decimal]],
    asks: Sequence[tuple[Decimal, Decimal]],
    mid: Decimal | None,
    cfg: FillModelConfig,
    prefer_maker: bool = False,
) -> tuple[Decimal, Decimal, Decimal, Aggressiveness] | None:
    """
    Fill against recorded depth.

    Returns ``(avg_price, filled_qty, fee, aggressiveness)`` or None.
    Crossing the book → taker fees. ``cfg.use_maker`` forces maker fee rate
    (for passive-fill research scenarios only).
    """
    qty = abs(quantity)
    if qty <= _ZERO:
        return None

    levels = list(asks if side == "buy" else bids)
    # Crossing recorded depth is inherently aggressive → taker, unless use_maker override.
    crossing = bool(levels) or mid is not None
    aggressiveness: Aggressiveness = "maker" if cfg.use_maker else "taker"
    if prefer_maker and cfg.use_maker:
        aggressiveness = "maker"
    elif crossing and not cfg.use_maker:
        aggressiveness = "taker"

    fee_rate = cfg.maker_fee_rate if aggressiveness == "maker" else cfg.taker_fee_rate
    filled = _ZERO
    cost = _ZERO

    if not levels:
        if mid is None:
            return None
        px = mid + cfg.default_half_spread if side == "buy" else mid - cfg.default_half_spread
        slip = cfg.extra_slippage_bps / _BPS
        if side == "buy":
            px = px * (Decimal("1") + slip)
        else:
            px = px * (Decimal("1") - slip)
        # Mid±spread cross is taker unless maker override.
        if not cfg.use_maker:
            aggressiveness = "taker"
            fee_rate = cfg.taker_fee_rate
        notional = qty * abs(px)
        fee = notional * fee_rate
        return px, qty, fee, aggressiveness

    remaining = qty
    for price, size in levels:
        take = min(remaining, size)
        cost += price * take
        filled += take
        remaining -= take
        if remaining <= _ZERO:
            break

    if filled <= _ZERO:
        return None

    avg = cost / filled
    slip = cfg.extra_slippage_bps / _BPS
    if slip > 0:
        avg = avg * (Decimal("1") + slip) if side == "buy" else avg * (Decimal("1") - slip)

    fee = (filled * abs(avg)) * fee_rate
    return avg, filled, fee, aggressiveness


def simulate_fill_to_target(
    *,
    current_position: Decimal,
    target_position: Decimal,
    book_payload: dict | None,
    mid: Decimal | None,
    cfg: FillModelConfig,
    ts_ms: int,
    ticker: str,
    reason: str,
    prefer_maker: bool = False,
) -> list[tuple[str, Decimal, Decimal, Decimal, Aggressiveness]]:
    """
    Produce zero or one rebalance fill toward target.

    Returns list of (side, qty, avg_price, fee, aggressiveness).
    """
    delta = target_position - current_position
    if delta == _ZERO:
        return []
    side = "buy" if delta > 0 else "sell"
    bids: list[tuple[Decimal, Decimal]] = []
    asks: list[tuple[Decimal, Decimal]] = []
    if book_payload:
        bids, asks = _levels_from_book_payload(book_payload)
    result = walk_book(
        side=side,
        quantity=abs(delta),
        bids=bids,
        asks=asks,
        mid=mid,
        cfg=cfg,
        prefer_maker=prefer_maker,
    )
    if result is None:
        return []
    avg, filled, fee, aggr = result
    return [(side, filled, avg, fee, aggr)]
