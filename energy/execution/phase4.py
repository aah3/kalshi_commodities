"""Phase 4 execution proof. Dry-run intents, fill compare, drill, risk report."""

from __future__ import annotations

from typing import Any

from energy.data.snapshot import load_offline_snapshot
from energy.execution.compare import compare_paper_to_model
from energy.execution.drill import run_kill_switch_drill
from energy.execution.gates import evaluate_energy_live_gates
from energy.execution.intents import build_intents
from energy.execution.risk_report import replay_paper_history, weekly_risk_report
from energy.paper.book import apply_briefing, empty_book
from energy.paper.briefing import build_briefing, load_briefing_snapshot
from energy.research.loaders import load_fixture_phase3_inputs, load_live_phase3_inputs


def plan_execution(
    briefing: dict[str, Any],
    *,
    mode: str = "paper",
    confirm_prod: bool = False,
    send: bool = False,
) -> dict[str, Any]:
    gates = evaluate_energy_live_gates(mode=mode, confirm_prod=confirm_prod, send=send)
    intents = build_intents(briefing)
    return {
        "date": briefing.get("date"),
        "route": briefing.get("route"),
        "gates": gates,
        "intents": intents,
        "live_orders": False,
        "refused_live": not gates["allow_live"],
    }


def run_phase4_proof(*, offline: bool = True, refresh: bool = False) -> dict[str, Any]:
    if offline:
        snap = load_offline_snapshot()
        inputs = load_fixture_phase3_inputs()
    else:
        snap = load_briefing_snapshot(offline=False, venue=None, refresh=refresh)
        inputs = load_live_phase3_inputs(refresh=refresh)
    briefing = build_briefing(snap, use_llm=False)
    session_book = apply_briefing(empty_book(), briefing)
    plan = plan_execution(briefing)
    live_attempt = plan_execution(briefing, mode="live", confirm_prod=True, send=True)
    replay = replay_paper_history(
        brent_rows=inputs["brent_rows"],
        wti_rows=inputs["wti_rows"],
        inventory_rows=inputs.get("inventory_rows") or [],
    )
    compare = compare_paper_to_model(replay["book"])
    drill = run_kill_switch_drill()
    risk = weekly_risk_report(
        brent_rows=inputs["brent_rows"],
        wti_rows=inputs["wti_rows"],
        inventory_rows=inputs.get("inventory_rows") or [],
        drill=drill,
        compare=compare,
    )
    halt_ok = bool(drill.get("passed"))
    paper_ok = bool(compare.get("paper_matches_model"))
    live_slippage_matched = False
    return {
        "briefing_date": briefing.get("date"),
        "plan": plan,
        "live_attempt": live_attempt,
        "paper": {
            "session_equity": session_book.get("equity"),
            "session_fills": len(session_book.get("fills") or []),
            "replay_equity": replay["book"].get("equity"),
            "replay_fills": len(replay["book"].get("fills") or []),
            "shortfall": replay["book"].get("shortfall"),
            "live_orders": False,
        },
        "compare": compare,
        "drill": drill,
        "risk": risk,
        "sources": inputs.get("sources") or {"mode": "offline-fixture" if offline else "local-history"},
        "live_orders": False,
        "live_size_justified": False,
        "exit_gate": {
            "live_slippage_matches_model": live_slippage_matched,
            "halt_behavior_matches": halt_ok,
            "paper_matches_model": paper_ok,
            "drawdown_inside_limit": None,
            "paper_max_drawdown": risk.get("max_drawdown"),
            "passed": False,
            "reason": "no live fills; Phase 2 and Phase 3 still block live size",
        },
    }
