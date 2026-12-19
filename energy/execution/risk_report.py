"""Weekly risk report from the paper book. Never sends orders."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from energy.execution.gates import cap_limits, research_block_reasons
from energy.paper.book import apply_briefing, empty_book
from energy.paper.briefing import build_briefing
from energy.paper.calibration import prices_from_rows
from energy.paper.replay import snapshot_for_date
from energy.research.costs import D

_ZERO = Decimal("0")


def replay_paper_history(
    *,
    brent_rows: list[dict[str, Any]],
    wti_rows: list[dict[str, Any]],
    inventory_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    brent = prices_from_rows(brent_rows)
    wti = prices_from_rows(wti_rows)
    dates = sorted(set(brent) & set(wti))
    inventories = sorted(
        inventory_rows or [],
        key=lambda row: str(row.get("period") or row.get("date") or ""),
    )
    book = empty_book()
    equity_path: list[dict[str, str]] = []
    prev_brent: Decimal | None = None
    prev_wti: Decimal | None = None
    friday_flat = True
    for date in dates:
        snap = snapshot_for_date(
            date,
            brent=brent,
            wti=wti,
            inventories=inventories,
            prev_brent=prev_brent,
            prev_wti=prev_wti,
        )
        briefing = build_briefing(snap, use_llm=False)
        book = apply_briefing(book, briefing)
        equity_path.append({"date": date, "equity": str(book.get("equity") or "0")})
        if _is_friday(date) and (
            D(book.get("position_brent") or 0) != 0 or D(book.get("position_wti") or 0) != 0
        ):
            friday_flat = False
        prev_brent = brent[date]
        prev_wti = wti[date]
    return {
        "dates": dates,
        "book": book,
        "equity_path": equity_path,
        "friday_flatten_held": friday_flat,
    }


def weekly_risk_report(
    *,
    brent_rows: list[dict[str, Any]],
    wti_rows: list[dict[str, Any]],
    inventory_rows: list[dict[str, Any]] | None = None,
    drill: dict[str, Any] | None = None,
    compare: dict[str, Any] | None = None,
) -> dict[str, Any]:
    replay = replay_paper_history(
        brent_rows=brent_rows,
        wti_rows=wti_rows,
        inventory_rows=inventory_rows,
    )
    dates = replay["dates"]
    book = replay["book"]
    equity_path = replay["equity_path"]
    max_dd = _max_drawdown([D(row["equity"]) for row in equity_path])
    week = equity_path[-5:] if equity_path else []
    week_pnl = _ZERO
    if len(week) >= 2:
        week_pnl = D(week[-1]["equity"]) - D(week[0]["equity"])
    elif week:
        week_pnl = D(week[-1]["equity"])
    return {
        "start": dates[0] if dates else None,
        "end": dates[-1] if dates else None,
        "n_days": len(dates),
        "week_start": week[0]["date"] if week else None,
        "week_end": week[-1]["date"] if week else None,
        "week_pnl": str(week_pnl.quantize(Decimal("0.01"))),
        "paper_equity": book.get("equity"),
        "fees": book.get("fees"),
        "shortfall": book.get("shortfall"),
        "max_drawdown": str(max_dd),
        "friday_flatten_held": replay["friday_flatten_held"],
        "position_brent": book.get("position_brent"),
        "position_wti": book.get("position_wti"),
        "caps": cap_limits(),
        "research_block": research_block_reasons(),
        "kill_drill_passed": None if drill is None else bool(drill.get("passed")),
        "paper_matches_model": None if compare is None else bool(compare.get("paper_matches_model")),
        "live_orders": False,
        "live_size_justified": False,
    }


def _max_drawdown(equity: list[Decimal]) -> Decimal:
    peak = _ZERO
    max_dd = _ZERO
    started = False
    for value in equity:
        if not started:
            peak = value
            started = True
            continue
        if value > peak:
            peak = value
        dd = value - peak
        if dd < max_dd:
            max_dd = dd
    return max_dd


def _is_friday(date: str) -> bool:
    try:
        return datetime.strptime(date[:10], "%Y-%m-%d").weekday() == 4
    except ValueError:
        return False
