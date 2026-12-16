"""
Funding accrual aligned with Kalshi Help Center + live estimate/historical fields.

Product rules (energy-strategy-ideas.md §0.2):
  - Positive rate → longs pay shorts; negative → shorts pay longs
  - Payment ≈ |qty| × funding_mark × |rate| with per-contract truncation to $0.0001
    before × qty (Help Center)
  - Equivalent signed form: cash_delta = -sign(position) × |pos| × trunc(|rate×mark|)
    i.e. cash_delta = -position × trunc_unit(rate × mark) when mark>0

Unknowns (VERIFY LIVE — documented in report):
  - Whether estimate ``mark_price`` equals the funding mark used for payment
  - Exact truncation timing vs rate×mark vs dollar premium path when
    ``funding_limit_unit=dollar``
  - Behavior when funding mark ≤ 0 (HH): Help Center says positive mark needed
    to convert dollar caps to rate — we force payment 0 and record a note
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from typing import Any

from margin.decimal_util import to_decimal

_ZERO = Decimal("0")
_PER_CONTRACT_TRUNC = Decimal("0.0001")  # Help Center truncation quantum


@dataclass(frozen=True)
class FundingAccrual:
    cash_delta: Decimal
    rate: Decimal
    mark: Decimal
    position: Decimal
    truncated_per_contract: Decimal
    skipped_reason: str | None = None


def truncate_per_contract_payment(raw: Decimal) -> Decimal:
    """Truncate absolute per-contract dollar payment down to $0.0001 quantum."""
    if raw == _ZERO:
        return _ZERO
    sign = Decimal("1") if raw > 0 else Decimal("-1")
    units = (abs(raw) / _PER_CONTRACT_TRUNC).to_integral_value(rounding=ROUND_DOWN)
    return sign * units * _PER_CONTRACT_TRUNC


def accrue_funding(
    *,
    position: Decimal,
    funding_rate: Decimal,
    mark_price: Decimal,
) -> FundingAccrual:
    """
    Compute signed cash delta for a funding event.

    Uses historical/estimate fields as fractional rates of mark (live probe shape).
    """
    if position == _ZERO:
        return FundingAccrual(
            cash_delta=_ZERO,
            rate=funding_rate,
            mark=mark_price,
            position=position,
            truncated_per_contract=_ZERO,
            skipped_reason="flat",
        )
    if mark_price <= _ZERO:
        return FundingAccrual(
            cash_delta=_ZERO,
            rate=funding_rate,
            mark=mark_price,
            position=position,
            truncated_per_contract=_ZERO,
            skipped_reason="mark_non_positive (HH/edge case — payment forced 0)",
        )

    # Per-contract dollar transfer before qty: rate × mark (signed; + ⇒ long pays).
    per = funding_rate * mark_price
    truncated = truncate_per_contract_payment(per)
    # cash_delta = -position × truncated_per_contract
    cash_delta = -(position * truncated)
    return FundingAccrual(
        cash_delta=cash_delta,
        rate=funding_rate,
        mark=mark_price,
        position=position,
        truncated_per_contract=truncated,
        skipped_reason=None,
    )


def parse_historical_rate_row(row: dict[str, Any]) -> tuple[Decimal, Decimal] | None:
    """Extract (rate, mark) from a funding_rates[] historical row."""
    rate = to_decimal(row.get("funding_rate"))
    mark = to_decimal(row.get("mark_price"))
    if rate is None:
        return None
    if mark is None:
        mark = Decimal("0")
    return rate, mark


def parse_estimate_fields(payload: dict[str, Any]) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    """Return (funding_rate, mark_price, premium_index) from estimate payload."""
    return (
        to_decimal(payload.get("funding_rate")),
        to_decimal(payload.get("mark_price")),
        to_decimal(payload.get("premium_index")),
    )


FUNDING_ASSUMPTIONS = (
    "Rate from GET /margin/funding_rates/historical|estimate is treated as a fraction of mark.",
    "Signed cash_delta = -position × trunc_0.0001(rate × mark); positive rate ⇒ longs pay.",
    "When mark ≤ 0, payment is forced to 0 (Help Center: positive funding mark needed for $-cap→rate).",
    "VERIFY LIVE: estimate mark_price vs payment funding mark; dollar-unit cap path vs rate path.",
)
