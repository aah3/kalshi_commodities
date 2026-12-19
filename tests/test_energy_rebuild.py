"""Rebuilt expert and quiet-week sleeve rules. No network."""

from __future__ import annotations

from energy.agents.oil_expert import assess_oil
from energy.data.snapshot import MarketSnapshot, load_offline_snapshot
from energy.features.regime import detect_regime
from energy.strategies.router import route_strategy


def _snap(**overrides) -> MarketSnapshot:
    payload = load_offline_snapshot().to_dict()
    payload.update(overrides)
    return MarketSnapshot(**payload)


def test_inventory_draw_alone_does_not_confirm_tightness():
    snap = _snap(
        brent={"series": "DCOILBRENTEU", "date": "2026-06-10", "value": 80.0, "change": 0.4},
        wti={"series": "DCOILWTICO", "date": "2026-06-10", "value": 76.0, "change": 0.3},
        inventories={"available": True, "series": {"us_crude_ex_spr": {"wow_change": -3500}}},
        news={"available": False, "articles": []},
    )
    regime = detect_regime(snap)
    assert not regime.shock
    assert not regime.tight
    assert not regime.spread_confirming
    assessment = assess_oil(snap, regime, use_llm=False)
    assert assessment.bias == "neutral"
    assert assessment.recommended_posture == "flat"
    decision = route_strategy(regime, assessment)
    assert decision.sleeve == "flat"
    assert "quiet" in decision.reason


def test_up_shock_needs_brent_wti_confirmation():
    snap = _snap(
        brent={"series": "DCOILBRENTEU", "date": "2026-03-02", "value": 77.24, "change": 5.92},
        wti={"series": "DCOILWTICO", "date": "2026-03-02", "value": 73.50, "change": 4.80},
        inventories={"available": True, "series": {"us_crude_ex_spr": {"wow_change": 3800}}},
        news={"available": False, "articles": []},
    )
    regime = detect_regime(snap)
    assert regime.shock
    assert not regime.spread_confirming
    assessment = assess_oil(snap, regime, use_llm=False)
    assert assessment.bias == "neutral"
    assert assessment.pricing_gap == "unclear"
    assert route_strategy(regime, assessment).sleeve == "flat"


def test_confirmed_up_shock_stays_underpriced_even_if_stocks_build():
    snap = load_offline_snapshot()
    regime = detect_regime(snap)
    assessment = assess_oil(snap, regime, use_llm=False)
    assert regime.spread_confirming
    assert assessment.bias == "bullish"
    assert assessment.pricing_gap == "underpriced_scarcity"
    assert route_strategy(regime, assessment).sleeve == "slow_momentum"


def test_quiet_wide_spread_routes_relative_value():
    snap = _snap(
        brent={"series": "DCOILBRENTEU", "date": "2026-05-20", "value": 90.0, "change": 0.4},
        wti={"series": "DCOILWTICO", "date": "2026-05-20", "value": 80.0, "change": 0.2},
        inventories={"available": True, "series": {"us_crude_ex_spr": {"wow_change": -500}}},
        news={"available": False, "articles": []},
    )
    regime = detect_regime(snap)
    assert not regime.shock
    assert regime.spread_confirming
    assessment = assess_oil(snap, regime, use_llm=False)
    assert assessment.recommended_posture == "relative_value"
    decision = route_strategy(regime, assessment)
    assert decision.sleeve == "brent_wti_spread"
