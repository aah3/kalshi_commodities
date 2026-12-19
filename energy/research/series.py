"""Aligned daily/weekly series helpers for event studies."""

from __future__ import annotations

from math import sqrt
from typing import Any


def to_map(rows: list[dict[str, Any]], date_key: str = "date", value_key: str = "value") -> dict[str, float]:
    out: dict[str, float] = {}
    for row in rows:
        date = str(row.get(date_key) or row.get("period") or "")[:10]
        if not date or row.get(value_key) is None:
            continue
        out[date] = float(row[value_key])
    return out


def nearest_on_or_before(dates: list[str], target: str) -> str | None:
    prior = [d for d in dates if d <= target]
    return prior[-1] if prior else None


def nearest_on_or_after(dates: list[str], target: str) -> str | None:
    later = [d for d in dates if d >= target]
    return later[0] if later else None


def window_return(prices: dict[str, float], start: str, end: str) -> dict[str, Any] | None:
    dates = sorted(prices)
    d0 = nearest_on_or_before(dates, start) or nearest_on_or_after(dates, start)
    d1 = nearest_on_or_after(dates, end) or nearest_on_or_before(dates, end)
    if not d0 or not d1:
        return None
    p0 = prices[d0]
    p1 = prices[d1]
    return {
        "start": d0,
        "end": d1,
        "start_price": p0,
        "end_price": p1,
        "change": p1 - p0,
        "pct": (p1 / p0 - 1.0) * 100.0 if p0 else None,
    }


def forward_return(prices: dict[str, float], date: str, sessions: int) -> float | None:
    dates = sorted(prices)
    d0 = nearest_on_or_after(dates, date)
    if d0 is None:
        return None
    idx = dates.index(d0)
    j = idx + sessions
    if j >= len(dates):
        return None
    p0 = prices[d0]
    if not p0:
        return None
    return (prices[dates[j]] / p0 - 1.0) * 100.0


def realized_vol(prices: dict[str, float], center: str, window: int = 10) -> float | None:
    dates = sorted(prices)
    d0 = nearest_on_or_before(dates, center) or nearest_on_or_after(dates, center)
    if d0 is None:
        return None
    idx = dates.index(d0)
    lo = max(1, idx - window)
    hi = min(len(dates) - 1, idx + window)
    rets = []
    for i in range(lo, hi + 1):
        prev = prices[dates[i - 1]]
        if prev:
            rets.append(prices[dates[i]] / prev - 1.0)
    if len(rets) < 3:
        return None
    mu = sum(rets) / len(rets)
    var = sum((x - mu) ** 2 for x in rets) / len(rets)
    return (var ** 0.5) * sqrt(252) * 100.0


def weekly_changes(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(rows, key=lambda r: str(r.get("period") or r.get("date")))
    out: list[dict[str, Any]] = []
    for i in range(1, len(ordered)):
        prev = float(ordered[i - 1]["value"])
        cur = float(ordered[i]["value"])
        period = str(ordered[i].get("period") or ordered[i].get("date"))[:10]
        out.append({"period": period, "value": cur, "wow_change": cur - prev})
    return out
