"""
Long-running paper runner for funding_carry, brent_wti_spread, and commodity_zscore.

Simulated fills only. This module must never import ``margin.trading`` or call
``place_order`` / ``create_order``.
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
from margin.client import MarginClient
from margin.orderbook import OrderBook
from margin.safety import kill_switch_active
from margin.ws import MarginWebSocket
from research.engine import BacktestEngine
from research.fill_model import simulate_fill_to_target
from research.multi_engine import MultiTickerBacktestEngine
from research.paper import (
    LiveOrderForbidden,
    PaperBroker,
    assert_paper_module_safe,
    install_paper_send_guards,
)
from research.runner_policy import paper_intent_permitted, session_action
from research.runner_state import (
    RunnerState,
    fills_to_json,
    load_runner_state,
    save_runner_state,
    snapshot_account,
    snapshot_portfolio,
)
from research.strategies import MULTI_LEG_STRATEGIES, build_strategy
from research.types import Fill, FillModelConfig, MarketEvent, RiskConfig, SpreadRiskConfig, StrategyIntent

_ZERO = Decimal("0")


def assert_runner_module_safe() -> None:
    """paper_runner.py must not import margin.trading."""
    import ast

    src = Path(__file__).resolve()
    tree = ast.parse(src.read_text())
    for node in ast.walk(tree):
        mod = None
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        for name in names:
            if name == "margin.trading" or name.startswith("margin.trading."):
                raise LiveOrderForbidden("paper_runner.py must not import margin.trading")
            if name.endswith("place_limit_order") or name == "place_order":
                raise LiveOrderForbidden("paper_runner.py must not reference place_order")


class PaperStrategyRunner:
    """Continuous paper session: WS reconnect, Friday flatten, weekend idle, resume."""

    def __init__(
        self,
        *,
        strategy_name: str,
        credentials: CredentialManager,
        ticker: str = "KXWTIFUTURE",
        starting_cash: str = "1000",
        state_dir: str | Path | None = None,
        strategy_kwargs: dict | None = None,
        fill_cfg: FillModelConfig | None = None,
        heartbeat_seconds: float = 30.0,
        flatten_on_exit: bool = True,
        friday_flatten_minutes: float = 30.0,
    ) -> None:
        assert_paper_module_safe()
        assert_runner_module_safe()
        if strategy_name not in ("funding_carry", "brent_wti_spread", "commodity_zscore"):
            raise ValueError(
                "runner strategy must be funding_carry, brent_wti_spread, or commodity_zscore, "
                f"got {strategy_name}"
            )
        self.strategy_name = strategy_name
        self.creds = credentials
        self.ticker = ticker
        self.starting_cash = Decimal(str(starting_cash))
        self.state_dir = Path(state_dir or (Path(config.DATA_DIR) / "runner"))
        self.strategy_kwargs = dict(strategy_kwargs or {})
        self.fill_cfg = fill_cfg or FillModelConfig()
        self.heartbeat_seconds = heartbeat_seconds
        self.flatten_on_exit = flatten_on_exit
        self.friday_flatten_minutes = friday_flatten_minutes
        self.multi = strategy_name in MULTI_LEG_STRATEGIES
        self.strategy = build_strategy(strategy_name, **self._strat_kwargs())
        self.tickers: tuple[str, ...] = (
            tuple(getattr(self.strategy, "tickers", ())) or ("KXBRENTFUTURE", "KXWTIFUTURE")
            if self.multi
            else (ticker,)
        )
        self._stop = asyncio.Event()
        self._last_event_ts_ms: int | None = None
        self._session_action = "idle"
        self._notes: list[str] = []
        self._ws: MarginWebSocket | None = None
        self._single_engine: BacktestEngine | None = None
        self._multi_engine: MultiTickerBacktestEngine | None = None
        self._broker: PaperBroker | None = None
        self._resumed = False

    def _strat_kwargs(self) -> dict:
        raw = dict(self.strategy_kwargs)
        if not self.multi:
            raw.setdefault("ticker", self.ticker)
            raw.setdefault("taker_fee_rate", self.fill_cfg.taker_fee_rate)
        return raw

    def request_stop(self) -> None:
        self._stop.set()
        if self._ws is not None:
            self._ws.stop()

    def place_order(self, *args: Any, **kwargs: Any) -> None:
        raise LiveOrderForbidden("paper runner cannot place_order")

    def send(self, *args: Any, **kwargs: Any) -> None:
        raise LiveOrderForbidden("paper runner cannot send")

    async def run(self) -> int:
        logger.info(
            "paper runner start",
            strategy=self.strategy_name,
            mode="paper",
            tickers=list(self.tickers),
            state_dir=str(self.state_dir),
            note="simulated fills only — never sends orders",
        )
        self._install_signals()
        async with MarginClient(credentials=self.creds) as client:
            install_paper_send_guards(client)
            await self._init(client)
            tasks = [
                asyncio.create_task(self._supervisor(), name="runner-supervisor"),
                asyncio.create_task(self._heartbeat(), name="runner-heartbeat"),
                asyncio.create_task(self._poll_funding(client), name="runner-funding"),
            ]
            try:
                await self._stop.wait()
            finally:
                if self.flatten_on_exit:
                    self._flatten("shutdown_flatten")
                self._persist()
                logger.shutdown(strategy=self.strategy_name, mode="paper")
                for t in tasks:
                    t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        return 0

    async def _init(self, client: MarginClient) -> None:
        facts = {}
        for t in self.tickers:
            facts[t] = await client.ensure_known_ticker(t)
        prior = load_runner_state(self.state_dir)
        if self.multi:
            self._multi_engine = MultiTickerBacktestEngine(
                tickers=self.tickers,
                strategy=self.strategy,  # type: ignore[arg-type]
                starting_cash=self.starting_cash,
                fill_cfg=self.fill_cfg,
                spread_risk=SpreadRiskConfig(),
            )
            if prior and prior.strategy == self.strategy_name:
                for t, snap in prior.legs.items():
                    leg = self._multi_engine.portfolio.legs.get(t)
                    if leg is not None:
                        snap.apply(leg)
                self._last_event_ts_ms = prior.last_event_ts_ms
                self._restore_strategy_state(prior.strategy_state)
                self._resumed = True
                logger.info("paper runner resumed", positions=self._positions())
        else:
            self._single_engine = BacktestEngine(
                ticker=self.ticker,
                strategy=self.strategy,  # type: ignore[arg-type]
                starting_cash=self.starting_cash,
                fill_cfg=self.fill_cfg,
                risk_cfg=RiskConfig(),
            )
            if prior and prior.strategy == self.strategy_name and self.ticker in prior.legs:
                prior.legs[self.ticker].apply(self._single_engine.account)
                self._last_event_ts_ms = prior.last_event_ts_ms
                self._restore_strategy_state(prior.strategy_state)
                self._resumed = True
                logger.info(
                    "paper runner resumed",
                    ticker=self.ticker,
                    position=str(self._single_engine.account.position),
                    cash=str(self._single_engine.account.cash),
                )
            self._broker = PaperBroker(
                self._single_engine.account,
                facts[self.ticker],
                fill_cfg=self.fill_cfg,
            )
        self._persist()

    async def _supervisor(self) -> None:
        ws_task: asyncio.Task | None = None
        while not self._stop.is_set():
            action = session_action(flatten_minutes_before_close=self.friday_flatten_minutes)
            self._session_action = action
            if action != "trade":
                self._flatten(f"session_{action}")
                self._persist()
                if ws_task is not None:
                    if self._ws is not None:
                        self._ws.stop()
                    ws_task.cancel()
                    await asyncio.gather(ws_task, return_exceptions=True)
                    ws_task = None
                    self._ws = None
            else:
                if kill_switch_active():
                    self._flatten("kill_switch_flatten")
                if ws_task is None or ws_task.done():
                    if ws_task is not None and ws_task.done() and not self._stop.is_set():
                        exc = ws_task.exception() if not ws_task.cancelled() else None
                        logger.warning("paper WS task ended — restarting", error=str(exc) if exc else "stopped")
                    ws_task = asyncio.create_task(self._run_ws(), name="runner-ws")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                pass
        if ws_task is not None:
            if self._ws is not None:
                self._ws.stop()
            ws_task.cancel()
            await asyncio.gather(ws_task, return_exceptions=True)

    async def _run_ws(self) -> None:
        def on_book(book: OrderBook, reason: str) -> None:
            payload = {
                "best_bid": str(book.best_bid) if book.best_bid is not None else None,
                "best_ask": str(book.best_ask) if book.best_ask is not None else None,
                "bids": [[str(l.price), str(l.quantity)] for l in book.bid_levels(25)],
                "asks": [[str(l.price), str(l.quantity)] for l in book.ask_levels(25)],
            }
            ev = MarketEvent(
                record_type="ws_book",
                ts_ms=int(datetime.now(timezone.utc).timestamp() * 1000),
                ticker=book.ticker,
                payload=payload,
            )
            if self._broker is not None and book.ticker == self.ticker:
                self._broker.update_book(book)
            self._on_event(ev)

        def on_ticker(msg: dict[str, Any]) -> None:
            tick = str(msg.get("market_ticker") or (self.ticker if not self.multi else ""))
            ev = MarketEvent(
                record_type="ws_ticker",
                ts_ms=int(datetime.now(timezone.utc).timestamp() * 1000),
                ticker=tick or None,
                payload=msg,
            )
            self._on_event(ev)

        self._ws = MarginWebSocket(list(self.tickers), self.creds, on_book=on_book, on_ticker=on_ticker)
        try:
            await self._ws.run()
        except asyncio.CancelledError:
            self._ws.stop()
            raise

    async def _poll_funding(self, client: MarginClient) -> None:
        from margin.market_data import get_funding_estimate_raw

        while not self._stop.is_set():
            if self._session_action == "trade":
                for t in self.tickers:
                    try:
                        raw = await get_funding_estimate_raw(client, t)
                        ev = MarketEvent(
                            record_type="funding_estimate",
                            ts_ms=int(datetime.now(timezone.utc).timestamp() * 1000),
                            ticker=t,
                            payload=raw if isinstance(raw, dict) else {},
                        )
                        self._on_event(ev)
                    except Exception as exc:
                        logger.warning("runner funding poll failed", ticker=t, error=str(exc))
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=30.0)
            except asyncio.TimeoutError:
                pass

    async def _heartbeat(self) -> None:
        while not self._stop.is_set():
            logger.info(
                "runner heartbeat",
                mode="paper",
                strategy=self.strategy_name,
                session=self._session_action,
                positions=self._positions(),
                equity=str(self._equity()),
                last_event_ts_ms=self._last_event_ts_ms,
                kill_switch=kill_switch_active(),
                resumed=self._resumed,
            )
            self._persist()
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.heartbeat_seconds)
            except asyncio.TimeoutError:
                pass

    def _on_event(self, ev: MarketEvent) -> None:
        self._last_event_ts_ms = ev.ts_ms
        action = session_action(ev.ts_ms, flatten_minutes_before_close=self.friday_flatten_minutes)
        self._session_action = action
        if action != "trade":
            self._flatten(f"session_{action}")
            self._persist()
            return
        if self.multi:
            assert self._multi_engine is not None
            self._multi_engine._ingest(ev)
            ctx = self._multi_engine._context(ev)
            intent = self.strategy.on_portfolio_event(ev, ctx)  # type: ignore[attr-defined]
            if intent is None:
                return
            ok, detail = paper_intent_permitted(
                kill_switch=kill_switch_active(),
                positions=self._positions_dec(),
                targets=intent.targets,
            )
            if not ok:
                logger.warning("paper kill-switch blocked entry", detail=detail)
                self._notes.append(detail)
                return
            self._fill_multi(intent.targets, ev.ts_ms, intent.reason)
        else:
            assert self._single_engine is not None and self._broker is not None
            self._single_engine._ingest_market_state(ev)
            ctx = self._single_engine._context(ev)
            intent = self.strategy.on_event(ev, ctx)  # type: ignore[attr-defined]
            if intent is None:
                return
            ok, detail = paper_intent_permitted(
                kill_switch=kill_switch_active(),
                positions=self._positions_dec(),
                targets={self.ticker: intent.target_position},
            )
            if not ok:
                logger.warning("paper kill-switch blocked entry", detail=detail)
                self._notes.append(detail)
                return
            self._broker.execute_intent(intent, ts_ms=ev.ts_ms)
        self._persist()

    def _flatten(self, reason: str) -> None:
        if all(p == _ZERO for p in self._positions_dec().values()):
            return
        if self.multi:
            self._fill_multi({t: _ZERO for t in self.tickers}, _now_ms(), reason)
        elif self._broker is not None:
            self._broker.execute_intent(StrategyIntent(_ZERO, reason, reduce_only=True), ts_ms=_now_ms())

    def _fill_multi(self, targets: dict[str, Decimal], ts_ms: int, reason: str) -> None:
        assert self._multi_engine is not None
        port = self._multi_engine.portfolio
        ok, detail = port.risk_ok_for_targets(targets, self._multi_engine._mids)
        if not ok and any(v != _ZERO for v in targets.values()):
            logger.warning("paper spread risk block", detail=detail)
            self._notes.append(detail)
            return
        for ticker, target in targets.items():
            mid = self._multi_engine._mids.get(ticker)
            book = self._multi_engine._books.get(ticker)
            if mid is None and book is None:
                self._notes.append(f"skip {ticker}: missing book/mark")
                continue
            legs = simulate_fill_to_target(
                current_position=port.position(ticker),
                target_position=target,
                book_payload=book,
                mid=mid,
                cfg=self.fill_cfg,
                ts_ms=ts_ms,
                ticker=ticker,
                reason=reason,
            )
            for side, qty, px, fee, aggr in legs:
                port.apply_fill(
                    Fill(
                        ts_ms=ts_ms,
                        ticker=ticker,
                        side=side,
                        quantity=qty,
                        price=px,
                        fee=fee,
                        notional=qty * abs(px),
                        reason=reason,
                        is_paper=True,
                        aggressiveness=aggr,
                        fee_source=self.fill_cfg.fee_source,
                    )
                )

    def _positions_dec(self) -> dict[str, Decimal]:
        if self._multi_engine is not None:
            return {t: self._multi_engine.portfolio.position(t) for t in self.tickers}
        if self._single_engine is not None:
            return {self.ticker: self._single_engine.account.position}
        return {t: _ZERO for t in self.tickers}

    def _positions(self) -> dict[str, str]:
        return {t: format(q, "f") for t, q in self._positions_dec().items()}

    def _equity(self) -> Decimal:
        if self._multi_engine is not None:
            return self._multi_engine.portfolio.equity
        if self._single_engine is not None:
            return self._single_engine.account.equity
        return self.starting_cash

    def _persist(self) -> None:
        if self._multi_engine is not None:
            legs = snapshot_portfolio(self._multi_engine.portfolio)
            fills = fills_to_json(self._multi_engine.portfolio.fills)
        elif self._single_engine is not None:
            legs = {self.ticker: snapshot_account(self._single_engine.account)}
            fills = fills_to_json(self._single_engine.account.fills)
        else:
            return
        state = RunnerState(
            strategy=self.strategy_name,
            mode="paper",
            tickers=self.tickers,
            starting_cash=self.starting_cash,
            legs=legs,
            fills=fills,
            last_event_ts_ms=self._last_event_ts_ms,
            session_action=self._session_action,
            notes=list(self._notes),
            strategy_state=self._capture_strategy_state(),
        )
        save_runner_state(state, self.state_dir)

    def _capture_strategy_state(self) -> dict[str, Any]:
        s = self.strategy
        out: dict[str, Any] = {}
        if hasattr(s, "_side"):
            out["side"] = int(getattr(s, "_side") or 0)
            hist = getattr(s, "_history", None)
            if hist is not None:
                out["history"] = [float(x) for x in hist]
        if hasattr(s, "_entered_for_funding_time"):
            est = getattr(s, "_last_estimate", None)
            out["last_estimate"] = format(est, "f") if est is not None else None
            out["entered_for_funding_time"] = getattr(s, "_entered_for_funding_time", None)
            out["post_funding_flat_pending"] = bool(getattr(s, "_post_funding_flat_pending", False))
        if hasattr(s, "_entry_price"):
            ep = getattr(s, "_entry_price")
            out["entry_price"] = format(ep, "f") if isinstance(ep, Decimal) else None
        if hasattr(s, "_entry_z"):
            ez = getattr(s, "_entry_z")
            out["entry_z"] = format(ez, "f") if isinstance(ez, Decimal) else None
        if hasattr(s, "_zscore"):
            current = s._zscore()
            out["current_z"] = format(current, "f") if isinstance(current, Decimal) else None
        if hasattr(s, "_tp_pct"):
            tp_pct = getattr(s, "_tp_pct")
            sl_pct = getattr(s, "_sl_pct", None)
            out["tp_pct"] = format(tp_pct, "f") if isinstance(tp_pct, Decimal) else None
            out["sl_pct"] = format(sl_pct, "f") if isinstance(sl_pct, Decimal) else None
        if hasattr(s, "_block_reentry"):
            out["block_reentry"] = bool(s._block_reentry)
        if hasattr(s, "_active_take_profit"):
            tp = getattr(s, "_active_take_profit")
            sl = getattr(s, "_active_stop_loss")
            vol = getattr(s, "_entry_vol", None)
            out["active_take_profit"] = format(tp, "f") if isinstance(tp, Decimal) else None
            out["active_stop_loss"] = format(sl, "f") if isinstance(sl, Decimal) else None
            out["tp_source"] = getattr(s, "_tp_source", None)
            out["sl_source"] = getattr(s, "_sl_source", None)
            out["entry_vol"] = format(vol, "f") if isinstance(vol, Decimal) else None
        if hasattr(s, "_entry_spread"):
            out["entry_spread"] = _dec_text(getattr(s, "_entry_spread"))
            out["unrealized_spread_pnl"] = _dec_text(getattr(s, "_unrealized_spread_pnl", None))
            out["spread_notional"] = _dec_text(getattr(s, "_spread_notional", None))
            out["qty_brent"] = _dec_text(getattr(s, "_qty_brent", None))
            out["qty_wti"] = _dec_text(getattr(s, "_qty_wti", None))
            out["entry_mark_brent"] = _dec_text(getattr(s, "_entry_mark_brent", None))
            out["entry_mark_wti"] = _dec_text(getattr(s, "_entry_mark_wti", None))
            out["bar_bucket"] = getattr(s, "_bar_bucket", None)
            out["blocked_bucket"] = getattr(s, "_blocked_bucket", None)
        if "bar_bucket" not in out and hasattr(s, "_bar_bucket"):
            out["bar_bucket"] = getattr(s, "_bar_bucket", None)
        if "blocked_bucket" not in out and hasattr(s, "_blocked_bucket"):
            out["blocked_bucket"] = getattr(s, "_blocked_bucket", None)
        return out

    def _restore_strategy_state(self, data: dict[str, Any]) -> None:
        if not data:
            return
        s = self.strategy
        if "side" in data and hasattr(s, "_side"):
            s._side = int(data["side"])
            hist = getattr(s, "_history", None)
            if hist is not None and data.get("history"):
                hist.clear()
                for x in data["history"]:
                    hist.append(float(x))
        if hasattr(s, "_entered_for_funding_time"):
            raw = data.get("last_estimate")
            s._last_estimate = Decimal(str(raw)) if raw not in (None, "") else None
            s._entered_for_funding_time = data.get("entered_for_funding_time")
            s._post_funding_flat_pending = bool(data.get("post_funding_flat_pending"))
        if hasattr(s, "_entry_price") and "entry_price" in data:
            raw_ep = data.get("entry_price")
            s._entry_price = Decimal(str(raw_ep)) if raw_ep not in (None, "") else None
        if hasattr(s, "_entry_z") and "entry_z" in data:
            raw_ez = data.get("entry_z")
            s._entry_z = Decimal(str(raw_ez)) if raw_ez not in (None, "") else None
        if hasattr(s, "_tp_pct") and ("tp_pct" in data or "sl_pct" in data):
            raw_tp_pct = data.get("tp_pct")
            raw_sl_pct = data.get("sl_pct")
            s._tp_pct = Decimal(str(raw_tp_pct)) if raw_tp_pct not in (None, "") else None
            s._sl_pct = Decimal(str(raw_sl_pct)) if raw_sl_pct not in (None, "") else None
        if hasattr(s, "_block_reentry") and "block_reentry" in data:
            s._block_reentry = bool(data["block_reentry"])
        if hasattr(s, "_active_take_profit") and "active_take_profit" in data:
            raw_tp = data.get("active_take_profit")
            raw_sl = data.get("active_stop_loss")
            raw_vol = data.get("entry_vol")
            s._active_take_profit = Decimal(str(raw_tp)) if raw_tp not in (None, "") else None
            s._active_stop_loss = Decimal(str(raw_sl)) if raw_sl not in (None, "") else None
            s._tp_source = data.get("tp_source")
            s._sl_source = data.get("sl_source")
            s._entry_vol = Decimal(str(raw_vol)) if raw_vol not in (None, "") else None
        if hasattr(s, "_entry_spread") and "entry_spread" in data:
            s._entry_spread = _parse_opt_dec(data.get("entry_spread"))
            s._unrealized_spread_pnl = _parse_opt_dec(data.get("unrealized_spread_pnl"))
            s._spread_notional = _parse_opt_dec(data.get("spread_notional"))
            s._qty_brent = _parse_opt_dec(data.get("qty_brent"))
            s._qty_wti = _parse_opt_dec(data.get("qty_wti"))
            s._entry_mark_brent = _parse_opt_dec(data.get("entry_mark_brent"))
            s._entry_mark_wti = _parse_opt_dec(data.get("entry_mark_wti"))
            raw_bar = data.get("bar_bucket")
            raw_block = data.get("blocked_bucket")
            s._bar_bucket = int(raw_bar) if raw_bar not in (None, "") else None
            s._blocked_bucket = int(raw_block) if raw_block not in (None, "") else None
        elif hasattr(s, "_bar_bucket") or hasattr(s, "_blocked_bucket"):
            if hasattr(s, "_bar_bucket") and "bar_bucket" in data:
                raw_bar = data.get("bar_bucket")
                s._bar_bucket = int(raw_bar) if raw_bar not in (None, "") else None
            if hasattr(s, "_blocked_bucket") and "blocked_bucket" in data:
                raw_block = data.get("blocked_bucket")
                s._blocked_bucket = int(raw_block) if raw_block not in (None, "") else None

    def _install_signals(self) -> None:
        try:
            loop = asyncio.get_running_loop()
            loop.add_signal_handler(signal.SIGINT, self.request_stop)
            loop.add_signal_handler(signal.SIGTERM, self.request_stop)
        except (NotImplementedError, RuntimeError):
            pass


def _dec_text(value: Any) -> str | None:
    return format(value, "f") if isinstance(value, Decimal) else None


def _parse_opt_dec(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    return Decimal(str(value))


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


async def run_paper(**kwargs: Any) -> int:
    runner = PaperStrategyRunner(**kwargs)
    return await runner.run()
