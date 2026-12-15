"""Conservative walk-the-book fill model (research only — no live orders)."""

from __future__ import annotations

from decimal import Decimal
from typing import Sequence

from margin.decimal_util import to_decimal
from research.types import FillModelConfig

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
    # Ensure best-first.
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


def walk_book(
    *,
    side: str,
    quantity: Decimal,
    bids: Sequence[tuple[Decimal, Decimal]],
    asks: Sequence[tuple[Decimal, Decimal]],
    mid: Decimal | None,
    cfg: FillModelConfig,
) -> tuple[Decimal, Decimal, Decimal] | None:
    """
    Aggressive (taker) fill against recorded depth.

    Returns ``(avg_price, filled_qty, fee)`` or None if nothing fillable.
    ``side`` is ``buy`` (lift asks) or ``sell`` (hit bids).
    """
    qty = abs(quantity)
    if qty <= _ZERO:
        return None

    levels = list(asks if side == "buy" else bids)
    filled = _ZERO
    cost = _ZERO  # sum(price * qty)

    if not levels:
        # Sparse-data fallback: cross mid ± half-spread.
        if mid is None:
            return None
        px = mid + cfg.default_half_spread if side == "buy" else mid - cfg.default_half_spread
        slip = cfg.extra_slippage_bps / _BPS
        if side == "buy":
            px = px * (Decimal("1") + slip)
        else:
            px = px * (Decimal("1") - slip)
        fee_rate = cfg.maker_fee_rate if cfg.use_maker else cfg.taker_fee_rate
        notional = qty * abs(px)
        fee = notional * fee_rate
        return px, qty, fee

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

    fee_rate = cfg.maker_fee_rate if cfg.use_maker else cfg.taker_fee_rate
    fee = (filled * abs(avg)) * fee_rate
    return avg, filled, fee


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
) -> list[tuple[Decimal, Decimal, Decimal, str]]:
    """
    Produce zero or one aggressive rebalance fill toward target.

    Returns list of (side_buy_or_sell, qty, avg_price, fee) tuples.
    Partial fills allowed when depth is thin (conservative).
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
    )
    if result is None:
        return []
    avg, filled, fee = result
    return [(side, filled, avg, fee)]
