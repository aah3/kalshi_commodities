"""Replay the routed paper book on daily history. Never sends orders."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from energy.data.snapshot import MarketSnapshot
from energy.paper.book import apply_briefing, empty_book
from energy.paper.briefing import build_briefing
from energy.paper.calibration import prices_from_rows, score_assessment, summarize_calibration
from energy.paper.review import review_from_score
from energy.research.costs import D


def replay_paper_book(
    *,
    brent_rows: list[dict[str, Any]],
    wti_rows: list[dict[str, Any]],
    inventory_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    brent = prices_from_rows(brent_rows)
    wti = prices_from_rows(wti_rows)
    dates = sorted(set(brent) & set(wti))
    inventories = sorted(inventory_rows or [], key=lambda row: str(row.get("period") or row.get("date") or ""))
    book = empty_book()
    briefings: list[dict[str, Any]] = []
    scores: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    prev_brent: Decimal | None = None
    prev_wti: Decimal | None = None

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
        briefings.append(
            {
                "date": date,
                "bias": briefing["assessment"]["bias"],
                "sleeve": briefing["route"]["sleeve"],
                "haircut": briefing["route"]["size_haircut"],
                "regime": briefing["regime"]["name"],
            }
        )
        score = score_assessment(date=date, bias=briefing["assessment"]["bias"], brent_by_date=brent)
        scores.append(score)
        review = review_from_score(score, briefing)
        if review:
            reviews.append(review)
        prev_brent = brent[date]
        prev_wti = wti[date]

    return {
        "n_days": len(dates),
        "start": dates[0] if dates else None,
        "end": dates[-1] if dates else None,
        "paper": {
            "equity": book.get("equity"),
            "cash": book.get("cash"),
            "fees": book.get("fees"),
            "shortfall": book.get("shortfall"),
            "position_brent": book.get("position_brent"),
            "position_wti": book.get("position_wti"),
            "fills": len(book.get("fills") or []),
            "live_orders": False,
        },
        "calibration": summarize_calibration(scores),
        "reviews": reviews,
        "briefings": briefings,
        "live_orders": False,
        "process_stable": bool(dates) and book.get("live_orders") is False,
        "assessment_scored": summarize_calibration(scores)["n_5d"] > 0,
    }


def snapshot_for_date(
    date: str,
    *,
    brent: dict[str, Decimal],
    wti: dict[str, Decimal],
    inventories: list[dict[str, Any]],
    prev_brent: Decimal | None,
    prev_wti: Decimal | None = None,
) -> MarketSnapshot:
    wow = _inventory_wow(inventories, date)
    change = None if prev_brent is None else brent[date] - prev_brent
    wti_change = None if prev_wti is None else wti[date] - prev_wti
    inv_block: dict[str, Any] = {"available": False}
    if wow is not None:
        inv_block = {
            "available": True,
            "series": {
                "us_crude_ex_spr": {
                    "series": "WCESTUS1",
                    "period": date,
                    "value": wow["value"],
                    "wow_change": float(wow["wow_change"]),
                    "units": "MBBL",
                }
            },
        }
    return MarketSnapshot(
        asof_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        venue="paper",
        brent={
            "series": "DCOILBRENTEU",
            "date": date,
            "value": float(brent[date]),
            "change": None if change is None else float(change),
        },
        wti={
            "series": "DCOILWTICO",
            "date": date,
            "value": float(wti[date]),
            "change": None if wti_change is None else float(wti_change),
        },
        inventories=inv_block,
        news={"available": False, "articles": []},
        freight={"available": False},
    )


def _inventory_wow(rows: list[dict[str, Any]], date: str) -> dict[str, Decimal] | None:
    usable = []
    for row in rows:
        period = str(row.get("period") or row.get("date") or "")[:10]
        if period and period <= date and row.get("value") is not None:
            usable.append((period, D(row["value"])))
    if len(usable) < 2:
        return None
    usable.sort()
    latest = usable[-1]
    prev = usable[-2]
    return {"value": latest[1], "wow_change": latest[1] - prev[1]}
