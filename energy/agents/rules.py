"""Deterministic oil assessment used when no LLM is available."""

from __future__ import annotations

from energy.agents.schema import OilAssessment
from energy.data.snapshot import MarketSnapshot
from energy.features.regime import RegimeState

SHOCK_DOLLARS = 3.0


def assess_with_rules(snapshot: MarketSnapshot, regime: RegimeState) -> OilAssessment:
    drivers: list[str] = []
    risks: list[str] = []
    citations: list[str] = []

    if snapshot.brent and snapshot.brent.get("value") is not None:
        citations.append(f"FRED Brent {snapshot.brent['value']} on {snapshot.brent.get('date')}")
    if regime.brent_wti is not None:
        citations.append(f"Brent-WTI {regime.brent_wti:.2f}")
        drivers.append(f"Brent-WTI spread is {regime.brent_wti:.2f}")
    if regime.spread_change is not None:
        drivers.append(f"Brent-WTI daily change {regime.spread_change:.2f}")
    if regime.inventory_wow is not None:
        citations.append(f"US crude wow {regime.inventory_wow:.0f}")
        drivers.append(
            f"US commercial crude weekly change {regime.inventory_wow:.0f}; "
            "Phase 1 stocks did not confirm the Gulf shock"
        )
    if regime.news_shock_hits:
        drivers.append(f"{regime.news_shock_hits} shock-tagged headlines")
        citations.append("GDELT/news shock keywords")

    confirming = bool(regime.spread_confirming or regime.tight)
    bias = "neutral"
    pricing_gap = "unclear"
    posture = "flat"
    confidence = 0.35
    horizon = 5
    change = regime.brent_change
    down_shock = change is not None and change <= -SHOCK_DOLLARS
    up_shock = bool(regime.shock and (change is None or change > 0))

    if down_shock and confirming:
        bias = "neutral"
        pricing_gap = "unclear"
        posture = "flat"
        confidence = 0.4
        risks.append("Down shock while Brent-WTI still confirms a seaborne premium")
        drivers.append("Crash day with Brent-WTI confirmation still on")
    elif down_shock and not confirming:
        bias = "bearish"
        pricing_gap = "overpriced_premium"
        posture = "fade_premium"
        confidence = 0.45
        risks.append("Premium unwinds can reverse on a single tanker headline")
        drivers.append("Down shock after Brent-WTI confirmation faded")
    elif up_shock and confirming:
        bias = "bullish"
        pricing_gap = "underpriced_scarcity"
        posture = "long_prompt"
        confidence = 0.55
        drivers.append("Up shock with Brent-WTI confirmation; first jump can still be incomplete")
        risks.append("First headline jumps often reverse if flows are intact")
    elif regime.shock and not confirming:
        bias = "neutral"
        pricing_gap = "unclear"
        posture = "flat"
        confidence = 0.4
        risks.append("Shock without Brent-WTI confirmation")
    elif confirming and not regime.shock:
        bias = "neutral"
        pricing_gap = "unclear"
        posture = "relative_value"
        confidence = 0.45
        drivers.append("Quiet session with Brent-WTI still wide; prefer relative value over a fresh long")
        risks.append("Wide Brent-WTI can persist after the directional grind ends")
    else:
        drivers.append("Quiet tape without Brent-WTI confirmation")
        risks.append("No seaborne confirmation; stay flat")

    if snapshot.errors:
        risks.append("Snapshot errors: " + "; ".join(snapshot.errors[:4]))
        confidence = min(confidence, 0.3)
        if not snapshot.brent and not snapshot.venue_quotes.get("BRENT"):
            posture = "flat"
            bias = "neutral"
            pricing_gap = "unclear"

    invalidation = (
        "Flatten if Brent-WTI confirmation fails, freight/news intensity fades, "
        "or Brent reverses through the prior session range. US stock draws alone "
        "do not keep a long open."
    )
    summary = (
        f"Regime {regime.name}. Bias {bias}. Pricing gap {pricing_gap}. "
        f"Posture {posture}."
    )
    return OilAssessment(
        bias=bias,
        horizon_days=horizon,
        confidence=confidence,
        pricing_gap=pricing_gap,
        recommended_posture=posture,
        drivers=drivers or ["insufficient confirming data"],
        risks=risks or ["gap risk around geopolitical headlines"],
        invalidation=invalidation,
        citations=citations,
        summary=summary,
        source="rules",
        regime=regime.name,
    )
