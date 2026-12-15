"""
In-memory margin order book using Decimal prices and sizes.

Handles negative prices (e.g. Henry Hub) and fractional contract counts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Iterable

from margin.decimal_util import dec, fmt_decimal, to_decimal


@dataclass(frozen=True)
class PriceLevel:
    price: Decimal
    quantity: Decimal


@dataclass
class OrderBook:
    """Local book keyed by Decimal price → quantity for bid and ask sides."""

    ticker: str
    bids: dict[Decimal, Decimal] = field(default_factory=dict)
    asks: dict[Decimal, Decimal] = field(default_factory=dict)
    seq: int | None = None
    last_ts_ms: int | None = None

    def clear(self) -> None:
        self.bids.clear()
        self.asks.clear()
        self.seq = None
        self.last_ts_ms = None

    def apply_snapshot(
        self,
        *,
        bids: Iterable[tuple[Decimal, Decimal]] | None,
        asks: Iterable[tuple[Decimal, Decimal]] | None,
        seq: int | None = None,
        ts_ms: int | None = None,
    ) -> None:
        self.bids.clear()
        self.asks.clear()
        for price, qty in bids or ():
            if qty > 0:
                self.bids[price] = qty
        for price, qty in asks or ():
            if qty > 0:
                self.asks[price] = qty
        if seq is not None:
            self.seq = seq
        if ts_ms is not None:
            self.last_ts_ms = ts_ms

    def apply_delta(
        self,
        *,
        side: str,
        price: Decimal,
        delta: Decimal,
        seq: int | None = None,
        ts_ms: int | None = None,
    ) -> None:
        book = self.bids if side == "bid" else self.asks
        new_qty = book.get(price, Decimal("0")) + delta
        if new_qty <= 0:
            book.pop(price, None)
        else:
            book[price] = new_qty
        if seq is not None:
            self.seq = seq
        if ts_ms is not None:
            self.last_ts_ms = ts_ms

    @property
    def best_bid(self) -> Decimal | None:
        return max(self.bids) if self.bids else None

    @property
    def best_ask(self) -> Decimal | None:
        return min(self.asks) if self.asks else None

    def bid_levels(self, depth: int | None = None) -> list[PriceLevel]:
        """Best bid first (highest price)."""
        prices = sorted(self.bids.keys(), reverse=True)
        if depth is not None:
            prices = prices[:depth]
        return [PriceLevel(p, self.bids[p]) for p in prices]

    def ask_levels(self, depth: int | None = None) -> list[PriceLevel]:
        """Best ask first (lowest price)."""
        prices = sorted(self.asks.keys())
        if depth is not None:
            prices = prices[:depth]
        return [PriceLevel(p, self.asks[p]) for p in prices]

    def is_empty(self) -> bool:
        return not self.bids and not self.asks


def parse_rest_orderbook(ticker: str, payload: dict[str, Any]) -> OrderBook:
    """
    Parse GET /margin/markets/{ticker}/orderbook body.

    Shape: {"orderbook": {"bids": [[price, qty], ...], "asks": [[price, qty], ...]}}
    Levels may arrive unsorted; we normalize via OrderBook helpers.
    """
    raw = payload.get("orderbook") if isinstance(payload, dict) else None
    if not isinstance(raw, dict):
        raise ValueError("orderbook response missing orderbook object")

    book = OrderBook(ticker=ticker)
    book.apply_snapshot(
        bids=_parse_levels(raw.get("bids")),
        asks=_parse_levels(raw.get("asks")),
    )
    return book


def parse_ws_snapshot_msg(msg: dict[str, Any], *, seq: int | None = None) -> OrderBook:
    """Parse WS orderbook_snapshot ``msg`` (bid/ask arrays; sides may be omitted when empty)."""
    ticker = str(msg.get("market_ticker", ""))
    book = OrderBook(ticker=ticker)
    book.apply_snapshot(
        bids=_parse_levels(msg.get("bid")),
        asks=_parse_levels(msg.get("ask")),
        seq=seq,
        ts_ms=_as_int(msg.get("ts_ms")),
    )
    return book


def apply_ws_delta(book: OrderBook, msg: dict[str, Any], *, seq: int | None = None) -> None:
    side = str(msg.get("side", "")).lower()
    if side not in ("bid", "ask"):
        raise ValueError(f"unknown book side: {side!r}")
    book.apply_delta(
        side=side,
        price=dec(msg["price"]),
        delta=dec(msg["delta"]),
        seq=seq,
        ts_ms=_as_int(msg.get("ts_ms")),
    )


def _parse_levels(raw: Any) -> list[tuple[Decimal, Decimal]]:
    if not raw:
        return []
    levels: list[tuple[Decimal, Decimal]] = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        price = to_decimal(item[0])
        qty = to_decimal(item[1])
        if price is None or qty is None:
            continue
        levels.append((price, qty))
    return levels


def _as_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def format_book_side(levels: list[PriceLevel], *, width: int = 14) -> list[str]:
    rows = []
    for level in levels:
        rows.append(
            f"{fmt_decimal(level.price):>{width}}  x  {fmt_decimal(level.quantity)}"
        )
    return rows
