"""Turn a routed briefing into tiny Kalshi dry-run intents. Never sends."""

from __future__ import annotations

from decimal import Decimal, ROUND_DOWN
from typing import Any

import config
from energy.paper.book import target_from_route
from energy.research.costs import CostModel, D
from energy.venues.kalshi import KALSHI_SYMBOLS
from margin.safety import SafetyError, check_order_caps

CONTRACT_SIZE = Decimal("0.01")  # API contract = 0.01 barrel on prod energy SCM
_ZERO = Decimal("0")
_ONE = Decimal("1")


def build_intents(
    briefing: dict[str, Any],
    *,
    current_brent: Decimal | None = None,
    current_wti: Decimal | None = None,
    costs: CostModel | None = None,
) -> dict[str, Any]:
    cfg = costs or CostModel()
    paper_targets = target_from_route(briefing, costs=cfg)
    snap = briefing.get("snapshot") or {}
    intents: list[dict[str, Any]] = []
    for leg, symbol in (("brent", "BRENT"), ("wti", "WTI")):
        target_barrels = D(paper_targets[leg])
        current_barrels = current_brent if leg == "brent" else current_wti
        if current_barrels is None:
            current_barrels = _ZERO
        px = _contract_price(snap, symbol, leg)
        if px is None:
            continue
        paper_contracts = _barrels_to_contracts(target_barrels)
        current_contracts = _barrels_to_contracts(current_barrels)
        live_target = _clip_contracts(paper_contracts, px)
        delta = live_target - current_contracts
        if delta == 0:
            continue
        side = "buy" if delta > 0 else "sell"
        qty = abs(delta)
        flatten = abs(live_target) < abs(current_contracts) or live_target == 0
        intent = {
            "leg": leg,
            "symbol": symbol,
            "ticker": KALSHI_SYMBOLS[symbol],
            "side": side,
            "quantity": str(qty),
            "price": str(px),
            "notional": str((qty * px).quantize(Decimal("0.0001"))),
            "paper_target_barrels": str(target_barrels),
            "paper_target_contracts": str(paper_contracts),
            "live_target_contracts": str(live_target),
            "flatten": flatten,
            "reason": paper_targets.get("reason"),
            "dry_run": True,
        }
        cap_error = _cap_error(qty, px)
        intent["within_caps"] = cap_error is None
        if cap_error:
            intent["cap_error"] = cap_error
        intents.append(intent)
    return {
        "date": briefing.get("date"),
        "sleeve": (briefing.get("route") or {}).get("sleeve"),
        "paper_reason": paper_targets.get("reason"),
        "intents": intents,
        "live_orders": False,
        "contract_size": str(CONTRACT_SIZE),
        "caps": {
            "max_notional_per_order_usd": str(config.MAX_NOTIONAL_PER_ORDER_USD),
            "max_total_open_notional_usd": str(config.MAX_TOTAL_OPEN_NOTIONAL_USD),
            "max_position_abs_contracts": str(config.MAX_POSITION_ABS_CONTRACTS),
        },
    }


def _contract_price(snapshot: dict[str, Any], symbol: str, leg: str) -> Decimal | None:
    quote = (snapshot.get("venue_quotes") or {}).get(symbol) or {}
    if quote.get("mid") is not None:
        return D(quote["mid"])
    block = snapshot.get(leg) or {}
    if block.get("value") is None:
        return None
    return (D(block["value"]) * CONTRACT_SIZE).quantize(Decimal("0.0001"))


def _barrels_to_contracts(barrels: Decimal) -> Decimal:
    if CONTRACT_SIZE == 0:
        return _ZERO
    return (barrels / CONTRACT_SIZE).quantize(_ONE, rounding=ROUND_DOWN)


def _clip_contracts(paper_contracts: Decimal, price: Decimal) -> Decimal:
    if paper_contracts == 0 or price <= 0:
        return _ZERO
    sign = _ONE if paper_contracts > 0 else -_ONE
    max_order = D(config.MAX_NOTIONAL_PER_ORDER_USD)
    max_open = D(config.MAX_TOTAL_OPEN_NOTIONAL_USD)
    max_pos = D(config.MAX_POSITION_ABS_CONTRACTS)
    by_order = (max_order / price).quantize(_ONE, rounding=ROUND_DOWN)
    by_open = (max_open / price).quantize(_ONE, rounding=ROUND_DOWN)
    allowed = min(abs(paper_contracts), by_order, by_open, max_pos)
    if allowed < _ONE:
        return _ZERO
    return sign * allowed


def _cap_error(quantity: Decimal, price: Decimal) -> str | None:
    try:
        check_order_caps(contracts=quantity, price=price)
    except SafetyError as exc:
        return str(exc)
    return None
