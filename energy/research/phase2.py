"""Phase 2 costed strategy study. Never sends orders."""

from __future__ import annotations

from typing import Any

from energy.research.backtest import bars_from_rows
from energy.research.walkforward import walk_forward


def run_phase2_study(
    *,
    brent_rows: list[dict[str, Any]],
    wti_rows: list[dict[str, Any]],
    curve_rows: list[dict[str, Any]] | None = None,
    funding_rows: list[dict[str, Any]] | None = None,
    hourly_brent_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    wti_dates = {str(row.get("date") or "")[:10] for row in wti_rows}
    aligned_brent = [row for row in brent_rows if str(row.get("date") or "")[:10] in wti_dates]
    bars = bars_from_rows(
        aligned_brent or brent_rows,
        wti_rows,
        curve_rows=curve_rows,
        funding_rows=funding_rows,
    )
    hourly_bars = None
    if hourly_brent_rows:
        hourly_bars = bars_from_rows(hourly_brent_rows)
    report = walk_forward(bars, hourly_bars=hourly_bars)
    report["asof_note"] = (
        "Daily FRED spots; Kalshi taker fee 0.0080% plus 5 bp half-spread; "
        "Friday flatten on sleeves; buy-and-hold holds weekend gaps."
    )
    report["limitations"] = [
        "Curve carry stays flat: EIA NYMEX futures hist pages stop after 5 April 2024.",
        "Funding harvest uses recorded Kalshi funding when present; otherwise it stays flat.",
        "Hourly momentum needs recorder bars; daily FRED history cannot score it.",
        "A sleeve that only matches long-oil beta in a war year is not an edge.",
        "Slow momentum stays flat in a quiet week unless Brent-WTI is at least $8 wide.",
    ]
    return report
