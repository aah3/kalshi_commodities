"""Daily oil-expert briefing. Assessment and route only; never orders."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from energy.agents.oil_expert import assess_oil
from energy.data.snapshot import MarketSnapshot, build_snapshot, load_offline_snapshot
from energy.features.regime import detect_regime
from energy.paper.store import briefing_path, write_json
from energy.strategies.router import route_strategy


def build_briefing(
    snapshot: MarketSnapshot,
    *,
    use_llm: bool = False,
    session_open: bool = True,
) -> dict[str, Any]:
    regime = detect_regime(snapshot)
    assessment = assess_oil(snapshot, regime, use_llm=use_llm)
    prices_ok = bool(snapshot.brent or snapshot.venue_quotes.get("BRENT"))
    route = route_strategy(regime, assessment, session_open=session_open, prices_ok=prices_ok)
    date = _briefing_date(snapshot)
    return {
        "date": date,
        "asof_utc": snapshot.asof_utc,
        "snapshot": snapshot.to_dict(),
        "regime": regime.to_dict(),
        "assessment": assessment.to_dict(),
        "route": route.to_dict(),
        "live_orders": False,
    }


def write_briefing(briefing: dict[str, Any]) -> str:
    path = write_json(briefing_path(str(briefing["date"])), briefing)
    return str(path)


def load_briefing_snapshot(*, offline: bool, venue: str | None, refresh: bool) -> MarketSnapshot:
    if offline:
        return load_offline_snapshot()
    return build_snapshot(venue_name=venue, refresh=refresh)


def _briefing_date(snapshot: MarketSnapshot) -> str:
    if snapshot.brent and snapshot.brent.get("date"):
        return str(snapshot.brent["date"])[:10]
    if snapshot.asof_utc:
        return str(snapshot.asof_utc)[:10]
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")
