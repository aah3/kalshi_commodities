"""Structured oil assessment. Agents fill this; they never emit orders."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Bias = Literal["bullish", "bearish", "neutral"]
PricingGap = Literal[
    "underpriced_scarcity",
    "fully_priced",
    "overpriced_premium",
    "unclear",
]
Posture = Literal["flat", "long_prompt", "fade_premium", "relative_value"]


@dataclass
class OilAssessment:
    bias: Bias
    horizon_days: int
    confidence: float
    pricing_gap: PricingGap
    recommended_posture: Posture
    drivers: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    invalidation: str = ""
    citations: list[str] = field(default_factory=list)
    summary: str = ""
    source: str = "rules"
    regime: str = "quiet"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
