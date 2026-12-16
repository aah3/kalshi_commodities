"""
Paper-trading simulator against live WS/REST market data.

IMPORTANT: This module must **never** import ``margin.trading`` or call
``MarginClient.create_order`` / cancel. Fills are virtual against the live book.
"""

from __future__ import annotations

import asyncio
import signal
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import config
from credentials.credential_manager import CredentialManager
from logging_.structured_logger import logger
from margin.client import MarginApiError, MarginClient, MarginNotFoundError, MarketFacts
from margin.decimal_util import to_decimal
from margin.orders import assert_no_submit, build_limit_order_dry_run
from margin.orderbook import OrderBook
from margin.ws import MarginWebSocket
from recording.schema import make_record
from recording.storage import JsonlStore
from research.account import SimAccount
from research.engine import BacktestEngine
from research.fill_model import mid_from_book
from research.strategies.base import Strategy
from research.types import (
    BacktestReport,
    Fill,
    FillModelConfig,
    MarketEvent,
    RiskConfig,
    StrategyIntent,
)

class LiveOrderForbidden(RuntimeError):
    """Raised if the paper path attempts any live order send."""


def _forbid_live_order(*_args: Any, **_kwargs: Any) -> Any:
    raise LiveOrderForbidden(
        "paper broker cannot call place_order / create_order / send — simulated fills only"
    )


def install_paper_send_guards(client: MarginClient | None = None) -> None:
    """
    Runtime guard: any accidental create/cancel on a client used by paper must fail.

    Also asserts this module never imported ``margin.trading`` as a dependency of the
    paper fill path (import for typing elsewhere in-process is tolerated).
    """
    if client is not None:
        client.create_order = _forbid_live_order  # type: ignore[method-assign]
        client.cancel_order = _forbid_live_order  # type: ignore[method-assign]


def assert_paper_module_safe() -> None:
    """Static-ish check used by tests: paper.py source must not import margin.trading."""
    import ast
    from pathlib import Path

    src = Path(__file__).resolve()
    tree = ast.parse(src.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "margin.trading" or alias.name.startswith("margin.trading."):
                    raise LiveOrderForbidden("paper.py must not import margin.trading")
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module == "margin.trading" or node.module.startswith("margin.trading."):
                raise LiveOrderForbidden("paper.py must not import margin.trading")


class PaperBroker:
    """
    Virtual broker: builds dry-run payloads for audit, fills against local book.

    Never calls create_order / cancel_order.
    """

    def __init__(
        self,
        account: SimAccount,
        facts: MarketFacts,
        *,
        fill_cfg: FillModelConfig | None = None,
        store: JsonlStore | None = None,
    ) -> None:
        assert_paper_module_safe()
        self.account = account
        self.facts = facts
        self.fill_cfg = fill_cfg or FillModelConfig()
        self.store = store
        self._book_payload: dict[str, Any] | None = None
        self._mid: Decimal | None = facts.reference_price

    def place_order(self, *args: Any, **kwargs: Any) -> None:
        """Explicitly unavailable — paper never sends."""
        _forbid_live_order(*args, **kwargs)

    def send(self, *args: Any, **kwargs: Any) -> None:
        _forbid_live_order(*args, **kwargs)

    def update_book(self, book: OrderBook) -> None:
        bids = [[str(l.price), str(l.quantity)] for l in book.bid_levels(25)]
        asks = [[str(l.price), str(l.quantity)] for l in book.ask_levels(25)]
        self._book_payload = {
            "best_bid": str(book.best_bid) if book.best_bid is not None else None,
            "best_ask": str(book.best_ask) if book.best_ask is not None else None,
            "bids": bids,
            "asks": asks,
        }
        self._mid = mid_from_book(self._book_payload, fallback=self._mid)
        if self._mid is not None:
            self.account.set_mark(self._mid)

    def execute_intent(self, intent: StrategyIntent, *, ts_ms: int | None = None) -> list[Fill]:
        """Simulate fills toward target. Uses dry-run builder only for validation/logging."""
        from research.fill_model import simulate_fill_to_target

        now_ms = ts_ms or int(datetime.now(timezone.utc).timestamp() * 1000)
        ok, detail = self.account.margin_ok_for_target(intent.target_position, self._mid)
        if not ok and intent.target_position != 0:
            logger.warning("paper margin block", detail=detail)
            return []

        fills: list[Fill] = []
        legs = simulate_fill_to_target(
            current_position=self.account.position,
            target_position=intent.target_position,
            book_payload=self._book_payload,
            mid=self._mid,
            cfg=self.fill_cfg,
            ts_ms=now_ms,
            ticker=self.facts.ticker,
            reason=intent.reason,
            prefer_maker=intent.prefer_maker,
        )
        for side, qty, px, fee, aggr in legs:
            # Audit: build dry-run payload (never submit).
            try:
                dry = build_limit_order_dry_run(
                    self.facts,
                    side=side,
                    quantity=qty,
                    price=px,
                )
                assert_no_submit(dry)
                if dry.would_submit:
                    raise LiveOrderForbidden("paper broker refused: dry-run marked submit")
            except LiveOrderForbidden:
                raise
            except Exception as exc:
                logger.warning("paper dry-run build skipped", error=str(exc))
                dry = None

            fill = Fill(
                ts_ms=now_ms,
                ticker=self.facts.ticker,
                side=side,
                quantity=qty,
                price=px,
                fee=fee,
                notional=qty * abs(px),
                reason=intent.reason,
                is_paper=True,
                aggressiveness=aggr,
                fee_source=self.fill_cfg.fee_source,
            )
            self.account.apply_fill(fill)
            fills.append(fill)
            if self.store is not None:
                self.store.append(
                    make_record(
                        "paper_fill",
                        {
                            "side": side,
                            "quantity": str(qty),
                            "price": str(px),
                            "fee": str(fee),
                            "aggressiveness": aggr,
                            "fee_source": self.fill_cfg.fee_source,
                            "reason": intent.reason,
                            "position_after": str(self.account.position),
                            "dry_run_payload": dry.payload if dry else None,
                            "sent": False,
                        },
                        ticker=self.facts.ticker,
                        source_ts_ms=now_ms,
                    )
                )
        return fills


class PaperTrader:
    """Live WS paper loop for one strategy / ticker."""

    def __init__(
        self,
        strategy: Strategy,
        credentials: CredentialManager,
        *,
        ticker: str,
        starting_cash: Decimal | str = "1000",
        duration_seconds: float | None = None,
        data_dir: str | Path | None = None,
        fill_cfg: FillModelConfig | None = None,
        risk_cfg: RiskConfig | None = None,
    ) -> None:
        self.strategy = strategy
        self.creds = credentials
        self.ticker = ticker
        self.starting_cash = Decimal(str(starting_cash))
        self.duration_seconds = duration_seconds
        self.data_dir = Path(data_dir or config.DATA_DIR) / "paper"
        self.fill_cfg = fill_cfg or FillModelConfig()
        self.risk_cfg = risk_cfg or RiskConfig()
        self._stop = asyncio.Event()
        self._engine_state: BacktestEngine | None = None
        self.broker: PaperBroker | None = None
        self.account: SimAccount | None = None
        self.store = JsonlStore(self.data_dir)

    def request_stop(self) -> None:
        self._stop.set()

    async def run(self) -> BacktestReport:
        async with MarginClient(credentials=self.creds) as client:
            install_paper_send_guards(client)
            try:
                facts = await client.ensure_known_ticker(self.ticker)
            except MarginNotFoundError:
                raise
            except MarginApiError:
                raise

            self.account = SimAccount(
                starting_cash=self.starting_cash,
                ticker=self.ticker,
                risk=self.risk_cfg,
            )
            self.broker = PaperBroker(
                self.account,
                facts,
                fill_cfg=self.fill_cfg,
                store=self.store,
            )
            # Reuse engine helpers for funding estimate polling + strategy context.
            self._engine_state = BacktestEngine(
                ticker=self.ticker,
                strategy=self.strategy,
                starting_cash=self.starting_cash,
                fill_cfg=self.fill_cfg,
                risk_cfg=self.risk_cfg,
            )
            # Share the same account object.
            self._engine_state.account = self.account

            self.store.append(
                make_record(
                    "paper_meta",
                    {
                        "phase": "start",
                        "strategy": getattr(self.strategy, "name", ""),
                        "ticker": self.ticker,
                        "starting_cash": str(self.starting_cash),
                        "note": "paper broker never calls create_order",
                    },
                    ticker=self.ticker,
                )
            )

            tasks = [
                asyncio.create_task(self._run_ws(facts), name="paper-ws"),
                asyncio.create_task(self._poll_funding(client), name="paper-funding"),
            ]
            if self.duration_seconds:
                tasks.append(asyncio.create_task(self._duration(self.duration_seconds)))

            try:
                await self._stop.wait()
            finally:
                self.request_stop()
                for t in tasks:
                    t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                self.store.append(
                    make_record(
                        "paper_meta",
                        {
                            "phase": "stop",
                            "equity": str(self.account.equity),
                            "position": str(self.account.position),
                            "fills": len(self.account.fills),
                        },
                        ticker=self.ticker,
                    )
                )
                self.store.close()

        assert self.account is not None
        from research.metrics import sharpe_from_equity_curve

        return BacktestReport(
            strategy=getattr(self.strategy, "name", "paper"),
            ticker=self.ticker,
            start_ts_ms=None,
            end_ts_ms=None,
            starting_cash=self.account.starting_cash,
            ending_cash=self.account.cash,
            ending_equity=self.account.equity,
            realized_pnl=self.account.realized_pnl,
            unrealized_pnl=self.account.unrealized_pnl,
            funding_paid=self.account.funding_paid,
            funding_received=self.account.funding_received,
            funding_net=self.account.funding_net,
            fees=self.account.fees_paid,
            trade_count=len(self.account.fills),
            max_drawdown=self.account.max_drawdown,
            min_liquidation_buffer_pct=self.account.min_liq_buffer_pct,
            sharpe=sharpe_from_equity_curve(self.account.equity_curve),
            fee_source=self.fill_cfg.fee_source,
            risk_source="paper_live_book",
            fills=list(self.account.fills),
            funding_events=list(self.account.funding_events),
            notes=["paper session — simulated fills only; never create_order"],
            equity_curve=list(self.account.equity_curve),
        )

    async def _run_ws(self, facts: MarketFacts) -> None:
        assert self.broker is not None and self._engine_state is not None

        def on_book(book: OrderBook, reason: str) -> None:
            assert self.broker is not None and self._engine_state is not None
            self.broker.update_book(book)
            payload = self.broker._book_payload or {}
            ev = MarketEvent(
                record_type="ws_book",
                ts_ms=int(datetime.now(timezone.utc).timestamp() * 1000),
                ticker=book.ticker,
                payload=payload,
            )
            self._engine_state._ingest_market_state(ev)
            ctx = self._engine_state._context(ev)
            intent = self.strategy.on_event(ev, ctx)
            if intent is not None:
                self.broker.execute_intent(intent, ts_ms=ev.ts_ms)
            self.account.record_equity(ev.ts_ms)  # type: ignore[union-attr]

        def on_ticker(msg: dict[str, Any]) -> None:
            assert self._engine_state is not None and self.broker is not None
            ev = MarketEvent(
                record_type="ws_ticker",
                ts_ms=int(datetime.now(timezone.utc).timestamp() * 1000),
                ticker=str(msg.get("market_ticker") or self.ticker),
                payload=msg,
            )
            self._engine_state._ingest_market_state(ev)
            ctx = self._engine_state._context(ev)
            intent = self.strategy.on_event(ev, ctx)
            if intent is not None:
                self.broker.execute_intent(intent, ts_ms=ev.ts_ms)

        ws = MarginWebSocket([facts.ticker], self.creds, on_book=on_book, on_ticker=on_ticker)
        try:
            await ws.run()
        except asyncio.CancelledError:
            ws.stop()
            raise

    async def _poll_funding(self, client: MarginClient) -> None:
        from margin.market_data import get_funding_estimate_raw

        assert self._engine_state is not None and self.broker is not None
        while not self._stop.is_set():
            try:
                raw = await get_funding_estimate_raw(client, self.ticker)
                ev = MarketEvent(
                    record_type="funding_estimate",
                    ts_ms=int(datetime.now(timezone.utc).timestamp() * 1000),
                    ticker=self.ticker,
                    payload=raw if isinstance(raw, dict) else {},
                )
                self._engine_state._ingest_market_state(ev)
                ctx = self._engine_state._context(ev)
                intent = self.strategy.on_event(ev, ctx)
                if intent is not None:
                    self.broker.execute_intent(intent, ts_ms=ev.ts_ms)
            except Exception as exc:
                logger.warning("paper funding poll failed", error=str(exc))
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=30.0)
            except asyncio.TimeoutError:
                pass

    async def _duration(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stop.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            self.request_stop()
