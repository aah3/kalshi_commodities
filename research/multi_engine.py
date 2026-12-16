"""
Multi-ticker backtest engine for two-leg research strategies.

Replays events for several tickers in time order; fills each leg independently
with the hardened fill/fee/margin model. Never sends live orders.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

from margin.decimal_util import to_decimal
from recording.reader import iter_records
from research.account import parse_mark_from_market_payload
from research.engine import _REPLAY_TYPES, _event_ts_ms, _parse_bound_ms, records_to_events
from research.fees import FeeSchedule, resolve_fee_schedule
from research.fill_model import mid_from_book, simulate_fill_to_target
from research.funding import parse_historical_rate_row, parse_estimate_fields
from research.margin_model import (
    default_risk_parameters,
    load_risk_parameters_from_data_dir,
    risk_config_from_snapshot,
)
from research.metrics import sharpe_from_equity_curve
from research.portfolio import PortfolioAccount
from research.strategies.brent_wti_spread import BrentWtiSpreadStrategy, PortfolioStrategyContext
from research.strategies.overlays import session_open_at_ms
from research.types import (
    BacktestReport,
    Fill,
    FillModelConfig,
    MarketEvent,
    MultiLegIntent,
    RiskConfig,
    SpreadRiskConfig,
)

_ZERO = Decimal("0")


class MultiTickerBacktestEngine:
    """Event-driven multi-leg backtest (research only)."""

    def __init__(
        self,
        *,
        tickers: tuple[str, ...],
        strategy: BrentWtiSpreadStrategy,
        starting_cash: Decimal | str = "1000",
        fill_cfg: FillModelConfig | None = None,
        risk_cfg: RiskConfig | None = None,
        spread_risk: SpreadRiskConfig | None = None,
        fee_schedule: FeeSchedule | None = None,
        risk_source: str | None = None,
    ) -> None:
        self.tickers = tickers
        self.strategy = strategy
        self.fee_schedule = fee_schedule or resolve_fee_schedule()
        base_fill = fill_cfg or FillModelConfig()
        self.fill_cfg = FillModelConfig(
            taker_fee_rate=self.fee_schedule.taker_fee_rate,
            maker_fee_rate=self.fee_schedule.maker_fee_rate,
            extra_slippage_bps=base_fill.extra_slippage_bps,
            default_half_spread=base_fill.default_half_spread,
            use_maker=base_fill.use_maker,
            fee_source=self.fee_schedule.source,
        )
        self.risk_source = risk_source or "scm_default_probe"
        self.portfolio = PortfolioAccount(
            starting_cash=Decimal(str(starting_cash)),
            tickers=tickers,
            risk=risk_cfg or RiskConfig(),
            spread_risk=spread_risk or SpreadRiskConfig(),
        )
        self._books: dict[str, dict[str, Any] | None] = {t: None for t in tickers}
        self._mids: dict[str, Decimal | None] = {t: None for t in tickers}
        self._best_bid: dict[str, Decimal | None] = {t: None for t in tickers}
        self._best_ask: dict[str, Decimal | None] = {t: None for t in tickers}
        self._funding_rate: dict[str, Decimal | None] = {t: None for t in tickers}
        self._halt: dict[str, list] = {t: [] for t in tickers}
        self._seen_funding: dict[str, set[str]] = {t: set() for t in tickers}
        self._missing_leg_notes: set[str] = set()

    def run(self, events: Iterable[MarketEvent]) -> BacktestReport:
        event_list = list(events)
        start_ms = event_list[0].ts_ms if event_list else None
        end_ms = event_list[-1].ts_ms if event_list else None
        notes: list[str] = [
            f"fee_source={self.fee_schedule.source}: {self.fee_schedule.detail}",
            f"risk_source={self.risk_source}",
            "two-leg IM offsets unverified — research uses gross per-leg IM",
        ]
        if not event_list:
            notes.append("no events to replay (sparse/empty dataset)")

        for ev in event_list:
            self._ingest(ev)
            if ev.record_type == "funding_historical" and ev.ticker:
                self._apply_historical_funding(ev)
            ctx = self._context(ev)
            intent = self.strategy.on_portfolio_event(ev, ctx)
            if intent is not None:
                self._apply_multileg(intent, ev.ts_ms)
            self.portfolio.record_equity(ev.ts_ms)

        # Graceful note if one ticker never appeared.
        for t in self.tickers:
            if self._mids[t] is None:
                msg = f"missing mark data for {t} — entries requiring both legs skipped"
                if msg not in self._missing_leg_notes:
                    self._missing_leg_notes.add(msg)
                    notes.append(msg)

        sharpe = sharpe_from_equity_curve(self.portfolio.equity_curve)
        label = "+".join(self.tickers)
        return BacktestReport(
            strategy=getattr(self.strategy, "name", "multi"),
            ticker=label,
            start_ts_ms=start_ms,
            end_ts_ms=end_ms,
            starting_cash=self.portfolio.starting_cash,
            ending_cash=self.portfolio.cash,
            ending_equity=self.portfolio.equity,
            realized_pnl=self.portfolio.realized_pnl,
            unrealized_pnl=self.portfolio.unrealized_pnl,
            funding_paid=self.portfolio.funding_paid,
            funding_received=self.portfolio.funding_received,
            funding_net=self.portfolio.funding_net,
            fees=self.portfolio.fees_paid,
            trade_count=len(self.portfolio.fills),
            max_drawdown=self.portfolio.max_drawdown,
            min_liquidation_buffer_pct=self.portfolio.min_liq_buffer_pct,
            sharpe=sharpe,
            fee_source=self.fee_schedule.source,
            risk_source=self.risk_source,
            fills=list(self.portfolio.fills),
            funding_events=list(self.portfolio.funding_events),
            notes=notes + list(self.portfolio.notes),
            equity_curve=list(self.portfolio.equity_curve),
            tickers=self.tickers,
            leg_reports=self.portfolio.leg_reports(),
        )

    def _ingest(self, ev: MarketEvent) -> None:
        t = ev.ticker
        if t is None or t not in self._mids:
            if ev.record_type in ("session", "fee_tiers", "risk_parameters"):
                if ev.record_type == "risk_parameters":
                    from research.margin_model import parse_risk_parameters_payload

                    snap = parse_risk_parameters_payload(ev.payload, ticker=self.tickers[0])
                    if snap is not None:
                        self.portfolio.risk = risk_config_from_snapshot(
                            snap, base=self.portfolio.risk
                        )
                        self.risk_source = snap.source
            return

        p = ev.payload
        if ev.record_type == "ws_book":
            self._books[t] = p
            self._best_bid[t] = to_decimal(p.get("best_bid"))
            self._best_ask[t] = to_decimal(p.get("best_ask"))
            mid = mid_from_book(p, fallback=self._mids[t])
            self._mids[t] = mid
            if mid is not None:
                self.portfolio.set_mark(t, mid)
        elif ev.record_type == "ws_ticker":
            bid = to_decimal(p.get("bid"))
            ask = to_decimal(p.get("ask"))
            self._best_bid[t] = bid or self._best_bid[t]
            self._best_ask[t] = ask or self._best_ask[t]
            if bid is not None and ask is not None:
                mid = (bid + ask) / Decimal("2")
                self._mids[t] = mid
                self.portfolio.set_mark(t, mid)
        elif ev.record_type == "trade":
            px = to_decimal(p.get("price"))
            if px is not None:
                self._mids[t] = px
                self.portfolio.set_mark(t, px)
        elif ev.record_type == "market_snapshot":
            mark, liq = parse_mark_from_market_payload(p)
            if mark is not None:
                self._mids[t] = mark
                self.portfolio.set_mark(t, mark, liquidation_mark=liq)
            market = p.get("market") if isinstance(p.get("market"), dict) else p
            if isinstance(market, dict):
                halt = market.get("halt_sources")
                self._halt[t] = list(halt) if isinstance(halt, list) else []
        elif ev.record_type == "funding_estimate":
            rate, mark, _prem = parse_estimate_fields(p)
            self._funding_rate[t] = rate
            if mark is not None:
                self._mids[t] = mark
                self.portfolio.set_mark(t, mark)

    def _context(self, ev: MarketEvent) -> PortfolioStrategyContext:
        brent = self.strategy.config.brent_ticker
        wti = self.strategy.config.wti_ticker
        return PortfolioStrategyContext(
            cash=self.portfolio.cash,
            equity=self.portfolio.equity,
            positions={t: self.portfolio.position(t) for t in self.tickers},
            marks=dict(self._mids),
            best_bids=dict(self._best_bid),
            best_asks=dict(self._best_ask),
            session_open=session_open_at_ms(ev.ts_ms) if ev.ts_ms else True,
            ts_ms=ev.ts_ms,
            tickers=self.tickers,
            funding_rates=dict(self._funding_rate),
            halt_sources=dict(self._halt),
            mid_brent=self._mids.get(brent),
            mid_wti=self._mids.get(wti),
        )

    def _apply_multileg(self, intent: MultiLegIntent, ts_ms: int) -> None:
        ok, detail = self.portfolio.risk_ok_for_targets(intent.targets, self._mids)
        if not ok:
            self.portfolio.notes.append(f"ts={ts_ms} blocked: {detail}")
            if any(v != _ZERO for v in intent.targets.values()):
                return

        for ticker, target in intent.targets.items():
            if ticker not in self.tickers:
                continue
            mid = self._mids.get(ticker)
            book = self._books.get(ticker)
            if mid is None and book is None:
                self.portfolio.notes.append(
                    f"ts={ts_ms} skip fill {ticker}: missing book/mark (one-leg gap)"
                )
                continue
            legs = simulate_fill_to_target(
                current_position=self.portfolio.position(ticker),
                target_position=target,
                book_payload=book,
                mid=mid,
                cfg=self.fill_cfg,
                ts_ms=ts_ms,
                ticker=ticker,
                reason=intent.reason,
                prefer_maker=intent.prefer_maker,
            )
            for side, qty, px, fee, aggr in legs:
                fill = Fill(
                    ts_ms=ts_ms,
                    ticker=ticker,
                    side=side,
                    quantity=qty,
                    price=px,
                    fee=fee,
                    notional=qty * abs(px),
                    reason=intent.reason,
                    is_paper=False,
                    aggressiveness=aggr,
                    fee_source=self.fill_cfg.fee_source,
                )
                self.portfolio.apply_fill(fill)

    def _apply_historical_funding(self, ev: MarketEvent) -> None:
        assert ev.ticker is not None
        t = ev.ticker
        rates = ev.payload.get("funding_rates") or []
        if not isinstance(rates, list):
            return
        for row in rates:
            if not isinstance(row, dict):
                continue
            ft = str(row.get("funding_time") or "")
            if ft and ft in self._seen_funding[t]:
                continue
            if ft:
                self._seen_funding[t].add(ft)
            parsed = parse_historical_rate_row(row)
            if parsed is None:
                continue
            rate, mark = parsed
            if mark <= 0 and self._mids.get(t) and self._mids[t] > 0:  # type: ignore[operator]
                mark = self._mids[t]  # type: ignore[assignment]
            ts = ev.ts_ms
            if ft:
                try:
                    text = ft.replace("Z", "+00:00")
                    ts = int(datetime.fromisoformat(text).timestamp() * 1000)
                except ValueError:
                    pass
            self.portfolio.apply_funding(
                ticker=t, ts_ms=ts, funding_rate=rate, mark_price=mark
            )


def run_multi_backtest_from_data_dir(
    data_dir: str | Path,
    *,
    strategy: BrentWtiSpreadStrategy,
    tickers: tuple[str, ...] | None = None,
    start: str | None = None,
    end: str | None = None,
    starting_cash: Decimal | str = "1000",
    fill_cfg: FillModelConfig | None = None,
    risk_cfg: RiskConfig | None = None,
    spread_risk: SpreadRiskConfig | None = None,
    fee_schedule: FeeSchedule | None = None,
) -> BacktestReport:
    """Load JSONL for both legs and run a multi-ticker backtest."""
    ticks = tickers or strategy.tickers
    start_ms = _parse_bound_ms(start, end_of_day=False)
    end_ms = _parse_bound_ms(end, end_of_day=True)

    fees = fee_schedule or resolve_fee_schedule(data_dir=data_dir)
    snap = load_risk_parameters_from_data_dir(data_dir, ticker=ticks[0])
    if snap is None:
        snap = default_risk_parameters(ticks[0])
        risk_source = snap.source
    else:
        risk_source = snap.source
    risk = risk_config_from_snapshot(snap, base=risk_cfg)

    records: list[dict[str, Any]] = []
    for t in ticks:
        records.extend(
            iter_records(
                data_dir,
                tickers=[t],
                record_types=_REPLAY_TYPES,
                sort=False,
            )
        )
    extras = list(
        iter_records(
            data_dir,
            record_types=["session", "fee_tiers", "risk_parameters"],
            sort=False,
        )
    )
    events = records_to_events(
        records + extras,
        ticker=None,  # keep all tickers; filter below
        start_ts_ms=start_ms,
        end_ts_ms=end_ms,
    )
    # Keep events for our tickers + session/fee/risk.
    tick_set = set(ticks)
    filtered = [
        e
        for e in events
        if e.ticker in tick_set or e.record_type in ("session", "fee_tiers", "risk_parameters")
    ]
    filtered.sort(key=lambda e: (e.ts_ms, e.record_type, e.ticker or ""))

    engine = MultiTickerBacktestEngine(
        tickers=ticks,
        strategy=strategy,
        starting_cash=starting_cash,
        fill_cfg=fill_cfg,
        risk_cfg=risk,
        spread_risk=spread_risk,
        fee_schedule=fees,
        risk_source=risk_source,
    )
    return engine.run(filtered)
