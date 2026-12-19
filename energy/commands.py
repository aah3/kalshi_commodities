"""CLI handlers for the energy framework. Read-only; never sends orders."""

from __future__ import annotations

import json
from typing import Any

from energy.agents.oil_expert import assess_oil
from energy.data.ingest import ingest_loop, ingest_once
from energy.data.snapshot import build_snapshot, load_offline_snapshot
from energy.features.regime import detect_regime
from energy.research.event_study import run_event_study
from energy.execution.drill import run_kill_switch_drill
from energy.execution.phase4 import plan_execution, run_phase4_proof
from energy.execution.risk_report import weekly_risk_report
from energy.paper.book import apply_briefing, load_book, save_book
from energy.paper.briefing import build_briefing, load_briefing_snapshot, write_briefing
from energy.paper.replay import replay_paper_book
from energy.paper.review import add_human_note, load_review_log
from energy.research.loaders import (
    load_fixture_phase2_inputs,
    load_fixture_phase3_inputs,
    load_fixture_study_inputs,
    load_live_phase2_inputs,
    load_live_phase3_inputs,
    load_live_study_inputs,
)
from energy.research.phase2 import run_phase2_study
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


def cmd_energy_ingest(*, loop: bool, interval: float, refresh: bool) -> int:
    if loop:
        ingest_loop(interval_seconds=interval, refresh=refresh)
        return 0
    report = ingest_once(refresh=refresh)
    print(json.dumps(report, indent=2, default=str))
    return 0 if not report.get("errors") else 1


def cmd_energy_event_study(*, offline: bool, refresh: bool) -> int:
    inputs = load_fixture_study_inputs() if offline else load_live_study_inputs(refresh=refresh)
    study = run_event_study(
        brent_rows=inputs["brent_rows"],
        wti_rows=inputs["wti_rows"],
        inventory_rows=inputs.get("inventory_rows") or [],
        news_intensity=inputs.get("news_intensity") or [],
    )
    study["sources"] = inputs.get("sources") or {"mode": "offline-fixture"}
    print(json.dumps(study, indent=2, default=str))
    return 0


def cmd_energy_backtest(*, offline: bool, refresh: bool) -> int:
    inputs = load_fixture_phase2_inputs() if offline else load_live_phase2_inputs(refresh=refresh)
    report = run_phase2_study(
        brent_rows=inputs["brent_rows"],
        wti_rows=inputs["wti_rows"],
        curve_rows=inputs.get("curve_rows") or [],
        funding_rows=inputs.get("funding_rows") or [],
        hourly_brent_rows=inputs.get("hourly_brent_rows") or [],
    )
    report["sources"] = inputs.get("sources") or {"mode": "offline-fixture"}
    print(json.dumps(report, indent=2, default=str))
    return 0


def cmd_energy_brief(*, offline: bool, venue: str | None, refresh: bool, use_llm: bool, store: bool) -> int:
    snap = load_briefing_snapshot(offline=offline, venue=venue, refresh=refresh)
    briefing = build_briefing(snap, use_llm=use_llm)
    if store:
        briefing["stored_path"] = write_briefing(briefing)
    print(json.dumps(briefing, indent=2, default=str))
    return 0


def cmd_energy_paper(*, offline: bool, venue: str | None, refresh: bool, use_llm: bool) -> int:
    snap = load_briefing_snapshot(offline=offline, venue=venue, refresh=refresh)
    briefing = build_briefing(snap, use_llm=use_llm)
    write_briefing(briefing)
    book = apply_briefing(load_book(), briefing)
    save_book(book)
    print(json.dumps({"briefing": briefing, "book": book, "live_orders": False}, indent=2, default=str))
    return 0


def cmd_energy_paper_replay(*, offline: bool, refresh: bool) -> int:
    inputs = load_fixture_phase3_inputs() if offline else load_live_phase3_inputs(refresh=refresh)
    report = replay_paper_book(
        brent_rows=inputs["brent_rows"],
        wti_rows=inputs["wti_rows"],
        inventory_rows=inputs.get("inventory_rows") or [],
    )
    report["sources"] = inputs.get("sources") or {"mode": "offline-fixture"}
    print(json.dumps(report, indent=2, default=str))
    return 0


def cmd_energy_review(*, date: str | None, notes: str | None) -> int:
    if date and notes:
        entry = add_human_note(date=date, notes=notes)
        print(json.dumps(entry, indent=2, default=str))
        return 0
    print(json.dumps(load_review_log(), indent=2, default=str))
    return 0


def cmd_energy_execute(
    *,
    offline: bool,
    venue: str | None,
    refresh: bool,
    use_llm: bool,
    mode: str,
    confirm_prod: bool,
    send: bool,
) -> int:
    snap = load_briefing_snapshot(offline=offline, venue=venue, refresh=refresh)
    briefing = build_briefing(snap, use_llm=use_llm)
    plan = plan_execution(briefing, mode=mode, confirm_prod=confirm_prod, send=send)
    print(json.dumps(plan, indent=2, default=str))
    if (mode == "live" or send) and plan["refused_live"]:
        return 1
    return 0


def cmd_energy_kill_drill() -> int:
    report = run_kill_switch_drill()
    print(json.dumps(report, indent=2, default=str))
    return 0 if report.get("passed") else 1


def cmd_energy_risk_report(*, offline: bool, refresh: bool) -> int:
    inputs = load_fixture_phase3_inputs() if offline else load_live_phase3_inputs(refresh=refresh)
    report = weekly_risk_report(
        brent_rows=inputs["brent_rows"],
        wti_rows=inputs["wti_rows"],
        inventory_rows=inputs.get("inventory_rows") or [],
        drill=run_kill_switch_drill(),
    )
    report["sources"] = inputs.get("sources") or {"mode": "offline-fixture"}
    print(json.dumps(report, indent=2, default=str))
    return 0


def cmd_energy_phase4(*, offline: bool, refresh: bool) -> int:
    report = run_phase4_proof(offline=offline, refresh=refresh)
    print(json.dumps(report, indent=2, default=str))
    return 0

