"""
Validation harness for the hardened research engine.

Runs funding_carry vs flat / buy_and_hold on a data dir (prod recordings or
fixtures), asserts no crash on sparse/gappy/weekend sessions, and prints metrics.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from research.engine import run_backtest_from_data_dir
from research.funding import FUNDING_ASSUMPTIONS
from research.hedge import SPREAD_ASSUMPTIONS
from research.margin_model import MARGIN_ASSUMPTIONS
from research.multi_engine import run_multi_backtest_from_data_dir
from research.reports import compare_reports, format_backtest_report
from research.strategies import build_strategy
from research.strategies.overlays import session_open_at_ms
from research.types import BacktestReport


@dataclass
class ValidationResult:
    ok: bool
    data_dir: str
    reports: list[BacktestReport]
    checks: list[str]
    failures: list[str]


def run_research_validation(
    data_dir: str | Path,
    *,
    ticker: str = "KXWTIFUTURE",
    starting_cash: str = "1000",
) -> ValidationResult:
    root = Path(data_dir)
    checks: list[str] = []
    failures: list[str] = []
    reports: list[BacktestReport] = []

    if not root.exists():
        return ValidationResult(
            ok=False,
            data_dir=str(root),
            reports=[],
            checks=[],
            failures=[f"data dir missing: {root}"],
        )

    for name in ("funding_carry", "flat", "buy_and_hold"):
        try:
            strat = build_strategy(
                name,
                ticker=ticker,
                target_contracts=Decimal("10"),
                quantity="10",
            )
            report = run_backtest_from_data_dir(
                root,
                strategy=strat,
                ticker=ticker,
                starting_cash=starting_cash,
            )
            reports.append(report)
            checks.append(f"{name}: ok trades={report.trade_count} equity={report.ending_equity}")
        except Exception as exc:  # noqa: BLE001 — validation must catch engine crashes
            failures.append(f"{name} crashed: {exc}")

    # Brent–WTI multi-leg (requires both tickers in data dir / fixture).
    try:
        spread = build_strategy(
            "brent_wti_spread",
            base_notional_usd=Decimal("10"),
            hedge_ratio=Decimal("1.0"),
            lookback=5,
            z_enter=Decimal("0.5"),
            z_exit=Decimal("0.1"),
        )
        spread_report = run_multi_backtest_from_data_dir(
            root,
            strategy=spread,  # type: ignore[arg-type]
            starting_cash=starting_cash,
        )
        reports.append(spread_report)
        checks.append(
            f"brent_wti_spread: ok trades={spread_report.trade_count} "
            f"equity={spread_report.ending_equity} legs={len(spread_report.leg_reports)}"
        )
    except Exception as exc:  # noqa: BLE001
        failures.append(f"brent_wti_spread crashed: {exc}")

    # Single-commodity price z-score (mean-reversion and momentum). Own ticker only.
    for mode_kwargs, label in (
        ({}, "commodity_zscore"),
        ({"mode": "momentum", "take_profit": Decimal("0.02"), "stop_loss": Decimal("0.01")}, "commodity_zscore_momentum"),
    ):
        try:
            zstrat = build_strategy(
                "commodity_zscore",
                ticker=ticker,
                target_contracts=Decimal("5"),
                lookback=5,
                z_enter=Decimal("0.5"),
                z_exit=Decimal("0.1"),
                **mode_kwargs,
            )
            zreport = run_backtest_from_data_dir(
                root,
                strategy=zstrat,
                ticker=ticker,
                starting_cash=starting_cash,
            )
            reports.append(zreport)
            checks.append(
                f"{label}: ok trades={zreport.trade_count} equity={zreport.ending_equity}"
            )
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{label} crashed: {exc}")

    # Sparse / empty window must not crash.
    try:
        strat = build_strategy("flat")
        empty = run_backtest_from_data_dir(
            root,
            strategy=strat,
            ticker=ticker,
            start="2099-01-01",
            end="2099-01-02",
            starting_cash=starting_cash,
        )
        if empty.notes and any("no events" in n for n in empty.notes):
            checks.append("sparse empty window: tolerated")
        else:
            checks.append("sparse empty window: ran")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"sparse window crashed: {exc}")

    # Weekend gap helper sanity (Saturday closed).
    from datetime import datetime
    from zoneinfo import ZoneInfo

    ET = ZoneInfo("America/New_York")
    sat = int(datetime(2026, 12, 12, 12, 0, tzinfo=ET).timestamp() * 1000)
    if session_open_at_ms(sat):
        failures.append("weekend gap: Saturday unexpectedly open")
    else:
        checks.append("weekend gap: Saturday closed")

    checks.append("funding assumptions:")
    checks.extend(f"  - {a}" for a in FUNDING_ASSUMPTIONS)
    checks.append("margin assumptions:")
    checks.extend(f"  - {a}" for a in MARGIN_ASSUMPTIONS)
    checks.append("spread assumptions:")
    checks.extend(f"  - {a}" for a in SPREAD_ASSUMPTIONS)

    return ValidationResult(
        ok=not failures,
        data_dir=str(root),
        reports=reports,
        checks=checks,
        failures=failures,
    )


def format_validation(result: ValidationResult) -> str:
    lines = [
        f"validate-research data_dir={result.data_dir} ok={result.ok}",
        "",
    ]
    if result.reports:
        for r in result.reports:
            lines.append(format_backtest_report(r))
            lines.append("")
        lines.append("comparison")
        lines.append(compare_reports(result.reports))
        lines.append("")
    lines.append("checks:")
    for c in result.checks:
        lines.append(f"  ✓ {c}" if not c.startswith("  -") else c)
    if result.failures:
        lines.append("failures:")
        for f in result.failures:
            lines.append(f"  ✗ {f}")
    return "\n".join(lines)
