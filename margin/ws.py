"""
margin/ws.py

Read-only margin WebSocket client (orderbook_delta + ticker).
RSA-PSS auth on handshake; reconnect with exponential backoff; clock-skew aware.
No order/fill channels.
"""

from __future__ import annotations

import asyncio
import json
import random
from typing import Any, Awaitable, Callable, Iterable

import websockets
from websockets.exceptions import ConnectionClosedError, ConnectionClosedOK

import config
from credentials.credential_manager import CredentialManager
from logging_.structured_logger import logger
from margin.orderbook import OrderBook, apply_ws_delta, parse_ws_snapshot_msg

# Path signed for the margin WS handshake (query/body excluded).
MARGIN_WS_SIGN_PATH = "/trade-api/ws/v2/margin"

OnBookCallback = Callable[[OrderBook, str], Awaitable[None] | None]
OnTickerCallback = Callable[[dict[str, Any]], Awaitable[None] | None]


class MarginWebSocket:
    """
    Subscribe to ``orderbook_delta`` and ``ticker`` for one or more markets.

    Maintains local OrderBook state per ticker. On sequence gaps, requests a
    fresh snapshot via ``update_subscription`` / ``get_snapshot`` when possible,
    otherwise reconnects.
    """

    def __init__(
        self,
        tickers: Iterable[str],
        credentials: CredentialManager,
        *,
        on_book: OnBookCallback | None = None,
        on_ticker: OnTickerCallback | None = None,
        channels: tuple[str, ...] = ("orderbook_delta", "ticker"),
    ) -> None:
        self._tickers = list(dict.fromkeys(tickers))
        self._creds = credentials
        self._on_book = on_book
        self._on_ticker = on_ticker
        self._channels = channels
        self._books: dict[str, OrderBook] = {t: OrderBook(ticker=t) for t in self._tickers}
        self._running = False
        self._cmd_id = 0
        self._orderbook_sid: int | None = None
        self._last_seq: dict[int, int] = {}
        self._backoff = config.WS_RECONNECT_INITIAL_SECONDS

    @property
    def books(self) -> dict[str, OrderBook]:
        return self._books

    def stop(self) -> None:
        self._running = False

    async def run(self) -> None:
        """Connect and stream until ``stop()`` is called."""
        self._running = True
        while self._running:
            try:
                await self._connect_and_stream()
                self._backoff = config.WS_RECONNECT_INITIAL_SECONDS
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if not self._running:
                    return
                jitter = random.uniform(0, self._backoff * 0.2)
                wait = min(self._backoff + jitter, config.WS_RECONNECT_MAX_SECONDS)
                logger.warning(
                    f"margin WS disconnected — reconnecting in {wait:.1f}s",
                    error=str(exc),
                    backoff_seconds=round(wait, 2),
                )
                await asyncio.sleep(wait)
                self._backoff = min(
                    self._backoff * 2,
                    config.WS_RECONNECT_MAX_SECONDS,
                )

    async def _connect_and_stream(self) -> None:
        headers = self._creds.sign_request("GET", MARGIN_WS_SIGN_PATH)
        # Drop Content-Type — not needed for WS handshake.
        headers.pop("Content-Type", None)

        logger.info(
            "Connecting margin WebSocket",
            url=config.MARGIN_WS_URL,
            tickers=self._tickers,
        )

        ping_kw = {
            "ping_interval": config.WS_PING_INTERVAL_SECONDS,
            "ping_timeout": config.WS_PING_TIMEOUT_SECONDS,
        }
        header_attempts: list[dict[str, Any]] = [
            {"additional_headers": headers},
            {"extra_headers": headers},
        ]

        last_type_error: TypeError | None = None
        for header_kw in header_attempts:
            try:
                async with websockets.connect(
                    config.MARGIN_WS_URL,
                    **ping_kw,
                    **header_kw,
                ) as ws:
                    self._orderbook_sid = None
                    self._last_seq.clear()
                    await self._subscribe(ws)
                    logger.info(
                        "margin WebSocket connected and subscribed",
                        tickers=self._tickers,
                        channels=list(self._channels),
                    )
                    await self._receive_loop(ws)
                    return
            except TypeError as exc:
                last_type_error = exc
                continue

        if last_type_error is not None:
            raise last_type_error

    async def _subscribe(self, ws) -> None:
        self._cmd_id += 1
        msg = {
            "id": self._cmd_id,
            "cmd": "subscribe",
            "params": {
                "channels": list(self._channels),
                "market_tickers": list(self._tickers),
            },
        }
        await ws.send(json.dumps(msg))

    async def _request_snapshots(self, ws) -> None:
        if self._orderbook_sid is None:
            return
        self._cmd_id += 1
        msg = {
            "id": self._cmd_id,
            "cmd": "update_subscription",
            "params": {
                "sids": [self._orderbook_sid],
                "action": "get_snapshot",
            },
        }
        await ws.send(json.dumps(msg))

    async def _receive_loop(self, ws) -> None:
        while self._running:
            raw = await ws.recv()
            await self._handle_message(ws, raw)

    async def _handle_message(self, ws, raw: str | bytes) -> None:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        try:
            envelope = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("non-JSON margin WS message", raw=raw[:200])
            return

        msg_type = envelope.get("type")
        sid = envelope.get("sid")
        seq = envelope.get("seq")
        body = envelope.get("msg", {})

        if msg_type in ("subscribed", "ok"):
            # Capture orderbook subscription sid when present.
            channel = None
            if isinstance(body, dict):
                channel = body.get("channel")
            if channel == "orderbook_delta" and isinstance(sid, int):
                self._orderbook_sid = sid
            return

        if msg_type == "error":
            logger.error("margin WS error", body=body, envelope=envelope)
            return

        if isinstance(sid, int) and isinstance(seq, int):
            last = self._last_seq.get(sid)
            if last is not None and seq > last + 1:
                logger.warning(
                    "margin WS sequence gap — requesting snapshot",
                    sid=sid,
                    last_seq=last,
                    seq=seq,
                )
                await self._request_snapshots(ws)
            self._last_seq[sid] = seq

        if msg_type == "orderbook_snapshot":
            if not isinstance(body, dict):
                return
            book = parse_ws_snapshot_msg(body, seq=seq if isinstance(seq, int) else None)
            if book.ticker:
                self._books[book.ticker] = book
                await self._emit_book(book, "snapshot")
            return

        if msg_type == "orderbook_delta":
            if not isinstance(body, dict):
                return
            ticker = str(body.get("market_ticker", ""))
            book = self._books.get(ticker)
            if book is None:
                book = OrderBook(ticker=ticker)
                self._books[ticker] = book
            try:
                apply_ws_delta(book, body, seq=seq if isinstance(seq, int) else None)
            except (KeyError, ValueError) as exc:
                logger.warning("bad orderbook_delta", error=str(exc), body=body)
                return
            await self._emit_book(book, "delta")
            return

        if msg_type == "ticker":
            if isinstance(body, dict) and self._on_ticker is not None:
                result = self._on_ticker(body)
                if asyncio.iscoroutine(result):
                    await result
            return

    async def _emit_book(self, book: OrderBook, reason: str) -> None:
        if self._on_book is None:
            return
        result = self._on_book(book, reason)
        if asyncio.iscoroutine(result):
            await result
