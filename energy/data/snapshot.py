"""Assemble a market snapshot from free sources or offline fixtures."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from energy.data.cftc import latest_wti_cot
from energy.data.eia import latest_stocks
from energy.data.eia_hist import weekly_crude_exports, weekly_crude_stocks
from energy.data.fred import latest_fred
from energy.data.freight import load_freight_csv
from energy.data.gdelt import latest_headlines
from energy.data.http import HttpError
from energy.settings import FIXTURE_DIR
from energy.venues.registry import get_venue


@dataclass
class MarketSnapshot:
    asof_utc: str
    venue: str
    brent: dict[str, Any] | None = None
    wti: dict[str, Any] | None = None
    venue_quotes: dict[str, Any] = field(default_factory=dict)
    inventories: dict[str, Any] = field(default_factory=dict)
    positioning: dict[str, Any] = field(default_factory=dict)
    news: dict[str, Any] = field(default_factory=dict)
    freight: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_offline_snapshot(path: Path | None = None) -> MarketSnapshot:
    fixture = path or (FIXTURE_DIR / "snapshot.json")
    raw = json.loads(fixture.read_text(encoding="utf-8"))
    return MarketSnapshot(**raw)


def build_snapshot(*, venue_name: str | None = None, refresh: bool = False) -> MarketSnapshot:
    venue = get_venue(venue_name)
    snap = MarketSnapshot(
        asof_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        venue=venue.name,
    )
    for symbol in ("BRENT", "WTI"):
        try:
            quote = venue.get_quote(symbol)
            snap.venue_quotes[symbol] = {
                "venue_symbol": quote.venue_symbol,
                "bid": quote.bid,
                "ask": quote.ask,
                "last": quote.last,
                "mid": quote.mid,
            }
        except Exception as exc:  # noqa: BLE001 — snapshot must degrade, not crash
            snap.errors.append(f"quote {symbol}: {exc}")

    snap.brent = _safe("fred brent", lambda: latest_fred("brent", refresh=refresh), snap)
    snap.wti = _safe("fred wti", lambda: latest_fred("wti", refresh=refresh), snap)
    snap.inventories = _safe("eia", lambda: latest_stocks(refresh=refresh), snap) or {
        "available": False,
        "reason": "eia fetch failed",
    }
    if not snap.inventories.get("available"):
        hist = _safe("eia hist", lambda: weekly_crude_stocks(year=None, refresh=refresh), snap)
        if hist and hist.get("available") and hist.get("history"):
            latest = hist["history"][-1]
            prev = hist["history"][-2] if len(hist["history"]) > 1 else None
            wow = None if prev is None else float(latest["value"]) - float(prev["value"])
            snap.inventories = {
                "available": True,
                "source": hist.get("source"),
                "series": {
                    "us_crude_ex_spr": {
                        "series": "WCESTUS1",
                        "period": latest.get("period"),
                        "value": latest.get("value"),
                        "units": latest.get("units") or "MBBL",
                        "wow_change": wow,
                        "history": hist["history"][-12:],
                    }
                },
            }
    snap.positioning = _safe("cftc", lambda: latest_wti_cot(refresh=refresh), snap) or {
        "available": False,
        "reason": "cftc fetch failed",
    }
    snap.news = _safe("gdelt", lambda: latest_headlines(refresh=refresh), snap) or {
        "available": False,
        "articles": [],
        "reason": "gdelt fetch failed",
    }
    snap.freight = load_freight_csv()
    if not snap.freight.get("available"):
        exports = _safe("eia exports", lambda: weekly_crude_exports(year=None, refresh=refresh), snap)
        if exports and exports.get("available"):
            snap.freight = {
                "available": True,
                "source": exports.get("source"),
                "proxy": exports.get("proxy"),
                "series": "WCREXUS2",
                "latest": exports.get("latest"),
                "wow_change": exports.get("wow_change"),
                "units": "MBBL/D",
            }
    return snap


def _safe(label: str, fn, snap: MarketSnapshot):
    try:
        return fn()
    except (HttpError, OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        snap.errors.append(f"{label}: {exc}")
        return None
