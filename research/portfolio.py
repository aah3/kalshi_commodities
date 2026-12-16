"""
Multi-leg simulated portfolio for research (shared cash, per-leg positions).

Never sends orders. Two-leg IM is summed gross — offsets unverified live.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from research.account import SimAccount
from research.margin_model import estimate_initial_margin
from research.types import (
    EquityPoint,
    Fill,
    FundingPayment,
    LegReport,
    RiskConfig,
    SpreadRiskConfig,
)

_ZERO = Decimal("0")


@dataclass
class PortfolioAccount:
    """Shared cash + one SimAccount per ticker."""

    starting_cash: Decimal
    tickers: tuple[str, ...]
    risk: RiskConfig = field(default_factory=RiskConfig)
    spread_risk: SpreadRiskConfig = field(default_factory=SpreadRiskConfig)
    notes: list[str] = field(default_factory=list)
    legs: dict[str, SimAccount] = field(init=False)
    peak_equity: Decimal = field(init=False)
    max_drawdown: Decimal = field(default_factory=lambda: _ZERO)
    equity_curve: list[EquityPoint] = field(default_factory=list)
    _cash_owner: str = field(init=False)

    def __post_init__(self) -> None:
        if not self.tickers:
            raise ValueError("portfolio requires ≥1 ticker")
        self._cash_owner = self.tickers[0]
        self.legs = {
            t: SimAccount(starting_cash=_ZERO, ticker=t, risk=self.risk) for t in self.tickers
        }
        # Park starting cash on the first leg account.
        self.legs[self._cash_owner].cash = Decimal(self.starting_cash)
        self.legs[self._cash_owner].starting_cash = Decimal(self.starting_cash)
        self.peak_equity = Decimal(self.starting_cash)

    @property
    def cash(self) -> Decimal:
        return sum((leg.cash for leg in self.legs.values()), _ZERO)

    @property
    def unrealized_pnl(self) -> Decimal:
        return sum((leg.unrealized_pnl for leg in self.legs.values()), _ZERO)

    @property
    def realized_pnl(self) -> Decimal:
        return sum((leg.realized_pnl for leg in self.legs.values()), _ZERO)

    @property
    def equity(self) -> Decimal:
        return self.cash + self.unrealized_pnl

    @property
    def fees_paid(self) -> Decimal:
        return sum((leg.fees_paid for leg in self.legs.values()), _ZERO)

    @property
    def funding_paid(self) -> Decimal:
        return sum((leg.funding_paid for leg in self.legs.values()), _ZERO)

    @property
    def funding_received(self) -> Decimal:
        return sum((leg.funding_received for leg in self.legs.values()), _ZERO)

    @property
    def funding_net(self) -> Decimal:
        return self.funding_received - self.funding_paid

    @property
    def fills(self) -> list[Fill]:
        out: list[Fill] = []
        for leg in self.legs.values():
            out.extend(leg.fills)
        out.sort(key=lambda f: f.ts_ms)
        return out

    @property
    def funding_events(self) -> list[FundingPayment]:
        out: list[FundingPayment] = []
        for leg in self.legs.values():
            out.extend(leg.funding_events)
        out.sort(key=lambda e: e.ts_ms)
        return out

    @property
    def min_liq_buffer_pct(self) -> Decimal | None:
        vals = [leg.min_liq_buffer_pct for leg in self.legs.values() if leg.min_liq_buffer_pct is not None]
        return min(vals) if vals else None

    def position(self, ticker: str) -> Decimal:
        leg = self.legs.get(ticker)
        return leg.position if leg else _ZERO

    def set_mark(self, ticker: str, mark: Decimal | None, *, liquidation_mark: Decimal | None = None) -> None:
        leg = self.legs.get(ticker)
        if leg is None:
            return
        leg.set_mark(mark, liquidation_mark=liquidation_mark)
        self._update_drawdown()

    def apply_fill(self, fill: Fill) -> None:
        leg = self.legs.get(fill.ticker)
        if leg is None:
            self.notes.append(f"fill for unknown ticker {fill.ticker}")
            return
        # Route cash effects onto this leg; portfolio cash = sum of leg cash.
        leg.apply_fill(fill)
        self._update_drawdown()

    def apply_funding(
        self,
        *,
        ticker: str,
        ts_ms: int,
        funding_rate: Decimal,
        mark_price: Decimal,
    ) -> FundingPayment | None:
        leg = self.legs.get(ticker)
        if leg is None:
            return None
        ev = leg.apply_funding(ts_ms=ts_ms, funding_rate=funding_rate, mark_price=mark_price)
        self._update_drawdown()
        return ev

    def gross_notional(self) -> Decimal:
        total = _ZERO
        for leg in self.legs.values():
            if leg.mark is not None:
                total += abs(leg.position) * abs(leg.mark)
        return total

    def leg_notional(self, ticker: str) -> Decimal:
        leg = self.legs.get(ticker)
        if leg is None or leg.mark is None:
            return _ZERO
        return abs(leg.position) * abs(leg.mark)

    def notional_imbalance(self) -> Decimal:
        notionals = [self.leg_notional(t) for t in self.tickers]
        if len(notionals) < 2:
            return _ZERO
        return abs(notionals[0] - notionals[1])

    def estimate_gross_im(self) -> Decimal:
        """Sum per-leg IM — does NOT credit two-leg offsets (unverified)."""
        total = _ZERO
        for leg in self.legs.values():
            im, _ = estimate_initial_margin(
                contracts=leg.position,
                mark=leg.mark,
                risk=leg.risk,
            )
            total += im
        return total

    def risk_ok_for_targets(
        self,
        targets: dict[str, Decimal],
        marks: dict[str, Decimal | None],
    ) -> tuple[bool, str]:
        """Check spread risk gates before applying multi-leg targets."""
        sr = self.spread_risk
        # Per-leg / total notional at target.
        leg_notionals: dict[str, Decimal] = {}
        for t, qty in targets.items():
            m = marks.get(t)
            if m is None:
                continue
            n = abs(qty) * abs(m)
            leg_notionals[t] = n
            if n > sr.max_notional_per_leg:
                return False, f"{t} notional {n} > max_per_leg {sr.max_notional_per_leg}"
        total_n = sum(leg_notionals.values(), _ZERO)
        if total_n > sr.max_notional_total:
            return False, f"total notional {total_n} > max_total {sr.max_notional_total}"
        vals = list(leg_notionals.values())
        if len(vals) >= 2 and abs(vals[0] - vals[1]) > sr.max_leg_imbalance_notional:
            return False, f"leg imbalance {abs(vals[0] - vals[1])} > {sr.max_leg_imbalance_notional}"

        # Gross IM (no offsets).
        im_total = _ZERO
        for t, qty in targets.items():
            m = marks.get(t)
            if m is None:
                continue
            im, basis = estimate_initial_margin(contracts=qty, mark=m, risk=self.risk)
            im_total += im
        allowed = self.equity * sr.max_margin_usage
        if im_total > allowed and any(q != _ZERO for q in targets.values()):
            return False, (
                f"gross IM {im_total} exceeds {sr.max_margin_usage}× equity ({allowed}); "
                "two-leg IM offsets unverified — summed per-leg"
            )
        # Per-leg liq buffer vs current marks when already in a position.
        for t, leg in self.legs.items():
            if leg.min_liq_buffer_pct is not None and leg.min_liq_buffer_pct < sr.min_liquidation_buffer_pct:
                if targets.get(t, _ZERO) != _ZERO and abs(targets.get(t, _ZERO)) >= abs(leg.position):
                    return False, f"{t} liq buffer {leg.min_liq_buffer_pct}% < min {sr.min_liquidation_buffer_pct}"
        return True, "ok (gross IM, no offset credit)"

    def record_equity(self, ts_ms: int) -> None:
        # Aggregate mark: None for portfolio curve position field (use 0).
        self.equity_curve.append(
            EquityPoint(
                ts_ms=ts_ms,
                equity=self.equity,
                cash=self.cash,
                position=sum((abs(leg.position) for leg in self.legs.values()), _ZERO),
                mark=None,
            )
        )
        self._update_drawdown()

    def leg_reports(self) -> list[LegReport]:
        out: list[LegReport] = []
        for t in self.tickers:
            leg = self.legs[t]
            out.append(
                LegReport(
                    ticker=t,
                    position=leg.position,
                    realized_pnl=leg.realized_pnl,
                    unrealized_pnl=leg.unrealized_pnl,
                    funding_net=leg.funding_net,
                    fees=leg.fees_paid,
                    trade_count=len(leg.fills),
                    min_liquidation_buffer_pct=leg.min_liq_buffer_pct,
                    mark=leg.mark,
                )
            )
        return out

    def _update_drawdown(self) -> None:
        eq = self.equity
        if eq > self.peak_equity:
            self.peak_equity = eq
        dd = self.peak_equity - eq
        if dd > self.max_drawdown:
            self.max_drawdown = dd
