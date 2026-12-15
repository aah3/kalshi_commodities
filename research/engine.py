"""
Event-driven backtest engine.

Replays recorded JSONL via ``recording.reader`` in time order.
Strategies return target positions; fills are simulated — never live orders.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

from margin.decimal_util import to_decimal
from recording.reader import iter_records
from research.account import SimAccount, parse_mark_from_market_payload
from research.fill_model import mid_from_book, simulate_fill_to_target
from research.strategies.base import Strategy, StrategyContext
from research.strategies.overlays import session_open_at_ms
from research.types import (
    BacktestReport,
    Fill,
    FillModelConfig,
    MarketEvent,
    RiskConfig,
    StrategyIntent,
)

_ZERO = Decimal("0")

# Record types that drive the engine (others ignored but tolerated).
_REPLAY_TYPES = (
    "ws_book",
    "ws_ticker",
    "trade",
    "market_snapshot",
    "funding_estimate",
    "funding_historical",
    "premium_index",
    "session",
)


def _event_ts_ms(rec: dict[str, Any]) -> int:
    source = rec.get("source_ts_ms")
    recv = rec.get("ts_ms")
    try:
        if source is not None and int(source) != 0:
            return int(source)
    except (TypeError, ValueError):
        pass
    try:
        return int(recv or 0)
    except (TypeError, ValueError):
        return 0


def records_to_events(
    records: Iterable[dict[str, Any]],
    *,
    ticker: str | None = None,
    start_ts_ms: int | None = None,
    end_ts_ms: int | None = None,
) -> list[MarketEvent]:
    events: list[MarketEvent] = []
    for rec in records:
        rtype = str(rec.get("record_type", ""))
        if rtype not in _REPLAY_TYPES:
            continue
        ts = _event_ts_ms(rec)
        if start_ts_ms is not None and ts and ts < start_ts_ms:
            continue
        if end_ts_ms is not None and ts and ts > end_ts_ms:
            continue
        tick = rec.get("ticker")
        if ticker and tick and str(tick) != ticker:
            # Allow unscoped records (risk_parameters etc. already filtered).
            if rtype not in ("session",):
                continue
        payload = rec.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        events.append(
            MarketEvent(
                record_type=rtype,
                ts_ms=ts,
                ticker=str(tick) if tick else ticker,
                payload=payload,
                source_ts_ms=int(rec["source_ts_ms"]) if rec.get("source_ts_ms") is not None else None,
                raw=rec,
            )
        )
    events.sort(key=lambda e: (e.ts_ms, e.record_type))
    return events


class BacktestEngine:
    """Replay MarketEvents through a strategy + sim account."""

    def __init__(
        self,
        *,
        ticker: str,
        strategy: Strategy,
        starting_cash: Decimal | str = "1000",
        fill_cfg: FillModelConfig | None = None,
        risk_cfg: RiskConfig | None = None,
    ) -> None:
        self.ticker = ticker
        self.strategy = strategy
        self.fill_cfg = fill_cfg or FillModelConfig()
        self.account = SimAccount(
            starting_cash=Decimal(str(starting_cash)),
            ticker=ticker,
            risk=risk_cfg or RiskConfig(),
        )
        self._book: dict[str, Any] | None = None
        self._mid: Decimal | None = None
        self._funding_rate: Decimal | None = None
        self._funding_mark: Decimal | None = None
        self._premium: Decimal | None = None
        self._deadband: Decimal | None = Decimal("0.0001")
        self._funding_cap: Decimal | None = Decimal("0.01")
        self._halt: list[Any] = []
        self._best_bid: Decimal | None = None
        self._best_ask: Decimal | None = None
        self._seen_funding_times: set[str] = set()

    def run(self, events: Iterable[MarketEvent]) -> BacktestReport:
        event_list = list(events)
        start_ms = event_list[0].ts_ms if event_list else None
        end_ms = event_list[-1].ts_ms if event_list else None
        notes: list[str] = []
        if not event_list:
            notes.append("no events to replay (sparse/empty dataset)")

        for ev in event_list:
            self._ingest_market_state(ev)
            # Accrue funding on the position held into the event, then let the
            # strategy exit (doc: hold through cutoff, flatten after).
            if ev.record_type == "funding_historical":
                self._apply_historical_funding(ev)
            ctx = self._context(ev)
            intent = self.strategy.on_event(ev, ctx)
            if intent is not None:
                self._apply_intent(intent, ev.ts_ms)
            self.account.record_equity(ev.ts_ms)

        # Final mark-to-market.
        if self._mid is not None:
            self.account.set_mark(self._mid)

        return BacktestReport(
            strategy=getattr(self.strategy, "name", type(self.strategy).__name__),
            ticker=self.ticker,
            start_ts_ms=start_ms,
            end_ts_ms=end_ms,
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
            fills=list(self.account.fills),
            funding_events=list(self.account.funding_events),
            notes=notes + list(self.account.notes),
            equity_curve=list(self.account.equity_curve),
        )

    def _ingest_market_state(self, ev: MarketEvent) -> None:
        p = ev.payload
        if ev.record_type == "ws_book":
            self._book = p
            self._best_bid = to_decimal(p.get("best_bid"))
            self._best_ask = to_decimal(p.get("best_ask"))
            self._mid = mid_from_book(p, fallback=self._mid)
            if self._mid is not None:
                self.account.set_mark(self._mid)
        elif ev.record_type == "ws_ticker":
            bid = to_decimal(p.get("bid"))
            ask = to_decimal(p.get("ask"))
            self._best_bid = bid or self._best_bid
            self._best_ask = ask or self._best_ask
            if bid is not None and ask is not None:
                self._mid = (bid + ask) / Decimal("2")
                self.account.set_mark(self._mid)
            fr = p.get("funding_rate")
            if isinstance(fr, dict):
                self._funding_rate = to_decimal(fr.get("funding_rate")) or self._funding_rate
        elif ev.record_type == "trade":
            px = to_decimal(p.get("price"))
            if px is not None:
                self._mid = px
                self.account.set_mark(px)
        elif ev.record_type == "market_snapshot":
            mark, liq = parse_mark_from_market_payload(p)
            if mark is not None:
                self._mid = mark
                self.account.set_mark(mark, liquidation_mark=liq)
            market = p.get("market") if isinstance(p.get("market"), dict) else p
            if isinstance(market, dict):
                self._deadband = to_decimal(market.get("funding_deadband")) or self._deadband
                self._funding_cap = to_decimal(market.get("funding_cap")) or self._funding_cap
                halt = market.get("halt_sources")
                self._halt = list(halt) if isinstance(halt, list) else []
                sched = market.get("schedule")
                # schedule used via session_open_at_ms primarily
                _ = sched
        elif ev.record_type == "funding_estimate":
            self._funding_rate = to_decimal(p.get("funding_rate"))
            self._funding_mark = to_decimal(p.get("mark_price"))
            self._premium = to_decimal(p.get("premium_index"))
            if self._funding_mark is not None:
                self._mid = self._funding_mark
                self.account.set_mark(self._funding_mark)
        elif ev.record_type == "premium_index":
            points = p.get("points") or []
            if points and isinstance(points[-1], dict):
                self._premium = to_decimal(points[-1].get("premium_index"))

    def _context(self, ev: MarketEvent) -> StrategyContext:
        return StrategyContext(
            position=self.account.position,
            cash=self.account.cash,
            equity=self.account.equity,
            mark=self.account.mark or self._mid,
            best_bid=self._best_bid,
            best_ask=self._best_ask,
            session_open=session_open_at_ms(ev.ts_ms) if ev.ts_ms else True,
            funding_rate_estimate=self._funding_rate,
            funding_mark=self._funding_mark,
            premium_index=self._premium,
            funding_deadband=self._deadband,
            funding_cap=self._funding_cap,
            halt_sources=list(self._halt),
            ts_ms=ev.ts_ms,
            ticker=self.ticker,
        )

    def _apply_intent(self, intent: StrategyIntent, ts_ms: int) -> None:
        ok, detail = self.account.margin_ok_for_target(intent.target_position, self._mid)
        if not ok:
            self.account.notes.append(f"ts={ts_ms} blocked: {detail}")
            # Still allow flatten.
            if intent.target_position != _ZERO:
                return

        legs = simulate_fill_to_target(
            current_position=self.account.position,
            target_position=intent.target_position,
            book_payload=self._book,
            mid=self._mid,
            cfg=self.fill_cfg,
            ts_ms=ts_ms,
            ticker=self.ticker,
            reason=intent.reason,
        )
        for side, qty, px, fee in legs:
            fill = Fill(
                ts_ms=ts_ms,
                ticker=self.ticker,
                side=side,
                quantity=qty,
                price=px,
                fee=fee,
                notional=qty * px,
                reason=intent.reason,
                is_paper=False,
            )
            self.account.apply_fill(fill)

    def _apply_historical_funding(self, ev: MarketEvent) -> None:
        rates = ev.payload.get("funding_rates") or []
        if not isinstance(rates, list):
            return
        for row in rates:
            if not isinstance(row, dict):
                continue
            ft = str(row.get("funding_time") or "")
            if ft and ft in self._seen_funding_times:
                continue
            if ft:
                self._seen_funding_times.add(ft)
            rate = to_decimal(row.get("funding_rate"))
            mark = to_decimal(row.get("mark_price")) or self._mid or Decimal("1")
            if rate is None:
                continue
            # Prefer funding_time as ts when parseable.
            ts = ev.ts_ms
            if ft:
                try:
                    text = ft.replace("Z", "+00:00")
                    ts = int(datetime.fromisoformat(text).timestamp() * 1000)
                except ValueError:
                    pass
            self.account.apply_funding(ts_ms=ts, funding_rate=rate, mark_price=mark)


def run_backtest_from_data_dir(
    data_dir: str | Path,
    *,
    strategy: Strategy,
    ticker: str,
    start: str | None = None,
    end: str | None = None,
    starting_cash: Decimal | str = "1000",
    fill_cfg: FillModelConfig | None = None,
    risk_cfg: RiskConfig | None = None,
) -> BacktestReport:
    """Load JSONL from a recorder data dir (or fixture tree) and run a backtest."""
    start_ms = _parse_bound_ms(start, end_of_day=False)
    end_ms = _parse_bound_ms(end, end_of_day=True)
    records = iter_records(
        data_dir,
        tickers=[ticker],
        record_types=_REPLAY_TYPES,
        sort=True,
    )
    # Also include unscoped session files.
    session_recs = list(
        iter_records(data_dir, record_types=["session"], sort=True)
    )
    all_recs = list(records) + session_recs
    events = records_to_events(
        all_recs,
        ticker=ticker,
        start_ts_ms=start_ms,
        end_ts_ms=end_ms,
    )
    engine = BacktestEngine(
        ticker=ticker,
        strategy=strategy,
        starting_cash=starting_cash,
        fill_cfg=fill_cfg,
        risk_cfg=risk_cfg,
    )
    return engine.run(events)


def _parse_bound_ms(value: str | None, *, end_of_day: bool) -> int | None:
    if value is None or value == "":
        return None
    text = value.strip()
    # Unix seconds or ms.
    if text.isdigit():
        n = int(text)
        return n if n > 10_000_000_000 else n * 1000
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if end_of_day and len(value) <= 10:
            dt = dt.replace(hour=23, minute=59, second=59, microsecond=999000)
        return int(dt.timestamp() * 1000)
    except ValueError as exc:
        raise ValueError(f"invalid start/end timestamp: {value!r}") from exc
