"""Phase 3 paper routed book tests. No network."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from energy.data.snapshot import load_offline_snapshot
from energy.paper.book import apply_briefing, empty_book, target_from_route
from energy.paper.briefing import build_briefing
from energy.paper.calibration import score_assessment, summarize_calibration
from energy.paper.replay import replay_paper_book
from energy.paper.review import review_from_score
from energy.research.loaders import load_fixture_phase3_inputs


def test_offline_briefing_routes_slow_momentum():
    briefing = build_briefing(load_offline_snapshot(), use_llm=False)
    assert briefing["live_orders"] is False
    assert briefing["assessment"]["source"] == "rules"
    assert briefing["route"]["sleeve"] == "slow_momentum"
    assert briefing["route"]["size_haircut"] == 0.35
    assert briefing["date"] == "2026-12-17"


def test_paper_fill_records_shortfall_and_never_live():
    briefing = build_briefing(load_offline_snapshot(), use_llm=False)
    book = apply_briefing(empty_book(), briefing)
    assert book["live_orders"] is False
    assert book["fills"]
    fill = book["fills"][0]
    assert Decimal(fill["shortfall"]) > 0
    assert Decimal(fill["fill_price"]) != Decimal(fill["decision_mid"])
    targets = target_from_route(briefing)
    assert targets["brent"] != 0


def test_friday_flatten_zeros_paper_target():
    briefing = build_briefing(load_offline_snapshot(), use_llm=False)
    briefing["date"] = "2026-12-18"  # Friday
    targets = target_from_route(briefing)
    assert targets["brent"] == 0
    assert targets["reason"] == "friday_flatten"


def test_calibration_and_review_on_wrong_bullish_call():
    prices = {
        "2026-03-02": Decimal("77.24"),
        "2026-03-03": Decimal("83.28"),
        "2026-03-04": Decimal("81.56"),
        "2026-03-05": Decimal("70.00"),
        "2026-03-06": Decimal("69.00"),
        "2026-03-09": Decimal("68.00"),
    }
    score = score_assessment(date="2026-03-02", bias="bullish", brent_by_date=prices)
    assert score["hit_1d"] is True
    assert score["hit_5d"] is False
    assert score["wrong"] is True
    review = review_from_score(score, {"assessment": {"pricing_gap": "underpriced_scarcity"}, "route": {"sleeve": "slow_momentum"}})
    assert review is not None
    assert "bullish" in review["why"]
    summary = summarize_calibration([score])
    assert summary["n_5d"] == 1
    assert summary["hit_rate_5d"] == 0.0


def test_paper_replay_scores_and_stays_paper():
    inputs = load_fixture_phase3_inputs()
    report = replay_paper_book(
        brent_rows=inputs["brent_rows"],
        wti_rows=inputs["wti_rows"],
        inventory_rows=inputs["inventory_rows"],
    )
    assert report["live_orders"] is False
    assert report["process_stable"] is True
    assert report["assessment_scored"] is True
    assert report["n_days"] > 200
    assert report["paper"]["live_orders"] is False
    assert report["calibration"]["n_5d"] > 0
    assert isinstance(report["reviews"], list)


def test_phase3_modules_do_not_import_live_trading():
    root = Path(__file__).resolve().parents[1] / "energy" / "paper"
    for path in root.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "margin.trading" not in text
