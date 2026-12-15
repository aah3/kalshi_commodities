"""Shared types for backtest / paper research (no live order paths)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

RecordType = str
Side = Literal["buy", "sell", "flat"]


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


@dataclass
class Fill:
    ts_ms: int
    ticker: str
    side: str  # bid=buy, ask=sell from taker perspective: "buy"|"sell"
    quantity: Decimal
    price: Decimal
    fee: Decimal
    notional: Decimal
    reason: str
    is_paper: bool = False


@dataclass
class FundingPayment:
    ts_ms: int
    ticker: str
    position: Decimal
    funding_rate: Decimal
    mark_price: Decimal
    payment: Decimal  # cash delta (negative = paid)


@dataclass
class EquityPoint:
    ts_ms: int
    equity: Decimal
    cash: Decimal
    position: Decimal
    mark: Decimal | None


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
    funding_paid: Decimal  # absolute cash paid (positive number)
    funding_received: Decimal
    funding_net: Decimal
    fees: Decimal
    trade_count: int
    max_drawdown: Decimal
    min_liquidation_buffer_pct: Decimal | None
    fills: list[Fill] = field(default_factory=list)
    funding_events: list[FundingPayment] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    equity_curve: list[EquityPoint] = field(default_factory=list)


@dataclass(frozen=True)
class FillModelConfig:
    """Conservative fill assumptions (fee tiers unknown → parameters)."""

    taker_fee_rate: Decimal = Decimal("0.000080")  # 0.0080% of notional (tier-0 Energy SCM)
    maker_fee_rate: Decimal = Decimal("0.000040")
    extra_slippage_bps: Decimal = Decimal("0")  # added on top of walk-the-book
    default_half_spread: Decimal = Decimal("0.0001")  # when book missing
    use_maker: bool = False  # research default: conservative taker fills


@dataclass(frozen=True)
class RiskConfig:
    initial_margin_multiplier: Decimal = Decimal("1.3")
    queue_margin_ratio_threshold: Decimal = Decimal("0.91")
    # Operate at this fraction of maintenance capacity (doc suggests ≤0.5–0.6).
    max_margin_usage: Decimal = Decimal("0.50")
    min_liquidation_buffer_pct: Decimal = Decimal("5")  # % of mark
    im_rate: Decimal = Decimal("0.2")  # approx IM as fraction of notional (~1/5 leverage)
