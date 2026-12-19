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

    if assessment.recommended_posture == "flat" or assessment.pricing_gap == "unclear":
        if regime.shock:
            return RouteDecision("flat", 0.0, "event", "shock with unclear pricing gap", vetoed=True)

    haircut = 1.0
    if regime.shock:
        haircut = 0.35
    elif regime.tight:
        haircut = 0.7

    if assessment.recommended_posture == "relative_value" or (
        regime.brent_wti is not None and abs(regime.brent_wti) >= 8 and not regime.shock
    ):
        return RouteDecision(
            "brent_wti_spread",
            haircut,
            SLEEVES["brent_wti_spread"]["horizon"],
            "Brent-WTI stretched or expert asked for relative value",
        )

    if assessment.recommended_posture == "long_prompt" and assessment.bias == "bullish":
        if regime.shock and assessment.pricing_gap != "underpriced_scarcity":
            return RouteDecision("flat", 0.0, "event", "shock without scarcity confirmation", vetoed=True)
        return RouteDecision(
            "slow_momentum",
            haircut,
            SLEEVES["slow_momentum"]["horizon"],
            "bullish prompt posture with confirming regime",
        )

    if assessment.recommended_posture == "fade_premium" and not regime.shock:
        return RouteDecision(
            "slow_momentum",
            min(haircut, 0.5),
            SLEEVES["slow_momentum"]["horizon"],
            "fade overpriced premium only outside shock regime",
        )

    if regime.inventory_wow is not None and abs(regime.inventory_wow) >= 4000 and not regime.shock:
        return RouteDecision(
            "inventory_surprise",
            0.5,
            SLEEVES["inventory_surprise"]["horizon"],
            "large weekly crude stock change",
        )

    return RouteDecision("flat", 0.0, "any", "no sleeve cleared the regime and assessment gates")
