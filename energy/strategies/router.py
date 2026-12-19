"""Choose a sleeve from regime + oil assessment. Never sends orders."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from energy.agents.schema import OilAssessment
from energy.features.regime import RegimeState
from energy.strategies.catalog import SLEEVES


@dataclass(frozen=True)
class RouteDecision:
    sleeve: str
    size_haircut: float
    horizon: str
    reason: str
    vetoed: bool = False

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["catalog"] = SLEEVES.get(self.sleeve, {})
        return payload


def route_strategy(
    regime: RegimeState,
    assessment: OilAssessment,
    *,
    session_open: bool = True,
    prices_ok: bool = True,
) -> RouteDecision:
    if not session_open:
        return RouteDecision("flat", 0.0, "any", "session closed")
    if not prices_ok:
        return RouteDecision("flat", 0.0, "any", "core prices missing or stale")

    confirming = bool(regime.spread_confirming or regime.tight)
    if regime.shock and (
        assessment.recommended_posture == "flat" or assessment.pricing_gap == "unclear"
    ):
        return RouteDecision("flat", 0.0, "event", "shock with unclear pricing gap", vetoed=True)

    haircut = 1.0
    if regime.shock:
        haircut = 0.35
    elif confirming:
        haircut = 0.7

    if not regime.shock and not confirming:
        return RouteDecision("flat", 0.0, "any", "quiet week without Brent-WTI confirmation")

    if assessment.recommended_posture == "relative_value" or (confirming and not regime.shock):
        return RouteDecision(
            "brent_wti_spread",
            haircut,
            SLEEVES["brent_wti_spread"]["horizon"],
            "Brent-WTI confirming; quiet tape uses relative value",
        )

    if assessment.recommended_posture == "long_prompt" and assessment.bias == "bullish":
        if regime.shock and assessment.pricing_gap != "underpriced_scarcity":
            return RouteDecision("flat", 0.0, "event", "shock without scarcity confirmation", vetoed=True)
        return RouteDecision(
            "slow_momentum",
            haircut,
            SLEEVES["slow_momentum"]["horizon"],
            "bullish prompt posture with Brent-WTI confirmation",
        )

    if assessment.recommended_posture == "fade_premium" and not regime.shock and not confirming:
        return RouteDecision(
            "slow_momentum",
            min(haircut, 0.5),
            SLEEVES["slow_momentum"]["horizon"],
            "fade overpriced premium only after confirmation fades",
        )

    return RouteDecision("flat", 0.0, "any", "no sleeve cleared the regime and assessment gates")
