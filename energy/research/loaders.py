"""Load study inputs from live free sources or fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from energy.data.eia_hist import parse_eia_hist_html, weekly_crude_stocks
from energy.data.fred import FRED_CSV, parse_fred_csv
from energy.data.gdelt import news_timeline
from energy.data.http import HttpError, cached_text
from energy.data.store import read_history
from energy.settings import FIXTURE_DIR


def load_live_study_inputs(*, refresh: bool = False) -> dict[str, Any]:
    brent, brent_source = _price_rows("brent", "DCOILBRENTEU", refresh=refresh)
    wti, wti_source = _price_rows("wti", "DCOILWTICO", refresh=refresh)
    inventories = weekly_crude_stocks(year=2026, refresh=refresh)
    news_points: list[dict[str, Any]] = []
    news_error = None
    cached_news = read_history("gdelt_timeline") or {}
    if not refresh:
        news_points = list(cached_news.get("points") or [])
        if not news_points:
            news_error = "no local GDELT timeline; rerun with --refresh"
    else:
        try:
            news_points = news_timeline(refresh=True).get("points") or []
        except (HttpError, OSError, ValueError) as exc:
            news_error = str(exc)
        if not news_points:
            news_points = list(cached_news.get("points") or [])
    inventory_rows = inventories.get("history") or []
    return {
        "brent_rows": [r for r in brent if r["date"] >= "2026-01-01"],
        "wti_rows": [r for r in wti if r["date"] >= "2026-01-01"],
        "inventory_rows": inventory_rows,
        "news_intensity": news_points,
        "sources": {
            "brent": brent_source,
            "wti": wti_source,
            "inventories": inventories.get("source") or "EIA WCESTUS1 public hist page",
            "news": "GDELT TimelineVol" if news_points else f"GDELT unavailable: {news_error}",
        },
    }


def load_fixture_study_inputs(path: Path | None = None) -> dict[str, Any]:
    fixture = path or (FIXTURE_DIR / "event_study.json")
    return json.loads(fixture.read_text(encoding="utf-8"))


def load_fixture_phase2_inputs(path: Path | None = None) -> dict[str, Any]:
    fixture = path or (FIXTURE_DIR / "phase2_daily.json")
    payload = json.loads(fixture.read_text(encoding="utf-8"))
    hourly = FIXTURE_DIR / "phase2_hourly.json"
    funding = FIXTURE_DIR / "phase2_funding.json"
    if hourly.exists():
        payload["hourly_brent_rows"] = json.loads(hourly.read_text(encoding="utf-8")).get("brent_rows") or []
    if funding.exists():
        payload["funding_rows"] = json.loads(funding.read_text(encoding="utf-8")).get("funding_rows") or []
    return payload


def load_live_phase2_inputs(*, refresh: bool = False) -> dict[str, Any]:
    prices = load_live_study_inputs(refresh=refresh)
    return {
        "brent_rows": prices["brent_rows"],
        "wti_rows": prices["wti_rows"],
        "curve_rows": [],
        "funding_rows": _recorded_funding_rows(),
        "hourly_brent_rows": [],
        "sources": prices.get("sources") or {},
    }


def _recorded_funding_rows() -> list[dict[str, Any]]:
    from energy.settings import ROOT

    rows: list[dict[str, Any]] = []
    prod = ROOT / "data" / "prod"
    if not prod.exists():
        return rows
    for path in sorted(prod.glob("*/funding_historical__KXBRENTFUTURE.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            payload = json.loads(line).get("payload") or {}
            for raw in payload.get("funding_rates") or []:
                stamp = str(raw.get("funding_time") or "")
                rows.append(
                    {
                        "date": stamp[:10],
                        "funding_time": stamp,
                        "funding_rate": raw.get("funding_rate"),
                        "mark_price": raw.get("mark_price"),
                    }
                )
    return rows


def load_fixture_phase3_inputs() -> dict[str, Any]:
    daily = load_fixture_phase2_inputs()
    inventories = load_eia_hist_fixture()
    return {
        "brent_rows": daily["brent_rows"],
        "wti_rows": daily["wti_rows"],
        "inventory_rows": inventories,
        "sources": {"mode": "offline-fixture", "prices": "phase2_daily.json"},
    }


def load_live_phase3_inputs(*, refresh: bool = False) -> dict[str, Any]:
    prices = load_live_study_inputs(refresh=refresh)
    return {
        "brent_rows": prices["brent_rows"],
        "wti_rows": prices["wti_rows"],
        "inventory_rows": prices.get("inventory_rows") or [],
        "sources": prices.get("sources") or {},
    }


def load_eia_hist_fixture(path: Path | None = None) -> list[dict[str, Any]]:
    fixture = path or (FIXTURE_DIR / "eia_wcestus1_2026.html")
    return parse_eia_hist_html(fixture.read_text(encoding="utf-8"), year=2026)


def _price_rows(key: str, series: str, *, refresh: bool) -> tuple[list[dict[str, Any]], str]:
    cached = read_history(f"fred_{key}") or {}
    history_rows = list(cached.get("rows") or [])
    if history_rows and not refresh:
        return history_rows, f"local history fred_{key}"
    try:
        rows = parse_fred_csv(cached_text(FRED_CSV.format(series=series), refresh=refresh))
        if rows:
            return rows, f"FRED {series}"
    except (HttpError, OSError, ValueError):
        pass
    if history_rows:
        return history_rows, f"local history fred_{key}"
    raise HttpError(f"no {series} history available from FRED or local cache")
