"""GDELT DOC 2.0 headline search. Free, keyless, rate-limited."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from energy.data.http import cached_json

GDELT_DOC = "https://api.gdeltproject.org/api/v2/doc/doc"
DEFAULT_QUERY = '(oil OR crude OR brent OR hormuz OR opec) (iran OR tanker OR opec OR sanctions)'


def gdelt_url(query: str = DEFAULT_QUERY, max_records: int = 15) -> str:
    params = urlencode(
        {
            "query": query,
            "mode": "ArtList",
            "format": "json",
            "maxrecords": str(max_records),
            "sort": "DateDesc",
        }
    )
    return f"{GDELT_DOC}?{params}"


def parse_gdelt(payload: dict[str, Any]) -> list[dict[str, Any]]:
    articles = payload.get("articles") or []
    out: list[dict[str, Any]] = []
    for raw in articles:
        title = (raw.get("title") or "").strip()
        url = (raw.get("url") or "").strip()
        if not title:
            continue
        out.append(
            {
                "title": title,
                "url": url,
                "seendate": raw.get("seendate"),
                "source": raw.get("domain") or raw.get("sourcecountry"),
                "language": raw.get("language"),
            }
        )
    return out


def latest_headlines(*, refresh: bool = False) -> dict[str, Any]:
    payload = cached_json(gdelt_url(), max_age=1800, refresh=refresh)
    articles = parse_gdelt(payload)
    return {"available": True, "query": DEFAULT_QUERY, "articles": articles}


def timeline_url(query: str = DEFAULT_QUERY, timespan: str = "12months") -> str:
    params = urlencode(
        {
            "query": query,
            "mode": "TimelineVol",
            "format": "json",
            "timespan": timespan,
        }
    )
    return f"{GDELT_DOC}?{params}"


def parse_timeline(payload: dict[str, Any]) -> list[dict[str, Any]]:
    timeline = payload.get("timeline") or payload.get("timelinevol") or []
    if isinstance(timeline, dict):
        timeline = timeline.get("data") or timeline.get("points") or []
    out: list[dict[str, Any]] = []
    for raw in timeline:
        date = str(raw.get("date") or raw.get("datetime") or "")[:10]
        if len(date) == 8 and date.isdigit():
            date = f"{date[:4]}-{date[4:6]}-{date[6:]}"
        value = raw.get("value")
        if value is None:
            value = raw.get("norm")
        if not date or value is None:
            continue
        out.append({"date": date, "intensity": float(value)})
    return out


def news_timeline(*, refresh: bool = False) -> dict[str, Any]:
    payload = cached_json(timeline_url(), max_age=6 * 3600, refresh=refresh)
    points = parse_timeline(payload if isinstance(payload, dict) else {})
    return {"available": bool(points), "query": DEFAULT_QUERY, "points": points}
