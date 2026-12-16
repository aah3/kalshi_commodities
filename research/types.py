"""Shared types for backtest / paper research (no live order paths)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

RecordType = str
Side = Literal["buy", "sell", "flat"]
Aggressiveness = Literal["taker", "maker"]


@dataclass(frozen=True)
class MarketEvent:
    """Normalized recorder event for the engine."""

    record_type: str
    ts_ms: int
    ticker: str | None
    payload: dict[str, Any]
    source_ts_ms: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class StrategyIntent:
    """Desired target position in signed API contracts (0 = flat)."""

    target_position: Decimal
    reason: str
    reduce_only: bool = False
    # Prefer maker (passive) when True — paper/backtest may still simulate taker
    # fills unless fill model is set to maker.
    prefer_maker: bool = False


@dataclass(frozen=True)
class MultiLegIntent:
    """Desired per-ticker targets for multi-leg research strategies (never live orders)."""

    targets: dict[str, Decimal]  # ticker → signed API contracts
    reason: str
    reduce_only: bool = False
    prefer_maker: bool = False

    def for_ticker(self, ticker: str) -> StrategyIntent:
        return StrategyIntent(
            target_position=self.targets.get(ticker, Decimal("0")),
            reason=self.reason,
            reduce_only=self.reduce_only,
            prefer_maker=self.prefer_maker,
        )


@dataclass
class Fill:
    ts_ms: int
    ticker: str
    side: str  # "buy"|"sell"
    quantity: Decimal
    price: Decimal
    fee: Decimal
    notional: Decimal
    reason: str
    is_paper: bool = False
    aggressiveness: Aggressiveness = "taker"
    fee_source: str = "scm_default"


@dataclass
class FundingPayment:
    ts_ms: int
    ticker: str
    position: Decimal
    funding_rate: Decimal
    mark_price: Decimal
    payment: Decimal  # cash delta (negative = paid)
    truncated_per_contract: Decimal | None = None
    note: str | None = None


@dataclass
class EquityPoint:
    ts_ms: int
    equity: Decimal
    cash: Decimal
    position: Decimal
    mark: Decimal | None


@dataclass
class LegReport:
    """Per-leg summary inside a multi-ticker portfolio backtest."""

    ticker: str
    position: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    funding_net: Decimal
    fees: Decimal
    trade_count: int
    min_liquidation_buffer_pct: Decimal | None
    mark: Decimal | None = None


@dataclass
class BacktestReport:
    strategy: str
    ticker: str
    start_ts_ms: int | None
    end_ts_ms: int | None
    starting_cash: Decimal
    ending_cash: Decimal
    ending_equity: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    funding_paid: Decimal
    funding_received: Decimal
    funding_net: Decimal
    fees: Decimal
    trade_count: int
    max_drawdown: Decimal
    min_liquidation_buffer_pct: Decimal | None
    sharpe: Decimal | None = None
    fee_source: str | None = None
    risk_source: str | None = None
    fills: list[Fill] = field(default_factory=list)
    funding_events: list[FundingPayment] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    equity_curve: list[EquityPoint] = field(default_factory=list)
    # Multi-leg portfolio extras (single-ticker reports leave these empty).
    tickers: tuple[str, ...] = ()
    leg_reports: list[LegReport] = field(default_factory=list)


@dataclass(frozen=True)
class FillModelConfig:
    """Fill assumptions; fee rates usually come from FeeSchedule resolution."""

    taker_fee_rate: Decimal = Decimal("0.000080")
    maker_fee_rate: Decimal = Decimal("0.000040")
    extra_slippage_bps: Decimal = Decimal("0")
    default_half_spread: Decimal = Decimal("0.0001")
    # Default research path crosses the book → taker. Set use_maker True only when
    # simulating passive fills (not walk-the-book).
    use_maker: bool = False
    fee_source: str = "scm_default"


@dataclass(frozen=True)
class RiskConfig:
    initial_margin_multiplier: Decimal = Decimal("1.3")
    queue_margin_ratio_threshold: Decimal = Decimal("0.91")
    liquidation_margin_ratio_threshold: Decimal = Decimal("1")
    max_margin_usage: Decimal = Decimal("0.50")
    min_liquidation_buffer_pct: Decimal = Decimal("5")
    im_rate: Decimal = Decimal("0.2")
    leverage_estimate: Decimal | None = None


@dataclass(frozen=True)
class SpreadRiskConfig:
    """Portfolio risk gates for two-leg research (IM offsets unverified live)."""

    max_notional_per_leg: Decimal = Decimal("50")
    max_notional_total: Decimal = Decimal("100")
    max_leg_imbalance_notional: Decimal = Decimal("10")
    min_liquidation_buffer_pct: Decimal = Decimal("5")
    max_margin_usage: Decimal = Decimal("0.50")
    # Documented: research sums per-leg IM; does NOT assume exchange two-leg offsets.
    assume_im_offsets: bool = False
