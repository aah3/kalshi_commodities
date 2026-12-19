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
    if regime.inventory_wow is not None:
        citations.append(f"US crude wow {regime.inventory_wow:.0f}")
        drivers.append(f"US commercial crude weekly change {regime.inventory_wow:.0f}")
    if regime.news_shock_hits:
        drivers.append(f"{regime.news_shock_hits} shock-tagged headlines")
        citations.append("GDELT/news shock keywords")

    bias = "neutral"
    pricing_gap = "unclear"
    posture = "flat"
    confidence = 0.35
    horizon = 5
    change = regime.brent_change
    down_shock = change is not None and change <= -SHOCK_DOLLARS

    if down_shock and regime.tight:
        bias = "neutral"
        pricing_gap = "unclear"
        posture = "flat"
        confidence = 0.4
        risks.append("Down shock while tightness proxies are still on")
        drivers.append("Crash day with Brent-WTI or inventory tightness still present")
    elif down_shock and not regime.tight:
        bias = "bearish"
        pricing_gap = "overpriced_premium"
        posture = "fade_premium"
        confidence = 0.45
        risks.append("Premium unwinds can reverse on a single tanker headline")
        drivers.append("Down shock without confirming tightness")
    elif regime.shock and regime.tight:
        bias = "bullish"
        pricing_gap = "underpriced_scarcity"
        posture = "long_prompt"
        confidence = 0.55
        drivers.append("Shock headlines coincide with tightness proxies")
        risks.append("First headline jumps often reverse if flows are intact")
    elif regime.shock and not regime.tight:
        bias = "neutral"
        pricing_gap = "unclear"
        posture = "flat"
        confidence = 0.4
        risks.append("Shock without confirming inventories or diffs")
    elif regime.tight and (change or 0) > 0:
        bias = "bullish"
        pricing_gap = "underpriced_scarcity"
        posture = "long_prompt"
        confidence = 0.5
    elif change is not None and change <= -SHOCK_DOLLARS and not regime.tight:
        bias = "bearish"
        pricing_gap = "overpriced_premium"
        posture = "fade_premium"
        confidence = 0.45
        risks.append("Premium unwinds can reverse on a single tanker headline")
    elif regime.brent_wti is not None and abs(regime.brent_wti) >= 8:
        posture = "relative_value"
        pricing_gap = "unclear"
        confidence = 0.4

    if snapshot.errors:
        risks.append("Snapshot errors: " + "; ".join(snapshot.errors[:4]))
        confidence = min(confidence, 0.3)
        if not snapshot.brent and not snapshot.venue_quotes.get("BRENT"):
            posture = "flat"
            bias = "neutral"
            pricing_gap = "unclear"

    invalidation = (
        "Flatten if physical confirmation fails, freight/news intensity fades, "
        "or Brent reverses through the prior session range."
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
