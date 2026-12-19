"""Phase 4 gated execution proofs. No network. Never sends orders."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from energy.data.snapshot import load_offline_snapshot
from energy.execution.compare import compare_paper_to_model
from energy.execution.drill import run_kill_switch_drill
from energy.execution.gates import evaluate_energy_live_gates, research_allows_live
from energy.execution.intents import build_intents
from energy.execution.phase4 import plan_execution, run_phase4_proof
from energy.execution.risk_report import weekly_risk_report
from energy.paper.book import apply_briefing, empty_book
from energy.paper.briefing import build_briefing
from energy.research.loaders import load_fixture_phase3_inputs


def test_research_gate_blocks_live_size():
    assert research_allows_live() is False
    gates = evaluate_energy_live_gates(mode="live", confirm_prod=True, send=True)
    assert gates["allow_live"] is False
    assert gates["live_orders"] is False
    assert "phase2_stay_in_research" in gates["reasons"]
    assert "phase3_calibration_weak" in gates["reasons"]


def test_default_execute_is_dry_run_and_clips_to_caps():
    briefing = build_briefing(load_offline_snapshot(), use_llm=False)
    plan = plan_execution(briefing)
    assert plan["live_orders"] is False
    assert plan["gates"]["mode"] == "dry-run"
    assert plan["intents"]["live_orders"] is False
    assert plan["intents"]["intents"]
    intent = plan["intents"]["intents"][0]
    assert intent["dry_run"] is True
    assert intent["within_caps"] is True
    assert Decimal(intent["notional"]) <= Decimal("1.00")
    assert Decimal(intent["paper_target_contracts"]) > Decimal(intent["live_target_contracts"])


def test_paper_fills_match_cost_model():
    briefing = build_briefing(load_offline_snapshot(), use_llm=False)
    book = apply_briefing(empty_book(), briefing)
    compare = compare_paper_to_model(book)
    assert compare["paper_matches_model"] is True
    assert compare["live_vs_paper"] == "unavailable"
    assert compare["live_orders"] is False


def test_kill_switch_drill_blocks_new_exposure():
    report = run_kill_switch_drill()
    assert report["passed"] is True
    assert report["new_exposure_blocked"] is True
    assert report["flatten_or_cancel_allowed"] is True
    assert report["wrote_live_sentinel"] is False
    assert report["live_orders"] is False


def test_friday_flatten_builds_no_new_risk():
    briefing = build_briefing(load_offline_snapshot(), use_llm=False)
    briefing["date"] = "2026-12-18"
    intents = build_intents(briefing, current_brent=Decimal("0.01"))
    assert intents["paper_reason"] == "friday_flatten"
    assert intents["intents"]
    assert intents["intents"][0]["flatten"] is True
    assert intents["intents"][0]["side"] == "sell"


def test_weekly_risk_report_and_phase4_proof_stay_paper():
    inputs = load_fixture_phase3_inputs()
    risk = weekly_risk_report(
        brent_rows=inputs["brent_rows"],
        wti_rows=inputs["wti_rows"],
        inventory_rows=inputs["inventory_rows"],
        drill=run_kill_switch_drill(),
    )
    assert risk["live_orders"] is False
    assert risk["live_size_justified"] is False
    assert risk["friday_flatten_held"] is True
    assert risk["n_days"] > 200
    proof = run_phase4_proof(offline=True)
    assert proof["live_orders"] is False
    assert proof["exit_gate"]["passed"] is False
    assert proof["exit_gate"]["halt_behavior_matches"] is True
    assert proof["compare"]["paper_matches_model"] is True
    assert proof["live_attempt"]["refused_live"] is True


def test_phase4_modules_do_not_import_live_trading():
    root = Path(__file__).resolve().parents[1] / "energy" / "execution"
    for path in root.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "margin.trading" not in text
        assert "place_limit_order" not in text
