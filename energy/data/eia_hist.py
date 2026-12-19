"""Keyless EIA weekly crude-stock history from the public hist page."""

from __future__ import annotations

import re
from typing import Any

from energy.data.fred import FRED_CSV, parse_fred_csv
from energy.data.http import HttpError, cached_text
from energy.data.store import read_history

EIA_WCESTUS1_HIST = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCESTUS1&f=W"
EIA_WCREXUS2_HIST = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCREXUS2&f=W"
FRED_WCESTUS1 = "WCESTUS1"
FRED_WCREXUS2 = "WCREXUS2"
_ROW = re.compile(
    r"\|\s*(20\d{2})-([A-Za-z]{3})\s*\|(.+)",
)
_CELL = re.compile(r"(\d{2}/\d{2})\s*\|\s*([0-9,]+)")
_HTML_MONTH = re.compile(r"(20\d{2})-([A-Za-z]{3})")
_HTML_PAIR = re.compile(r"(\d{2}/\d{2})\D+([0-9,]{3,})")
_MONTH = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}


def parse_eia_hist_html(
    text: str,
    *,
    year: int | None = None,
    series: str = "WCESTUS1",
    units: str = "MBBL",
) -> list[dict[str, Any]]:
    rows = _parse_markdown_rows(text, year=year, series=series, units=units)
    if rows:
        return rows
    return _parse_html_rows(text, year=year, series=series, units=units)


def weekly_crude_stocks(*, year: int | None = 2026, refresh: bool = False) -> dict[str, Any]:
    errors: list[str] = []
    cached = read_history("eia_hist_wcestus1") or {}
    cached_rows = list(cached.get("history") or [])
    if year is not None:
        cached_rows = [row for row in cached_rows if str(row.get("period") or "").startswith(str(year))]
    if cached_rows and not refresh:
        return _payload(cached_rows, source="local history eia_hist_wcestus1")

    try:
        text = cached_text(EIA_WCESTUS1_HIST, max_age=6 * 3600, refresh=refresh)
        rows = parse_eia_hist_html(text, year=year)
        if rows:
            return _payload(rows, source=EIA_WCESTUS1_HIST)
        errors.append("eia hist page parsed empty")
    except (HttpError, OSError, ValueError) as exc:
        errors.append(f"eia hist: {exc}")

    try:
        text = cached_text(FRED_CSV.format(series=FRED_WCESTUS1), refresh=refresh)
        rows = _fred_inventory_rows(text, year=year)
        if rows:
            payload = _payload(rows, source=f"FRED {FRED_WCESTUS1}")
            payload["fallback_errors"] = errors
            return payload
        errors.append("fred WCESTUS1 parsed empty")
    except (HttpError, OSError, ValueError) as exc:
        errors.append(f"fred WCESTUS1: {exc}")

    if cached_rows:
        payload = _payload(cached_rows, source="local history eia_hist_wcestus1")
        payload["fallback_errors"] = errors
        return payload
    return {
        "available": False,
        "source": EIA_WCESTUS1_HIST,
        "series": "WCESTUS1",
        "units": "MBBL",
        "history": [],
        "errors": errors,
    }


def weekly_crude_exports(*, year: int | None = 2026, refresh: bool = False) -> dict[str, Any]:
    errors: list[str] = []
    cached = read_history("eia_hist_wcrexus2") or {}
    cached_rows = list(cached.get("history") or [])
    if year is not None:
        cached_rows = [row for row in cached_rows if str(row.get("period") or "").startswith(str(year))]
    if cached_rows and not refresh:
        return _export_payload(cached_rows, source="local history eia_hist_wcrexus2")

    try:
        text = cached_text(EIA_WCREXUS2_HIST, max_age=6 * 3600, refresh=refresh)
        rows = parse_eia_hist_html(text, year=year, series="WCREXUS2", units="MBBL/D")
        if rows:
            return _export_payload(rows, source=EIA_WCREXUS2_HIST)
        errors.append("eia export hist page parsed empty")
    except (HttpError, OSError, ValueError) as exc:
        errors.append(f"eia export hist: {exc}")

    try:
        text = cached_text(FRED_CSV.format(series=FRED_WCREXUS2), refresh=refresh)
        rows = _fred_inventory_rows(text, year=year, series="WCREXUS2", units="MBBL/D")
        if rows:
            payload = _export_payload(rows, source=f"FRED {FRED_WCREXUS2}")
            payload["fallback_errors"] = errors
            return payload
        errors.append("fred WCREXUS2 parsed empty")
    except (HttpError, OSError, ValueError) as exc:
        errors.append(f"fred WCREXUS2: {exc}")

    if cached_rows:
        payload = _export_payload(cached_rows, source="local history eia_hist_wcrexus2")
        payload["fallback_errors"] = errors
        return payload
    return {
        "available": False,
        "source": EIA_WCREXUS2_HIST,
        "series": "WCREXUS2",
        "units": "MBBL/D",
        "history": [],
        "errors": errors,
    }


def _parse_markdown_rows(
    text: str,
    *,
    year: int | None,
    series: str = "WCESTUS1",
    units: str = "MBBL",
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in text.splitlines():
        match = _ROW.search(line)
        if not match:
            continue
        row_year = int(match.group(1))
        if year is not None and row_year != year:
            continue
        month = _MONTH.get(match.group(2))
        if month is None:
            continue
        for md, raw in _CELL.findall(match.group(3)):
            rows.append(_stock_row(row_year, md, raw, series=series, units=units))
    rows.sort(key=lambda item: item["period"])
    return rows


def _parse_html_rows(
    text: str,
    *,
    year: int | None,
    series: str = "WCESTUS1",
    units: str = "MBBL",
) -> list[dict[str, Any]]:
    plain = re.sub(r"(?is)<script.*?>.*?</script>", " ", text)
    plain = re.sub(r"(?is)<style.*?>.*?</style>", " ", plain)
    plain = re.sub(r"<[^>]+>", " ", plain)
    plain = plain.replace("&nbsp;", " ").replace("&#160;", " ")
    rows: list[dict[str, Any]] = []
    matches = list(_HTML_MONTH.finditer(plain))
    for i, match in enumerate(matches):
        row_year = int(match.group(1))
        if year is not None and row_year != year:
            continue
        if match.group(2) not in _MONTH:
            continue
        end = matches[i + 1].start() if i + 1 < len(matches) else len(plain)
        chunk = plain[match.end() : end]
        for md, raw in _HTML_PAIR.findall(chunk):
            rows.append(_stock_row(row_year, md, raw, series=series, units=units))
    rows.sort(key=lambda item: item["period"])
    return rows


def _fred_inventory_rows(
    text: str,
    *,
    year: int | None,
    series: str = "WCESTUS1",
    units: str = "MBBL",
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for raw in parse_fred_csv(text):
        period = str(raw["date"])[:10]
        if year is not None and not period.startswith(str(year)):
            continue
        rows.append(
            {
                "period": period,
                "series": series,
                "value": float(raw["value"]),
                "units": units,
            }
        )
    rows.sort(key=lambda item: item["period"])
    return rows


def _stock_row(
    year: int,
    md: str,
    raw: str,
    *,
    series: str = "WCESTUS1",
    units: str = "MBBL",
) -> dict[str, Any]:
    mm, dd = md.split("/")
    return {
        "period": f"{year:04d}-{int(mm):02d}-{int(dd):02d}",
        "series": series,
        "value": float(raw.replace(",", "")),
        "units": units,
    }


def _payload(rows: list[dict[str, Any]], *, source: str) -> dict[str, Any]:
    return {
        "available": bool(rows),
        "source": source,
        "series": "WCESTUS1",
        "units": "MBBL",
        "history": rows,
    }


def _export_payload(rows: list[dict[str, Any]], *, source: str) -> dict[str, Any]:
    latest = rows[-1]
    prev = rows[-2] if len(rows) > 1 else None
    wow = None if prev is None else float(latest["value"]) - float(prev["value"])
    return {
        "available": bool(rows),
        "source": source,
        "series": "WCREXUS2",
        "units": "MBBL/D",
        "history": rows,
        "latest": latest,
        "wow_change": wow,
        "proxy": "EIA weekly crude exports; not a Baltic freight rate.",
    }
