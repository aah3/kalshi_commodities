"""Walk-forward sleeve comparison versus flat and buy-and-hold."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from energy.research.backtest import BacktestResult, Bar, run_sleeve
from energy.research.costs import CostModel, D

_ZERO = Decimal("0")
SLEEVES = (
    "slow_momentum",
    "hourly_momentum",
    "curve_carry",
    "brent_wti_spread",
    "funding_carry",
)


def walk_forward(
    bars: list[Bar],
    *,
    costs: CostModel | None = None,
    hourly_bars: list[Bar] | None = None,
) -> dict[str, Any]:
    cfg = costs or CostModel()
    flat = run_sleeve("flat", bars, costs=cfg, friday_flatten=True)
    buy_hold = run_sleeve("buy_and_hold", bars, costs=cfg, friday_flatten=False)
    buy_hold_flat = run_sleeve("buy_and_hold", bars, costs=cfg, friday_flatten=True)
    results: dict[str, BacktestResult] = {
        "flat": flat,
        "buy_and_hold": buy_hold,
        "buy_and_hold_friday_flatten": buy_hold_flat,
    }
    for name in SLEEVES:
        source = hourly_bars if name == "hourly_momentum" and hourly_bars else bars
        results[name] = run_sleeve(name, source, costs=cfg, friday_flatten=True)

    scored = {name: _score(results[name], buy_hold_flat) for name in ("flat", "buy_and_hold", "buy_and_hold_friday_flatten", *SLEEVES)}
    gate = _exit_gate(scored, results)
    return {
        "costs": cfg.to_dict(),
        "n_bars": len(bars),
        "start": bars[0].key if bars else None,
        "end": bars[-1].key if bars else None,
        "sleeves": scored,
        "weekend_gaps": {
            "buy_and_hold_worst": str(buy_hold.to_dict()["worst_weekend_gap"]),
            "buy_and_hold_count": len(buy_hold.weekend_gaps),
            "slow_momentum_count": len(results["slow_momentum"].weekend_gaps),
        },
        "exit_gate": gate,
        "stay_in_research": not gate["passed"],
    }


def _score(result: BacktestResult, baseline: BacktestResult) -> dict[str, Any]:
    quiet = _ZERO
    shock = _ZERO
    months: dict[str, Decimal] = defaultdict(lambda: _ZERO)
    for row in result.daily:
        pnl = D(row["day_pnl"])
        if row["shock"]:
            shock += pnl
        else:
            quiet += pnl
        months[row["key"][:7]] += pnl
    beat_months = 0
    base_months: dict[str, Decimal] = defaultdict(lambda: _ZERO)
    for row in baseline.daily:
        base_months[row["key"][:7]] += D(row["day_pnl"])
    for month, pnl in months.items():
        if pnl > base_months.get(month, _ZERO) and pnl > 0:
            beat_months += 1
    regimes_beaten = []
    base_quiet, base_shock = _regime_pnls(baseline)
    if quiet > 0 and quiet > base_quiet:
        regimes_beaten.append("quiet")
    if shock > 0 and shock > base_shock:
        regimes_beaten.append("shock")
    payload = result.to_dict()
    payload.pop("weekend_gaps", None)
    payload.update(
        {
            "quiet_pnl": str(quiet),
            "shock_pnl": str(shock),
            "months": {k: str(v) for k, v in sorted(months.items())},
            "months_beating_buy_and_hold": beat_months,
            "regimes_beaten": regimes_beaten,
            "beats_flat": result.net_pnl > 0,
            "beats_buy_and_hold_after_costs": result.net_pnl > baseline.net_pnl,
        }
    )
    return payload


def _regime_pnls(result: BacktestResult) -> tuple[Decimal, Decimal]:
    quiet = _ZERO
    shock = _ZERO
    for row in result.daily:
        pnl = D(row["day_pnl"])
        if row["shock"]:
            shock += pnl
        else:
            quiet += pnl
    return quiet, shock


def _exit_gate(scored: dict[str, Any], results: dict[str, BacktestResult]) -> dict[str, Any]:
    winners = []
    for name in SLEEVES:
        row = scored[name]
        if (
            row["beats_flat"]
            and row["beats_buy_and_hold_after_costs"]
            and len(row["regimes_beaten"]) >= 2
        ):
            winners.append(name)
    if winners:
        return {
            "passed": True,
            "winners": winners,
            "reason": "At least one sleeve beat flat and Friday-flattened buy-and-hold after costs in both quiet and shock regimes.",
        }
    return {
        "passed": False,
        "winners": [],
        "reason": "No sleeve beat the costed baselines in more than one regime. Stay in research.",
        "best_net": max((results[name].net_pnl for name in SLEEVES), default=_ZERO).__str__(),
    }
