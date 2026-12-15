"""
Continuous read-only market-data recorder.

Streams WS orderbook/ticker (with reconnect), polls trades + REST snapshots,
and appends schema-versioned JSONL. No orders. No strategy.
"""

from __future__ import annotations

import asyncio
import signal
import time
from datetime import datetime, timezone
from typing import Any

import config
from credentials.credential_manager import CredentialManager
from logging_.structured_logger import logger
from margin.client import MarginApiError, MarginClient, MarginNotFoundError
from margin.market_data import (
    get_fee_tiers,
    get_funding_estimate_raw,
    get_historical_funding_rates,
    get_market_raw,
    get_premium_index,
    get_risk_parameters_raw,
    get_trades,
    probe_endpoint_auth,
)
from margin.orderbook import OrderBook
from margin.ws import MarginWebSocket
from recording.schema import extract_source_ts_ms, make_record, stringify_numbers
from recording.session import is_energy_session_open, session_status
from recording.storage import JsonlStore, format_bytes


class MarketRecorder:
    """Persist energy market data until stop / duration elapses."""

    def __init__(
        self,
        tickers: list[str],
        credentials: CredentialManager,
        *,
        data_dir: str | None = None,
        duration_seconds: float | None = None,
        market_interval_s: float | None = None,
        trades_interval_s: float | None = None,
        funding_interval_s: float | None = None,
        premium_interval_s: float | None = None,
        risk_interval_s: float | None = None,
        disk_log_interval_s: float | None = None,
        book_depth: int = 25,
    ) -> None:
        self.tickers = list(dict.fromkeys(tickers))
        self._creds = credentials
        self.data_dir = data_dir or config.DATA_DIR
        self.duration_seconds = duration_seconds
        self.market_interval_s = market_interval_s or config.RECORD_MARKET_INTERVAL_SECONDS
        self.trades_interval_s = trades_interval_s or config.RECORD_TRADES_INTERVAL_SECONDS
        self.funding_interval_s = funding_interval_s or config.RECORD_FUNDING_INTERVAL_SECONDS
        self.premium_interval_s = premium_interval_s or config.RECORD_PREMIUM_INTERVAL_SECONDS
        self.risk_interval_s = risk_interval_s or config.RECORD_RISK_INTERVAL_SECONDS
        self.disk_log_interval_s = disk_log_interval_s or config.RECORD_DISK_LOG_INTERVAL_SECONDS
        self.book_depth = book_depth

        self.store = JsonlStore(self.data_dir)
        self._stop = asyncio.Event()
        self._ws: MarginWebSocket | None = None
        self._seen_trades: dict[str, set[str]] = {t: set() for t in self.tickers}
        self._fee_tiers_ok: bool | None = None
        self._last_session_open: bool | None = None
        self._started_monotonic = 0.0

    def request_stop(self) -> None:
        self._stop.set()
        if self._ws is not None:
            self._ws.stop()

    async def run(self) -> int:
        self._started_monotonic = time.monotonic()
        self._install_signal_handlers()

        async with MarginClient(credentials=self._creds) as client:
            known = await self._resolve_tickers(client)
            if not known:
                return 1
            self.tickers = known
            for t in known:
                self._seen_trades.setdefault(t, set())

            await self._write_meta("start", client)
            await self._probe_auth(client)
            await self._emit_session(force=True)

            tasks = [
                asyncio.create_task(self._run_ws(), name="recorder-ws"),
                asyncio.create_task(self._poll_trades(client), name="recorder-trades"),
                asyncio.create_task(self._poll_markets(client), name="recorder-markets"),
                asyncio.create_task(self._poll_funding(client), name="recorder-funding"),
                asyncio.create_task(self._poll_premium(client), name="recorder-premium"),
                asyncio.create_task(self._poll_risk_and_fees(client), name="recorder-risk"),
                asyncio.create_task(self._session_and_disk_loop(), name="recorder-session"),
            ]
            if self.duration_seconds is not None and self.duration_seconds > 0:
                tasks.append(
                    asyncio.create_task(
                        self._duration_watchdog(self.duration_seconds),
                        name="recorder-duration",
                    )
                )

            try:
                await self._stop.wait()
            finally:
                self.request_stop()
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                await self._write_meta("stop", client)
                self.store.close()
                logger.info(
                    "recorder stopped",
                    records=self.store.records_written,
                    bytes_written=self.store.bytes_written,
                    disk=format_bytes(self.store.disk_usage_bytes()),
                    data_dir=str(self.store.data_dir),
                )
        return 0

    async def _resolve_tickers(self, client: MarginClient) -> list[str]:
        known: list[str] = []
        for ticker in self.tickers:
            try:
                await client.ensure_known_ticker(ticker)
            except MarginNotFoundError:
                logger.warning(
                    "recorder skipping unknown ticker (404)",
                    ticker=ticker,
                    note="demo hosts may 404 energy; use KALSHI_ENV=production",
                )
                continue
            except MarginApiError as exc:
                logger.error("recorder market lookup failed", ticker=ticker, error=str(exc))
                continue
            known.append(ticker)
        if not known:
            print(
                "error: no known tickers resolved — energy listings are on production margin REST",
                flush=True,
            )
        return known

    async def _probe_auth(self, client: MarginClient) -> None:
        """Record which endpoints need auth (probe fee_tiers; public set documented)."""
        public = [
            ("risk_parameters", None),
            ("funding_rates/historical", {"ticker": self.tickers[0]}),
            ("trades", {"ticker": self.tickers[0], "limit": "1"}),
        ]
        for resource, params in public:
            result = await probe_endpoint_auth(client, resource, params=params)
            self.store.append(
                make_record(
                    "auth_probe",
                    {
                        "endpoint": result.endpoint,
                        "status": result.status,
                        "ok": result.ok,
                        "requires_auth": result.requires_auth,
                        "detail": result.detail,
                        "assumed_public": True,
                    },
                )
            )
        fee = await probe_endpoint_auth(client, "fee_tiers")
        self._fee_tiers_ok = fee.ok
        self.store.append(
            make_record(
                "auth_probe",
                {
                    "endpoint": fee.endpoint,
                    "status": fee.status,
                    "ok": fee.ok,
                    "requires_auth": fee.requires_auth or (fee.status == 401),
                    "detail": fee.detail,
                    "assumed_public": False,
                },
            )
        )
        print(
            "auth probes: public OK for risk_parameters / funding historical / trades; "
            f"fee_tiers requires_auth={fee.requires_auth or fee.status == 401} "
            f"(status={fee.status})",
            flush=True,
        )

    async def _write_meta(self, phase: str, client: MarginClient) -> None:
        skew_ms = getattr(self._creds, "_clock_offset_ms", 0)
        payload = {
            "phase": phase,
            "tickers": self.tickers,
            "env": config.ENV,
            "margin_rest_base": config.MARGIN_REST_BASE,
            "margin_ws_url": config.MARGIN_WS_URL,
            "data_dir": str(self.store.data_dir),
            "duration_seconds": self.duration_seconds,
            "intervals": {
                "market": self.market_interval_s,
                "trades": self.trades_interval_s,
                "funding": self.funding_interval_s,
                "premium": self.premium_interval_s,
                "risk": self.risk_interval_s,
            },
            "session": session_status(),
            "disk_bytes": self.store.disk_usage_bytes(),
            "records_written": self.store.records_written,
            "clock_offset_ms": skew_ms,
        }
        self.store.append(make_record("meta", payload))

    async def _emit_session(self, *, force: bool = False) -> None:
        open_now = is_energy_session_open()
        if not force and open_now == self._last_session_open:
            return
        prev = self._last_session_open
        self._last_session_open = open_now
        status = session_status()
        self.store.append(
            make_record(
                "session",
                {
                    **status,
                    "previous_is_open": prev,
                    "note": None
                    if open_now
                    else "market closed (Sun 18:00 ET – Fri 17:00 ET); not an error",
                },
            )
        )
        if not open_now:
            logger.info("energy session closed — continuing idle polls", **status)

    async def _run_ws(self) -> None:
        def on_book(book: OrderBook, reason: str) -> None:
            bids = [
                [str(level.price), str(level.quantity)]
                for level in book.bid_levels(self.book_depth)
            ]
            asks = [
                [str(level.price), str(level.quantity)]
                for level in book.ask_levels(self.book_depth)
            ]
            best_bid = book.best_bid
            best_ask = book.best_ask
            payload = {
                "reason": reason,
                "seq": book.seq,
                "best_bid": str(best_bid) if best_bid is not None else None,
                "best_ask": str(best_ask) if best_ask is not None else None,
                "bids": bids,
                "asks": asks,
            }
            self.store.append(
                make_record(
                    "ws_book",
                    payload,
                    ticker=book.ticker,
                    source_ts_ms=book.last_ts_ms,
                )
            )

        def on_ticker(msg: dict[str, Any]) -> None:
            ticker = str(msg.get("market_ticker") or msg.get("ticker") or "")
            source_ms = extract_source_ts_ms(msg)
            self.store.append(
                make_record(
                    "ws_ticker",
                    stringify_numbers(msg),
                    ticker=ticker or None,
                    source_ts_ms=source_ms,
                )
            )

        self._ws = MarginWebSocket(
            self.tickers,
            self._creds,
            on_book=on_book,
            on_ticker=on_ticker,
        )
        try:
            await self._ws.run()
        except asyncio.CancelledError:
            self._ws.stop()
            raise

    async def _poll_trades(self, client: MarginClient) -> None:
        while not self._stop.is_set():
            for ticker in self.tickers:
                try:
                    await self._ingest_trades(client, ticker)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("trades poll failed", ticker=ticker, error=str(exc))
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.trades_interval_s)
            except asyncio.TimeoutError:
                pass

    async def _ingest_trades(self, client: MarginClient, ticker: str) -> None:
        seen = self._seen_trades.setdefault(ticker, set())
        cursor: str | None = None
        # First page is newest-first (live probe). Stop when we hit a known id.
        for _ in range(20):
            page = await get_trades(client, ticker, limit=100, cursor=cursor)
            if not page.trades:
                break
            hit_known = False
            batch_new: list[dict[str, Any]] = []
            for trade in page.trades:
                trade_id = str(trade.get("trade_id") or "")
                if not trade_id:
                    continue
                if trade_id in seen:
                    hit_known = True
                    break
                batch_new.append(trade)
            # Persist oldest-first within this page chunk.
            for trade in reversed(batch_new):
                trade_id = str(trade.get("trade_id") or "")
                created = trade.get("created_time")
                source_ms = _rfc3339_to_ms(created)
                self.store.append(
                    make_record(
                        "trade",
                        trade,
                        ticker=ticker,
                        source_ts_ms=source_ms,
                    )
                )
                if trade_id:
                    seen.add(trade_id)
            # Cap memory of seen ids.
            if len(seen) > 50_000:
                self._seen_trades[ticker] = set(list(seen)[-25_000:])
                seen = self._seen_trades[ticker]
            if hit_known or not page.cursor:
                break
            cursor = page.cursor

    async def _poll_markets(self, client: MarginClient) -> None:
        while not self._stop.is_set():
            for ticker in self.tickers:
                try:
                    raw = await get_market_raw(client, ticker)
                    market = raw.get("market") if isinstance(raw, dict) else raw
                    source_ms = extract_source_ts_ms(market) if isinstance(market, dict) else None
                    self.store.append(
                        make_record(
                            "market_snapshot",
                            raw,
                            ticker=ticker,
                            source_ts_ms=source_ms,
                        )
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("market snapshot failed", ticker=ticker, error=str(exc))
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.market_interval_s)
            except asyncio.TimeoutError:
                pass

    async def _poll_funding(self, client: MarginClient) -> None:
        while not self._stop.is_set():
            for ticker in self.tickers:
                try:
                    est = await get_funding_estimate_raw(client, ticker)
                    self.store.append(
                        make_record("funding_estimate", est, ticker=ticker)
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("funding estimate failed", ticker=ticker, error=str(exc))
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.funding_interval_s)
            except asyncio.TimeoutError:
                pass

    async def _poll_premium(self, client: MarginClient) -> None:
        # Overlap windows slightly so gaps from clock skew are unlikely.
        lookback = max(int(self.premium_interval_s) + 30, 90)
        while not self._stop.is_set():
            end_ts = int(datetime.now(timezone.utc).timestamp())
            start_ts = end_ts - lookback
            for ticker in self.tickers:
                try:
                    data = await get_premium_index(
                        client, ticker, start_ts=start_ts, end_ts=end_ts
                    )
                    self.store.append(
                        make_record(
                            "premium_index",
                            {
                                "start_ts": start_ts,
                                "end_ts": end_ts,
                                "points": data.get("points") or [],
                            },
                            ticker=ticker,
                        )
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("premium_index poll failed", ticker=ticker, error=str(exc))
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.premium_interval_s)
            except asyncio.TimeoutError:
                pass

    async def _poll_risk_and_fees(self, client: MarginClient) -> None:
        while not self._stop.is_set():
            try:
                risk = await get_risk_parameters_raw(client)
                # Persist only energy-relevant multipliers to keep files smaller,
                # but keep full thresholds + filtered map.
                mult = risk.get("initial_margin_multiplier") or {}
                energy_mult = {
                    k: mult[k]
                    for k in self.tickers
                    if isinstance(mult, dict) and k in mult
                }
                self.store.append(
                    make_record(
                        "risk_parameters",
                        {
                            "liquidation_margin_ratio_threshold": risk.get(
                                "liquidation_margin_ratio_threshold"
                            ),
                            "queue_entry_margin_ratio_threshold": risk.get(
                                "queue_entry_margin_ratio_threshold"
                            ),
                            "initial_margin_multiplier_energy": energy_mult,
                            "initial_margin_multiplier_full": mult,
                        },
                    )
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("risk_parameters poll failed", error=str(exc))

            if self._fee_tiers_ok:
                try:
                    fees = await get_fee_tiers(client)
                    self.store.append(make_record("fee_tiers", fees))
                except MarginApiError as exc:
                    if exc.status == 401:
                        self._fee_tiers_ok = False
                        logger.info("fee_tiers auth failed — skipping further fee polls")
                    else:
                        logger.warning("fee_tiers poll failed", error=str(exc))
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("fee_tiers poll failed", error=str(exc))

            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.risk_interval_s)
            except asyncio.TimeoutError:
                pass

    async def _session_and_disk_loop(self) -> None:
        while not self._stop.is_set():
            await self._emit_session()
            disk = self.store.disk_usage_bytes()
            logger.info(
                "recorder disk usage",
                data_dir=str(self.store.data_dir),
                disk=format_bytes(disk),
                disk_bytes=disk,
                records=self.store.records_written,
                session_open=is_energy_session_open(),
                clock_offset_ms=getattr(self._creds, "_clock_offset_ms", 0),
            )
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.disk_log_interval_s)
            except asyncio.TimeoutError:
                pass

    async def _duration_watchdog(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stop.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            logger.info("recorder duration elapsed", duration_seconds=seconds)
            self.request_stop()

    def _install_signal_handlers(self) -> None:
        loop = asyncio.get_running_loop()

        def _handler() -> None:
            logger.info("recorder received shutdown signal")
            self.request_stop()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _handler)
            except (NotImplementedError, RuntimeError):
                # Windows / embedded loops may not support add_signal_handler.
                signal.signal(sig, lambda *_: self.request_stop())


def _rfc3339_to_ms(value: Any) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


async def backfill_historical_funding(
    client: MarginClient,
    tickers: list[str],
    store: JsonlStore,
    *,
    start_ts: int | None = None,
    end_ts: int | None = None,
) -> int:
    """Fetch and persist historical funding rates for each ticker."""
    written = 0
    for ticker in tickers:
        try:
            data = await get_historical_funding_rates(
                client, ticker, start_ts=start_ts, end_ts=end_ts
            )
        except MarginApiError as exc:
            logger.error("funding backfill failed", ticker=ticker, error=str(exc))
            continue
        rates = data.get("funding_rates") or []
        store.append(
            make_record(
                "funding_historical",
                {
                    "start_ts": start_ts,
                    "end_ts": end_ts,
                    "funding_rates": rates,
                },
                ticker=ticker,
            )
        )
        written += 1
        print(f"backfill-funding {ticker}: {len(rates)} rates", flush=True)
    return written
