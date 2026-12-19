"""Pull free energy history into data/energy/history. Never sends orders."""

from __future__ import annotations

import time
from typing import Any

from energy.data.cftc import latest_wti_cot
from energy.data.eia import latest_stocks
from energy.data.eia_hist import weekly_crude_exports, weekly_crude_stocks
from energy.data.fred import SERIES, latest_fred, parse_fred_csv
from energy.data.freight import load_freight_csv
from energy.data.gdelt import latest_headlines, news_timeline
from energy.data.http import HttpError, cached_text
from energy.data.rss import latest_rss
from energy.data.store import write_history
from energy.settings import EIA_API_KEY


def ingest_once(*, refresh: bool = True) -> dict[str, Any]:
    report: dict[str, Any] = {"ok": [], "errors": [], "warnings": []}

    for key, series in SERIES.items():
        try:
            text = cached_text(
                f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}",
                refresh=refresh,
            )
            rows = parse_fred_csv(text)
            latest = latest_fred(key, refresh=False)
            write_history(f"fred_{key}", {"series": series, "rows": rows, "latest": latest})
            report["ok"].append(f"fred_{key}:{len(rows)}")
        except (HttpError, OSError, ValueError) as exc:
            report["errors"].append(f"fred_{key}: {exc}")

    try:
        stocks = latest_stocks(refresh=refresh)
        write_history("eia_api_stocks", stocks)
        if stocks.get("available"):
            report["ok"].append("eia_api_stocks")
        else:
            report["warnings"].append(stocks.get("reason") or "eia api unavailable")
    except (HttpError, OSError, ValueError) as exc:
        report["errors"].append(f"eia_api_stocks: {exc}")

    try:
        hist = weekly_crude_stocks(year=None, refresh=refresh)
        write_history("eia_hist_wcestus1", hist)
        if hist.get("available"):
            report["ok"].append(f"eia_hist_wcestus1:{len(hist.get('history') or [])}")
            report["warnings"].extend(hist.get("fallback_errors") or [])
        else:
            report["errors"].append("eia_hist_wcestus1: " + "; ".join(hist.get("errors") or ["unavailable"]))
    except (HttpError, OSError, ValueError) as exc:
        report["errors"].append(f"eia_hist_wcestus1: {exc}")

    try:
        exports = weekly_crude_exports(year=None, refresh=refresh)
        write_history("eia_hist_wcrexus2", exports)
        if exports.get("available"):
            report["ok"].append(f"eia_hist_wcrexus2:{len(exports.get('history') or [])}")
            report["warnings"].extend(exports.get("fallback_errors") or [])
        else:
            report["warnings"].append("eia_hist_wcrexus2: " + "; ".join(exports.get("errors") or ["unavailable"]))
    except (HttpError, OSError, ValueError) as exc:
        report["warnings"].append(f"eia_hist_wcrexus2: {exc}")

    try:
        cot = latest_wti_cot(refresh=refresh, limit=80, start="2026-01-01")
        write_history("cftc_wti", cot)
        report["ok"].append("cftc_wti")
    except (HttpError, OSError, ValueError) as exc:
        report["errors"].append(f"cftc_wti: {exc}")

    try:
        news = latest_headlines(refresh=refresh)
        write_history("gdelt_headlines", news)
        report["ok"].append(f"gdelt:{len(news.get('articles') or [])}")
    except (HttpError, OSError, ValueError) as exc:
        report["warnings"].append(f"gdelt: {exc}")

    try:
        timeline = news_timeline(refresh=refresh)
        write_history("gdelt_timeline", timeline)
        if timeline.get("available"):
            report["ok"].append(f"gdelt_timeline:{len(timeline.get('points') or [])}")
        else:
            report["warnings"].append("gdelt_timeline empty")
    except (HttpError, OSError, ValueError) as exc:
        report["warnings"].append(f"gdelt_timeline: {exc}")

    rss = latest_rss(refresh=refresh)
    write_history("rss_headlines", rss)
    if rss.get("available"):
        report["ok"].append(f"rss:{len(rss.get('articles') or [])}")
    report["warnings"].extend(rss.get("errors") or [])

    freight = load_freight_csv()
    write_history("freight", freight)
    report["ok"].append("freight")
    report["eia_api_key_present"] = bool(EIA_API_KEY)
    return report


def ingest_loop(*, interval_seconds: float, refresh: bool = True) -> None:
    while True:
        ingest_once(refresh=refresh)
        time.sleep(max(30.0, interval_seconds))
