"""Score whether the expert bias matched the next 1-5 day Brent move."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from energy.research.costs import D
from energy.research.series import nearest_on_or_after

_ZERO = Decimal("0")


def score_assessment(
    *,
    date: str,
    bias: str,
    brent_by_date: dict[str, Decimal],
) -> dict[str, Any]:
    dates = sorted(brent_by_date)
    start = nearest_on_or_after(dates, date)
    if start is None:
        return {"date": date, "scored": False, "reason": "no_price"}
    px0 = brent_by_date[start]
    ret_1 = _forward_return(brent_by_date, dates, start, 1)
    ret_5 = _forward_return(brent_by_date, dates, start, 5)
    hit_1 = _hit(bias, ret_1)
    hit_5 = _hit(bias, ret_5)
    return {
        "date": date,
        "bias": bias,
        "start_price": str(px0),
        "brent_1d": None if ret_1 is None else str(ret_1),
        "brent_5d": None if ret_5 is None else str(ret_5),
        "hit_1d": hit_1,
        "hit_5d": hit_5,
        "scored": ret_1 is not None or ret_5 is not None,
        "wrong": bool(hit_5 is False or (hit_5 is None and hit_1 is False)),
    }


def summarize_calibration(rows: list[dict[str, Any]]) -> dict[str, Any]:
    scored_1 = [row for row in rows if row.get("hit_1d") is not None]
    scored_5 = [row for row in rows if row.get("hit_5d") is not None]
    directional_5 = [row for row in scored_5 if row.get("bias") in {"bullish", "bearish"}]
    return {
        "n": len(rows),
        "n_1d": len(scored_1),
        "n_5d": len(scored_5),
        "n_bullish_5d": sum(1 for row in scored_5 if row.get("bias") == "bullish"),
        "n_bearish_5d": sum(1 for row in scored_5 if row.get("bias") == "bearish"),
        "n_neutral_5d": sum(1 for row in scored_5 if row.get("bias") == "neutral"),
        "hit_rate_1d": _rate(scored_1, "hit_1d"),
        "hit_rate_5d": _rate(scored_5, "hit_5d"),
        "directional_hit_rate_5d": _rate(directional_5, "hit_5d"),
        "n_directional_5d": len(directional_5),
        "wrong_5d": sum(1 for row in scored_5 if row.get("hit_5d") is False),
    }


def _forward_return(
    prices: dict[str, Decimal],
    dates: list[str],
    start: str,
    sessions: int,
) -> Decimal | None:
    idx = dates.index(start)
    j = idx + sessions
    if j >= len(dates) or prices[start] == 0:
        return None
    return (prices[dates[j]] / prices[start] - Decimal("1")) * Decimal("100")


def _hit(bias: str, ret: Decimal | None) -> bool | None:
    if ret is None:
        return None
    if bias == "bullish":
        return ret > 0
    if bias == "bearish":
        return ret < 0
    if bias == "neutral":
        return abs(ret) < Decimal("2")
    return None


def _rate(rows: list[dict[str, Any]], key: str) -> float | None:
    if not rows:
        return None
    return sum(1 for row in rows if row.get(key) is True) / len(rows)


def prices_from_rows(rows: list[dict[str, Any]]) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for row in rows:
        date = str(row.get("date") or "")[:10]
        if date and row.get("value") is not None:
            out[date] = D(row["value"])
    return out
