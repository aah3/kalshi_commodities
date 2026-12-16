"""Backtest metrics: drawdown already on account; optional Sharpe from equity curve."""

from __future__ import annotations

from decimal import Decimal
from statistics import mean, pstdev

from research.types import EquityPoint

_ZERO = Decimal("0")


def sharpe_from_equity_curve(
    curve: list[EquityPoint],
    *,
    periods_per_year: Decimal = Decimal("365"),
) -> Decimal | None:
    """
    Simple Sharpe from successive equity returns.

    Uses population stdev; returns None if fewer than 3 points or zero variance.
    Not annualized to calendar trading sessions precisely — research indicator only.
    """
    if len(curve) < 3:
        return None
    rets: list[float] = []
    for a, b in zip(curve, curve[1:]):
        if a.equity == 0:
            continue
        rets.append(float((b.equity - a.equity) / abs(a.equity)))
    if len(rets) < 2:
        return None
    mu = mean(rets)
    sigma = pstdev(rets)
    if sigma == 0:
        return None
    # Scale by sqrt(n) as a crude annualization proxy when dense; else leave raw.
    scale = float(periods_per_year.sqrt()) if len(rets) > 10 else 1.0
    return Decimal(str(round((mu / sigma) * scale, 6)))
