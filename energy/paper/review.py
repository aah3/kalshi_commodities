"""Human review log for wrong expert calls. Never sends orders."""

from __future__ import annotations

from typing import Any

from energy.paper.store import append_review, read_reviews


def review_from_score(score: dict[str, Any], briefing: dict[str, Any] | None = None) -> dict[str, Any] | None:
    if not score.get("wrong"):
        return None
    assessment = (briefing or {}).get("assessment") or {}
    why = (
        f"{score.get('bias')} bias missed the next move: "
        f"1d={score.get('brent_1d')} 5d={score.get('brent_5d')}"
    )
    return {
        "date": score.get("date"),
        "bias": score.get("bias"),
        "pricing_gap": assessment.get("pricing_gap"),
        "sleeve": ((briefing or {}).get("route") or {}).get("sleeve"),
        "brent_1d": score.get("brent_1d"),
        "brent_5d": score.get("brent_5d"),
        "why": why,
        "reviewer": "auto",
        "notes": "",
        "invalidation": assessment.get("invalidation"),
    }


def record_review(entry: dict[str, Any]) -> str:
    return str(append_review(entry))


def add_human_note(*, date: str, notes: str, reviewer: str = "human") -> dict[str, Any]:
    entry = {
        "date": date,
        "reviewer": reviewer,
        "notes": notes,
        "why": "human review",
    }
    record_review(entry)
    return entry


def load_review_log() -> list[dict[str, Any]]:
    return read_reviews()
