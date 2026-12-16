"""Simulated margin account for backtest / paper (no exchange writes)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from margin.decimal_util import to_decimal
from research.funding import accrue_funding
from research.margin_model import (
    estimate_initial_margin,
    estimate_liquidation_price,
    liquidation_buffer_pct,
)
from research.types import EquityPoint, Fill, FundingPayment, RiskConfig

_ZERO = Decimal("0")


@dataclass
class SimAccount:
    """Cash + single-ticker position with MTM, funding, and Kalshi-aligned margin checks."""

    starting_cash: Decimal
    ticker: str
    risk: RiskConfig = field(default_factory=RiskConfig)
    cash: Decimal = field(init=False)
    position: Decimal = field(default_factory=lambda: _ZERO)
    entry_price: Decimal | None = None
    mark: Decimal | None = None
    liquidation_mark: Decimal | None = None
    leverage_estimate: Decimal | None = None
    realized_pnl: Decimal = field(default_factory=lambda: _ZERO)
    fees_paid: Decimal = field(default_factory=lambda: _ZERO)
    funding_paid: Decimal = field(default_factory=lambda: _ZERO)
    funding_received: Decimal = field(default_factory=lambda: _ZERO)
    fills: list[Fill] = field(default_factory=list)
    funding_events: list[FundingPayment] = field(default_factory=list)
    equity_curve: list[EquityPoint] = field(default_factory=list)
    peak_equity: Decimal = field(init=False)
    max_drawdown: Decimal = field(default_factory=lambda: _ZERO)
    min_liq_buffer_pct: Decimal | None = None
    notes: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.cash = Decimal(self.starting_cash)
        self.peak_equity = self.cash
        if self.risk.leverage_estimate is not None:
            self.leverage_estimate = self.risk.leverage_estimate

    @property
    def unrealized_pnl(self) -> Decimal:
        if self.position == _ZERO or self.mark is None or self.entry_price is None:
            return _ZERO
        return self.position * (self.mark - self.entry_price)

    @property
    def equity(self) -> Decimal:
        return self.cash + self.unrealized_pnl

    @property
    def funding_net(self) -> Decimal:
        return self.funding_received - self.funding_paid

    def set_mark(self, mark: Decimal | None, *, liquidation_mark: Decimal | None = None) -> None:
        if mark is not None:
            self.mark = mark
        if liquidation_mark is not None:
            self.liquidation_mark = liquidation_mark
        self._update_drawdown()
        self._update_liq_buffer()

    def apply_fill(self, fill: Fill) -> None:
        """Apply simulated fill: cash moves by notional ± fee; track realized on closes."""
        qty = abs(fill.quantity)
        if qty <= _ZERO:
            return
        px = fill.price
        signed = qty if fill.side == "buy" else -qty
        prev = self.position

        self.cash -= fill.fee
        self.fees_paid += fill.fee
        if fill.side == "buy":
            self.cash -= qty * px
        else:
            self.cash += qty * px

        if prev != _ZERO and self.entry_price is not None:
            closing = (prev > 0 and signed < 0) or (prev < 0 and signed > 0)
            if closing:
                closed = min(abs(prev), qty)
                if prev > 0:
                    self.realized_pnl += closed * (px - self.entry_price)
                else:
                    self.realized_pnl += closed * (self.entry_price - px)

        new_pos = prev + signed
        if new_pos == _ZERO:
            self.entry_price = None
        elif prev == _ZERO or (prev > 0) != (new_pos > 0):
            self.entry_price = px
        elif abs(new_pos) > abs(prev) and self.entry_price is not None:
            added = abs(new_pos) - abs(prev)
            self.entry_price = (self.entry_price * abs(prev) + px * added) / abs(new_pos)

        self.position = new_pos
        self.fills.append(fill)
        if self.mark is None:
            self.mark = px
        self._update_drawdown()
        self._update_liq_buffer()

    def apply_funding(
        self,
        *,
        ts_ms: int,
        funding_rate: Decimal,
        mark_price: Decimal,
    ) -> FundingPayment | None:
        """Accrue funding via research.funding (truncation + mark≤0 handling)."""
        accrual = accrue_funding(
            position=self.position,
            funding_rate=funding_rate,
            mark_price=mark_price,
        )
        if accrual.skipped_reason == "flat":
            return None
        if accrual.skipped_reason:
            self.notes.append(f"funding skipped: {accrual.skipped_reason}")
        payment = accrual.cash_delta
        self.cash += payment
        if payment < 0:
            self.funding_paid += abs(payment)
        elif payment > 0:
            self.funding_received += payment
        ev = FundingPayment(
            ts_ms=ts_ms,
            ticker=self.ticker,
            position=self.position,
            funding_rate=funding_rate,
            mark_price=mark_price,
            payment=payment,
            truncated_per_contract=accrual.truncated_per_contract,
            note=accrual.skipped_reason,
        )
        self.funding_events.append(ev)
        self._update_drawdown()
        return ev

    def margin_ok_for_target(self, target: Decimal, mark: Decimal | None = None) -> tuple[bool, str]:
        m = mark if mark is not None else self.mark
        if m is None:
            return True, "mark unknown — margin check skipped"
        # abs(mark) so HH ≤ 0 still sizes IM on magnitude.
        risk = self.risk
        if self.leverage_estimate is not None and risk.leverage_estimate is None:
            from research.types import RiskConfig as RC

            risk = RC(
                initial_margin_multiplier=risk.initial_margin_multiplier,
                queue_margin_ratio_threshold=risk.queue_margin_ratio_threshold,
                liquidation_margin_ratio_threshold=risk.liquidation_margin_ratio_threshold,
                max_margin_usage=risk.max_margin_usage,
                min_liquidation_buffer_pct=risk.min_liquidation_buffer_pct,
                im_rate=risk.im_rate,
                leverage_estimate=self.leverage_estimate,
            )
        im, basis = estimate_initial_margin(contracts=target, mark=m, risk=risk)
        allowed = self.equity * risk.max_margin_usage
        if im > allowed and target != _ZERO:
            return False, f"IM {im} via {basis} exceeds {risk.max_margin_usage}× equity ({allowed})"
        # Also require liq buffer if we already have a position moving away from flat.
        if self.position != _ZERO and m != _ZERO:
            liq = estimate_liquidation_price(
                position=target if target != _ZERO else self.position,
                mark=m,
                entry=self.entry_price,
                risk=risk,
                exchange_liq=self.liquidation_mark,
            )
            pct, ok, detail = liquidation_buffer_pct(
                position=target if target != _ZERO else self.position,
                mark=m,
                liquidation_price=liq,
                min_distance_pct=risk.min_liquidation_buffer_pct,
            )
            if target != _ZERO and pct is not None and not ok:
                return False, f"liq buffer {detail}"
        return True, f"ok ({basis})"

    def record_equity(self, ts_ms: int) -> None:
        self.equity_curve.append(
            EquityPoint(
                ts_ms=ts_ms,
                equity=self.equity,
                cash=self.cash,
                position=self.position,
                mark=self.mark,
            )
        )
        self._update_drawdown()

    def _update_drawdown(self) -> None:
        eq = self.equity
        if eq > self.peak_equity:
            self.peak_equity = eq
        dd = self.peak_equity - eq
        if dd > self.max_drawdown:
            self.max_drawdown = dd

    def _update_liq_buffer(self) -> None:
        if self.position == _ZERO or self.mark is None:
            return
        liq = estimate_liquidation_price(
            position=self.position,
            mark=self.mark,
            entry=self.entry_price,
            risk=self.risk,
            exchange_liq=self.liquidation_mark,
        )
        pct, _ok, detail = liquidation_buffer_pct(
            position=self.position,
            mark=self.mark,
            liquidation_price=liq,
            min_distance_pct=self.risk.min_liquidation_buffer_pct,
        )
        if pct is None:
            if "mark_zero" in detail and "mark_zero" not in " ".join(self.notes):
                self.notes.append(detail)
            return
        if self.min_liq_buffer_pct is None or pct < self.min_liq_buffer_pct:
            self.min_liq_buffer_pct = pct


def parse_mark_from_market_payload(payload: dict) -> tuple[Decimal | None, Decimal | None]:
    """Return (mark, liquidation_mark) from a market_snapshot payload."""
    market = payload.get("market") if isinstance(payload.get("market"), dict) else payload
    if not isinstance(market, dict):
        return None, None
    mark = None
    for key in ("settlement_mark_price", "reference_price", "liquidation_mark_price"):
        nested = market.get(key)
        if isinstance(nested, dict):
            mark = to_decimal(nested.get("price"))
            if mark is not None and key in ("settlement_mark_price", "reference_price"):
                break
    if mark is None:
        mark = to_decimal(market.get("price"))
    liq = None
    nested_liq = market.get("liquidation_mark_price")
    if isinstance(nested_liq, dict):
        liq = to_decimal(nested_liq.get("price"))
    return mark, liq
