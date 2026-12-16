"""Format backtest / paper reports for CLI."""

from __future__ import annotations

from margin.decimal_util import fmt_decimal
from research.types import BacktestReport


def format_backtest_report(report: BacktestReport) -> str:
    lines = [
        f"strategy={report.strategy}  ticker={report.ticker}",
        f"window_ms=[{report.start_ts_ms}, {report.end_ts_ms}]",
        f"starting_cash={fmt_decimal(report.starting_cash)}",
        f"ending_cash={fmt_decimal(report.ending_cash)}  ending_equity={fmt_decimal(report.ending_equity)}",
        f"realized_pnl={fmt_decimal(report.realized_pnl)}  unrealized_pnl={fmt_decimal(report.unrealized_pnl)}",
        f"funding_paid={fmt_decimal(report.funding_paid)}  funding_received={fmt_decimal(report.funding_received)}  "
        f"funding_net={fmt_decimal(report.funding_net)}",
        f"fees={fmt_decimal(report.fees)}  trade_count={report.trade_count}",
        f"max_drawdown={fmt_decimal(report.max_drawdown)}",
        f"min_liquidation_buffer_pct={fmt_decimal(report.min_liquidation_buffer_pct)}",
        f"sharpe={fmt_decimal(report.sharpe)}",
        f"fee_source={report.fee_source}  risk_source={report.risk_source}",
    ]
    if report.leg_reports:
        lines.append("legs:")
        for leg in report.leg_reports:
            lines.append(
                f"  {leg.ticker}: pos={fmt_decimal(leg.position)} mark={fmt_decimal(leg.mark)} "
                f"rpnl={fmt_decimal(leg.realized_pnl)} upnl={fmt_decimal(leg.unrealized_pnl)} "
                f"funding_net={fmt_decimal(leg.funding_net)} fees={fmt_decimal(leg.fees)} "
                f"trades={leg.trade_count} minLiq%={fmt_decimal(leg.min_liquidation_buffer_pct)}"
            )
    if report.notes:
        lines.append("notes:")
        for n in report.notes:
            lines.append(f"  - {n}")
    if report.fills:
        lines.append(f"fills ({len(report.fills)}):")
        for f in report.fills[:20]:
            lines.append(
                f"  {f.ts_ms} {f.ticker} {f.side} qty={fmt_decimal(f.quantity)} @ {fmt_decimal(f.price)} "
                f"fee={fmt_decimal(f.fee)} [{f.aggressiveness}] ({f.reason})"
            )
        if len(report.fills) > 20:
            lines.append(f"  … {len(report.fills) - 20} more")
    return "\n".join(lines)


def compare_reports(reports: list[BacktestReport]) -> str:
    """Side-by-side summary for strategy vs baselines."""
    if not reports:
        return "(no reports)"
    header = (
        f"{'strategy':<16} {'equity':>12} {'funding_net':>12} {'fees':>10} "
        f"{'trades':>7} {'maxDD':>10} {'minLiq%':>10} {'sharpe':>8}"
    )
    rows = [header, "-" * len(header)]
    for r in reports:
        rows.append(
            f"{r.strategy:<16} {fmt_decimal(r.ending_equity):>12} "
            f"{fmt_decimal(r.funding_net):>12} {fmt_decimal(r.fees):>10} "
            f"{r.trade_count:>7} {fmt_decimal(r.max_drawdown):>10} "
            f"{fmt_decimal(r.min_liquidation_buffer_pct):>10} {fmt_decimal(r.sharpe):>8}"
        )
    return "\n".join(rows)
