"""Compare paper fills with the Phase 2 cost model. Live fills stay absent."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from energy.research.costs import CostModel, D

_BPS = Decimal("10000")


def compare_paper_to_model(
    book: dict[str, Any],
    *,
    costs: CostModel | None = None,
) -> dict[str, Any]:
    cfg = costs or CostModel()
    rows: list[dict[str, Any]] = []
    matched = 0
    for fill in book.get("fills") or []:
        mid = D(fill["decision_mid"])
        qty = D(fill["quantity"])
        side = str(fill["side"])
        half = mid * (cfg.half_spread_bps / _BPS)
        model_px = mid + half if side == "buy" else mid - half
        model_fee = qty * abs(model_px) * cfg.taker_fee_rate
        model_shortfall = qty * half
        paper_px = D(fill["fill_price"])
        paper_fee = D(fill["fee"])
        paper_shortfall = D(fill["shortfall"])
        ok = paper_px == model_px and paper_fee == model_fee and paper_shortfall == model_shortfall
        if ok:
            matched += 1
        rows.append(
            {
                "date": fill.get("date"),
                "leg": fill.get("leg"),
                "side": side,
                "paper_fill": str(paper_px),
                "model_fill": str(model_px),
                "paper_shortfall": str(paper_shortfall),
                "model_shortfall": str(model_shortfall),
                "match": ok,
            }
        )
    n = len(rows)
    return {
        "n_paper_fills": n,
        "n_matched": matched,
        "paper_matches_model": n > 0 and matched == n,
        "live_fills": [],
        "live_vs_paper": "unavailable",
        "live_orders": False,
        "mismatch_sample": [row for row in rows if not row["match"]][:10],
        "sample": rows[:3],
    }
