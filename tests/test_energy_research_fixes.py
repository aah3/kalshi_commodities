"""Fixes for Phase 1-4 research bugs. No network."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from energy.agents.oil_expert import assess_oil
from energy.data.eia_hist import parse_eia_hist_html
from energy.data.snapshot import MarketSnapshot, load_offline_snapshot
from energy.features.regime import detect_regime
from energy.paper.book import target_from_route
from energy.paper.briefing import build_briefing
from energy.strategies.router import route_strategy

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "energy"


def _snap(**overrides) -> MarketSnapshot:
    base = load_offline_snapshot()
    payload = base.to_dict()
    payload.update(overrides)
    return MarketSnapshot(**payload)


def test_down_shock_with_tightness_is_not_bullish():
    snap = _snap(
        brent={"series": "DCOILBRENTEU", "date": "2026-04-08", "value": 122.11, "change": -16.1},
        wti={"series": "DCOILWTICO", "date": "2026-04-08", "value": 96.17, "change": -18.41},
        news={"available": False, "articles": []},
    )
    regime = detect_regime(snap)
    assert regime.shock
    assert regime.tight
    assessment = assess_oil(snap, regime, use_llm=False)
    assert assessment.bias != "bullish"
    assert assessment.recommended_posture == "flat"
    decision = route_strategy(regime, assessment)
    assert decision.sleeve == "flat"


def test_down_shock_without_tightness_is_bearish():
    snap = _snap(
        brent={"series": "DCOILBRENTEU", "date": "2026-03-10", "value": 80.0, "change": -4.5},
        wti={"series": "DCOILWTICO", "date": "2026-03-10", "value": 76.0, "change": -3.0},
        inventories={"available": True, "series": {"us_crude_ex_spr": {"wow_change": 500}}},
        news={"available": False, "articles": []},
    )
    regime = detect_regime(snap)
    assert regime.shock
    assert not regime.tight
    assessment = assess_oil(snap, regime, use_llm=False)
    assert assessment.bias == "bearish"
    assert assessment.recommended_posture == "fade_premium"


def test_regime_converts_kalshi_contract_quotes_to_barrels():
    snap = MarketSnapshot(
        asof_utc="2026-12-18T21:00:00Z",
        venue="kalshi",
        venue_quotes={
            "BRENT": {"mid": 0.89},
            "WTI": {"mid": 0.81},
        },
    )
    regime = detect_regime(snap)
    assert regime.brent_wti == 8.0
    assert regime.tight


def test_inventory_surprise_paper_trades_the_stock_change():
    briefing = build_briefing(load_offline_snapshot(), use_llm=False)
    briefing["date"] = "2026-12-17"
    briefing["route"] = {"sleeve": "inventory_surprise", "size_haircut": 0.5, "reason": "large weekly crude stock change"}
    briefing["snapshot"]["inventories"]["series"]["us_crude_ex_spr"]["wow_change"] = -4200
    targets = target_from_route(briefing)
    assert targets["brent"] == Decimal("5.0")
    briefing["snapshot"]["inventories"]["series"]["us_crude_ex_spr"]["wow_change"] = 4200
    targets = target_from_route(briefing)
    assert targets["brent"] == Decimal("-5.0")


def test_parse_eia_export_hist_fixture():
    html = (FIXTURES / "eia_wcrexus2_sample.html").read_text(encoding="utf-8")
    rows = parse_eia_hist_html(html, year=2026, series="WCREXUS2", units="MBBL/D")
    assert rows[0]["series"] == "WCREXUS2"
    assert rows[0]["value"] == 3434.0
    assert rows[-1]["period"] == "2026-04-10"
