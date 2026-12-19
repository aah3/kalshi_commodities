"""Oil expert: rules always, Strands LLM when keys and package exist."""

from __future__ import annotations

import json
from typing import Any

from energy.agents.models import ModelUnavailable, build_model, resolve_provider, strands_available
from energy.agents.news import tag_articles
from energy.agents.rules import assess_with_rules
from energy.agents.schema import OilAssessment
from energy.data.snapshot import MarketSnapshot
from energy.features.regime import RegimeState, detect_regime

SYSTEM_PROMPT = """You are an oil-market analyst for a research trading framework.
Use only the supplied snapshot, regime, and tagged headlines.
Do not invent inventory, freight, or price numbers.
Do not recommend order sizes or send trades.
Return JSON only with keys:
bias, horizon_days, confidence, pricing_gap, recommended_posture,
drivers, risks, invalidation, citations, summary.
bias is bullish|bearish|neutral.
pricing_gap is underpriced_scarcity|fully_priced|overpriced_premium|unclear.
recommended_posture is flat|long_prompt|fade_premium|relative_value.
If evidence conflicts, use unclear and flat.
The 2026 Iran shock lesson: a first price jump can still leave scarcity under-priced
if Brent-WTI keeps widening. US crude stocks did not confirm that shock.
A quiet tape without Brent-WTI confirmation stays flat. Do not treat a US
inventory draw as Gulf scarcity.
"""


def assess_oil(
    snapshot: MarketSnapshot,
    regime: RegimeState | None = None,
    *,
    use_llm: bool = True,
) -> OilAssessment:
    state = regime or detect_regime(snapshot)
    baseline = assess_with_rules(snapshot, state)
    if not use_llm:
        return baseline
    if not strands_available() or resolve_provider() is None:
        return baseline
    try:
        return _assess_with_llm(snapshot, state, baseline)
    except (ModelUnavailable, Exception):
        return baseline


def _assess_with_llm(
    snapshot: MarketSnapshot,
    regime: RegimeState,
    baseline: OilAssessment,
) -> OilAssessment:
    from strands import Agent

    articles = tag_articles((snapshot.news or {}).get("articles") or [])
    payload = {
        "snapshot": snapshot.to_dict(),
        "regime": regime.to_dict(),
        "tagged_headlines": articles[:12],
        "rules_baseline": baseline.to_dict(),
    }
    agent = Agent(model=build_model(), system_prompt=SYSTEM_PROMPT, callback_handler=None)
    result = agent(json.dumps(payload, default=str))
    text = str(result)
    data = _extract_json(text)
    return OilAssessment(
        bias=data.get("bias", baseline.bias),
        horizon_days=int(data.get("horizon_days", baseline.horizon_days)),
        confidence=float(data.get("confidence", baseline.confidence)),
        pricing_gap=data.get("pricing_gap", baseline.pricing_gap),
        recommended_posture=data.get("recommended_posture", baseline.recommended_posture),
        drivers=list(data.get("drivers") or baseline.drivers),
        risks=list(data.get("risks") or baseline.risks),
        invalidation=str(data.get("invalidation") or baseline.invalidation),
        citations=list(data.get("citations") or baseline.citations),
        summary=str(data.get("summary") or baseline.summary),
        source="llm",
        regime=regime.name,
    )


def _extract_json(text: str) -> dict[str, Any]:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("LLM assessment did not contain JSON")
    return json.loads(text[start : end + 1])
