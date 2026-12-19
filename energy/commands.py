"""CLI handlers for the energy framework. Read-only; never sends orders."""

from __future__ import annotations

import json
from typing import Any

from energy.agents.oil_expert import assess_oil
from energy.data.snapshot import build_snapshot, load_offline_snapshot
from energy.features.regime import detect_regime
from energy.settings import DEFAULT_VENUE, FRAMEWORK_VERSION
from energy.strategies.router import route_strategy
from energy.venues.registry import get_venue, list_venues


def cmd_venues() -> int:
    print(f"framework {FRAMEWORK_VERSION}")
    print(f"default_venue {DEFAULT_VENUE}")
    for name in list_venues():
        venue = get_venue(name)
        symbols = ", ".join(item.symbol for item in venue.list_instruments())
        print(f"{name}: {symbols}")
    return 0


def cmd_energy_snapshot(*, offline: bool, venue: str | None, refresh: bool) -> int:
    snap = load_offline_snapshot() if offline else build_snapshot(venue_name=venue, refresh=refresh)
    print(json.dumps(snap.to_dict(), indent=2, default=str))
    return 0


def cmd_energy_assess(*, offline: bool, venue: str | None, refresh: bool, use_llm: bool) -> int:
    snap = load_offline_snapshot() if offline else build_snapshot(venue_name=venue, refresh=refresh)
    regime = detect_regime(snap)
    assessment = assess_oil(snap, regime, use_llm=use_llm)
    payload: dict[str, Any] = {
        "regime": regime.to_dict(),
        "assessment": assessment.to_dict(),
    }
    print(json.dumps(payload, indent=2, default=str))
    return 0


def cmd_energy_route(*, offline: bool, venue: str | None, refresh: bool, use_llm: bool) -> int:
    snap = load_offline_snapshot() if offline else build_snapshot(venue_name=venue, refresh=refresh)
    regime = detect_regime(snap)
    assessment = assess_oil(snap, regime, use_llm=use_llm)
    prices_ok = bool(snap.brent or snap.venue_quotes.get("BRENT"))
    decision = route_strategy(regime, assessment, prices_ok=prices_ok)
    payload = {
        "regime": regime.to_dict(),
        "assessment": assessment.to_dict(),
        "route": decision.to_dict(),
    }
    print(json.dumps(payload, indent=2, default=str))
    return 0
