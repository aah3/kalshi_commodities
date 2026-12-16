"""
Gated live runner. The only research module that may import ``margin.trading``.

Disabled unless ``require_live_runner_gates`` passes (mode=live, --confirm-prod,
KALSHI_ALLOW_PROD_ORDERS=1) and Phase 4 send gates pass. Notional caps are
enforced inside ``place_limit_order``.
"""

from __future__ import annotations

import asyncio
import signal
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import config
from credentials.credential_manager import CredentialManager
from logging_.structured_logger import logger
from margin.client import MarginClient
from margin.orderbook import OrderBook
from margin.safety import SafetyError, kill_switch_active
from margin.trading import cancel_all_for_ticker, place_limit_order
from margin.ws import MarginWebSocket
from research.live_gates import require_live_runner_gates
from research.runner_policy import paper_intent_permitted, session_action
from research.runner_state import LegSnapshot, RunnerState, save_runner_state
from research.strategies import MULTI_LEG_STRATEGIES, build_strategy
from research.strategies.base import StrategyContext
from research.strategies.brent_wti_spread import PortfolioStrategyContext
from research.types import MarketEvent

_ZERO = Decimal("0")


class LiveStrategyRunner:
    """Places real orders only after every live gate. Default process path is paper."""

    def __init__(
        self,
        *,
        strategy_name: str,
        credentials: CredentialManager,
        confirm_prod: bool,
        ticker: str = "KXWTIFUTURE",
        state_dir: str | None = None,
        strategy_kwargs: dict | None = None,
        heartbeat_seconds: float = 30.0,
        cancel_on_exit: bool = False,
        friday_flatten_minutes: float = 30.0,
    ) -> None:
        self.decision = require_live_runner_gates(mode="live", confirm_prod=confirm_prod)
        if strategy_name not in ("funding_carry", "brent_wti_spread"):
            raise ValueError(f"runner strategy must be funding_carry or brent_wti_spread, got {strategy_name}")
        self.strategy_name = strategy_name
        self.creds = credentials
        self.confirm_prod = confirm_prod
        self.ticker = ticker
        self.state_dir = state_dir or str(config.DATA_DIR) + "/runner"
        self.strategy_kwargs = dict(strategy_kwargs or {})
        self.heartbeat_seconds = heartbeat_seconds
        self.cancel_on_exit = cancel_on_exit
        self.friday_flatten_minutes = friday_flatten_minutes
        self.multi = strategy_name in MULTI_LEG_STRATEGIES
        self.strategy = build_strategy(strategy_name, **self._strat_kwargs())
        self.tickers: tuple[str, ...] = (
            tuple(getattr(self.strategy, "tickers", ())) or ("KXBRENTFUTURE", "KXWTIFUTURE")
            if self.multi
            else (ticker,)
        )
        self._stop = asyncio.Event()
        self._positions: dict[str, Decimal] = {t: _ZERO for t in self.tickers}
        self._touch: dict[str, tuple[Decimal | None, Decimal | None]] = {t: (None, None) for t in self.tickers}
        self._mids: dict[str, Decimal | None] = {t: None for t in self.tickers}
        self._funding: dict[str, Decimal | None] = {t: None for t in self.tickers}
        self._desired: dict[str, Decimal] | None = None
        self._last_sent: dict[str, Decimal] | None = None
        self._last_event_ts_ms: int | None = None
        self._session_action = "idle"
        self._notes: list[str] = [
            "LIVE orders enabled",
            "two-leg IM offsets unverified — caps are per order, not portfolio SPAN",
            f"phase4_mode={self.decision.mode}",
        ]

    def _strat_kwargs(self) -> dict:
        raw = dict(self.strategy_kwargs)
        if not self.multi:
            raw.setdefault("ticker", self.ticker)
        return raw

    def request_stop(self) -> None:
        self._stop.set()

    async def run(self) -> int:
        logger.warning(
            "live runner start",
            strategy=self.strategy_name,
            mode="live",
            gate=self.decision.mode,
            tickers=list(self.tickers),
            cancel_on_exit=self.cancel_on_exit,
        )
        self._install_signals()
        async with MarginClient(credentials=self.creds) as client:
            await self._refresh_positions(client)
            tasks = [
                asyncio.create_task(self._ws_loop(), name="live-ws"),
                asyncio.create_task(self._supervisor(client), name="live-supervisor"),
                asyncio.create_task(self._heartbeat(), name="live-heartbeat"),
                asyncio.create_task(self._poll_funding(client), name="live-funding"),
            ]
            try:
                await self._stop.wait()
            finally:
                if self.cancel_on_exit:
                    await self._cancel_resting(client, reason="shutdown_cancel")
                self._persist()
                logger.shutdown(strategy=self.strategy_name, mode="live", cancel_on_exit=self.cancel_on_exit)
                for t in tasks:
                    t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        return 0

    async def _supervisor(self, client: MarginClient) -> None:
        while not self._stop.is_set():
            action = session_action(flatten_minutes_before_close=self.friday_flatten_minutes)
            self._session_action = action
            if kill_switch_active():
                logger.warning("live kill-switch active — cancelling resting, not placing")
                await self._cancel_resting(client, reason="kill_switch_cancel")
            elif action != "trade":
                await self._cancel_resting(client, reason=f"session_{action}")
                await self._flatten_live(client, reason=f"session_{action}")
            elif self._desired is not None and self._desired != self._last_sent:
                targets = self._desired
                await self.handle_targets(client, targets, reason="strategy")
                self._last_sent = dict(targets)
            self._persist()
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                pass

    async def _ws_loop(self) -> None:
        """Restart the margin WS until stop. MarginWebSocket already reconnects internally."""
        while not self._stop.is_set():

            def on_book(book: OrderBook, reason: str) -> None:
                self._touch[book.ticker] = (book.best_bid, book.best_ask)
                if book.best_bid is not None and book.best_ask is not None:
                    self._mids[book.ticker] = (book.best_bid + book.best_ask) / Decimal("2")
                self._last_event_ts_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                self._consider_strategy(record_type="ws_book", ticker=book.ticker)

            def on_ticker(msg: dict[str, Any]) -> None:
                self._last_event_ts_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                tick = str(msg.get("market_ticker") or "")
                self._consider_strategy(record_type="ws_ticker", ticker=tick or None)

            ws = MarginWebSocket(list(self.tickers), self.creds, on_book=on_book, on_ticker=on_ticker)
            try:
                await ws.run()
            except asyncio.CancelledError:
                ws.stop()
                raise
            if self._stop.is_set():
                return
            logger.warning("live WS ended — reconnecting supervisor")
            await asyncio.sleep(1.0)

    async def _heartbeat(self) -> None:
        while not self._stop.is_set():
            logger.info(
                "runner heartbeat",
                mode="live",
                strategy=self.strategy_name,
                session=self._session_action,
                positions={t: format(q, "f") for t, q in self._positions.items()},
                last_event_ts_ms=self._last_event_ts_ms,
                kill_switch=kill_switch_active(),
            )
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.heartbeat_seconds)
            except asyncio.TimeoutError:
                pass

    def _consider_strategy(self, *, record_type: str, ticker: str | None) -> None:
        if self._session_action != "trade":
            return
        ts = self._last_event_ts_ms or _now_ms()
        ev = MarketEvent(record_type=record_type, ts_ms=ts, ticker=ticker, payload={})
        if self.multi:
            ctx = PortfolioStrategyContext(
                cash=_ZERO,
                equity=_ZERO,
                positions=dict(self._positions),
                marks=dict(self._mids),
                best_bids={t: self._touch[t][0] for t in self.tickers},
                best_asks={t: self._touch[t][1] for t in self.tickers},
                session_open=True,
                ts_ms=ts,
                tickers=self.tickers,
                funding_rates=dict(self._funding),
                halt_sources={t: [] for t in self.tickers},
                mid_brent=self._mids.get("KXBRENTFUTURE"),
                mid_wti=self._mids.get("KXWTIFUTURE"),
            )
            intent = self.strategy.on_portfolio_event(ev, ctx)  # type: ignore[attr-defined]
            if intent is not None:
                self._desired = dict(intent.targets)
                logger.signal_generated(strategy=self.strategy_name, reason=intent.reason, mode="live")
            return
        mark = self._mids.get(self.ticker)
        bid, ask = self._touch.get(self.ticker, (None, None))
        ctx = StrategyContext(
            position=self._positions.get(self.ticker, _ZERO),
            cash=_ZERO,
            equity=_ZERO,
            mark=mark,
            best_bid=bid,
            best_ask=ask,
            session_open=True,
            funding_rate_estimate=self._funding.get(self.ticker),
            funding_mark=mark,
            premium_index=None,
            funding_deadband=Decimal("0.0001"),
            funding_cap=Decimal("0.01"),
            halt_sources=[],
            ts_ms=ts,
            ticker=self.ticker,
        )
        intent = self.strategy.on_event(ev, ctx)  # type: ignore[attr-defined]
        if intent is not None:
            self._desired = {self.ticker: intent.target_position}
            logger.signal_generated(strategy=self.strategy_name, reason=intent.reason, mode="live")

    async def _poll_funding(self, client: MarginClient) -> None:
        from margin.market_data import get_funding_estimate_raw
        from margin.decimal_util import to_decimal

        while not self._stop.is_set():
            if self._session_action == "trade":
                for t in self.tickers:
                    try:
                        raw = await get_funding_estimate_raw(client, t)
                        if isinstance(raw, dict):
                            self._funding[t] = to_decimal(raw.get("funding_rate"))
                        self._last_event_ts_ms = _now_ms()
                        self._consider_strategy(record_type="funding_estimate", ticker=t)
                    except Exception as exc:
                        logger.warning("live funding poll failed", ticker=t, error=str(exc))
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=30.0)
            except asyncio.TimeoutError:
                pass

    async def handle_targets(
        self,
        client: MarginClient,
        targets: dict[str, Decimal],
        *,
        reason: str,
    ) -> None:
        """Place at most the delta toward each target. Caps enforced by Phase 4."""
        ok, detail = paper_intent_permitted(
            kill_switch=kill_switch_active(),
            positions=self._positions,
            targets=targets,
        )
        if not ok:
            logger.warning("live kill-switch blocked new order", detail=detail)
            self._notes.append(detail)
            return
        for ticker, target in targets.items():
            current = self._positions.get(ticker, _ZERO)
            delta = target - current
            if delta == _ZERO:
                continue
            await self._place_delta(client, ticker, delta, reason=reason)

    async def _flatten_live(self, client: MarginClient, *, reason: str) -> None:
        if all(q == _ZERO for q in self._positions.values()):
            return
        await self.handle_targets(client, {t: _ZERO for t in self.tickers}, reason=reason)

    async def _place_delta(self, client: MarginClient, ticker: str, delta: Decimal, *, reason: str) -> None:
        facts = await client.ensure_known_ticker(ticker)
        side = "buy" if delta > 0 else "sell"
        qty = abs(delta)
        bid, ask = self._touch.get(ticker, (None, None))
        # Join the touch (post-only). Do not cross. Missing touch → skip.
        px = bid if side == "buy" else ask
        if px is None or px <= 0:
            self._notes.append(f"skip live {ticker}: no touch for post-only {side}")
            logger.warning("live skip — no touch", ticker=ticker, side=side, reason=reason)
            return
        try:
            result = await place_limit_order(
                client,
                facts,
                side=side,
                quantity=qty,
                price=px,
                send=True,
                confirm_prod=self.confirm_prod,
                post_only=True,
            )
        except SafetyError as exc:
            logger.warning("live order refused by safety gate", ticker=ticker, error=str(exc), reason=reason)
            self._notes.append(str(exc))
            return
        if result.sent:
            logger.order_sent(ticker=ticker, side=side, quantity=str(qty), price=str(px), reason=reason)
            await self._refresh_positions(client)
        else:
            logger.info("live order not sent", ticker=ticker, error=result.error, reason=reason)

    async def _cancel_resting(self, client: MarginClient, *, reason: str) -> None:
        for t in self.tickers:
            try:
                await cancel_all_for_ticker(
                    client,
                    t,
                    send=True,
                    confirm_prod=self.confirm_prod,
                )
                logger.info("live cancel resting", ticker=t, reason=reason)
            except SafetyError as exc:
                logger.warning("live cancel refused", ticker=t, error=str(exc))

    async def _refresh_positions(self, client: MarginClient) -> None:
        for t in self.tickers:
            try:
                positions = await client.get_positions(ticker=t)
            except Exception as exc:
                logger.warning("live position poll failed", ticker=t, error=str(exc))
                continue
            qty = _ZERO
            for p in positions:
                if getattr(p, "market_ticker", None) == t and p.position is not None:
                    qty += p.position
            self._positions[t] = qty

    def _persist(self) -> None:
        legs = {
            t: LegSnapshot(
                ticker=t,
                cash=_ZERO,
                position=self._positions.get(t, _ZERO),
                entry_price=None,
                mark=None,
                realized_pnl=_ZERO,
                fees=_ZERO,
                funding_paid=_ZERO,
                funding_received=_ZERO,
            )
            for t in self.tickers
        }
        save_runner_state(
            RunnerState(
                strategy=self.strategy_name,
                mode="live",
                tickers=self.tickers,
                starting_cash=_ZERO,
                legs=legs,
                last_event_ts_ms=self._last_event_ts_ms,
                session_action=self._session_action,
                notes=self._notes,
            ),
            self.state_dir,
        )

    def _install_signals(self) -> None:
        try:
            loop = asyncio.get_running_loop()
            loop.add_signal_handler(signal.SIGINT, self.request_stop)
            loop.add_signal_handler(signal.SIGTERM, self.request_stop)
        except (NotImplementedError, RuntimeError):
            pass


async def run_live(**kwargs: Any) -> int:
    """Entry used only after the CLI has already checked live gates."""
    runner = LiveStrategyRunner(**kwargs)
    return await runner.run()


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)
