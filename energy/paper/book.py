"""Paper book for the routed sleeve. Fills stay in research; never live."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from energy.paper.store import paper_state_path, read_json, write_json
from energy.research.costs import CostModel, D

_ZERO = Decimal("0")
_BPS = Decimal("10000")


def empty_book() -> dict[str, Any]:
    return {
        "position_brent": "0",
        "position_wti": "0",
        "cash": "0",
        "realized_pnl": "0",
        "fees": "0",
        "shortfall": "0",
        "fills": [],
        "marks": {},
        "live_orders": False,
    }


def load_book() -> dict[str, Any]:
    return read_json(paper_state_path()) or empty_book()


def save_book(book: dict[str, Any]) -> str:
    return str(write_json(paper_state_path(), book))


def target_from_route(
    briefing: dict[str, Any],
    *,
    costs: CostModel | None = None,
    friday_flatten: bool = True,
) -> dict[str, Decimal]:
    cfg = costs or CostModel()
    route = briefing.get("route") or {}
    sleeve = str(route.get("sleeve") or "flat")
    haircut = D(route.get("size_haircut") or 0)
    unit = cfg.unit_barrels * haircut
    date = str(briefing.get("date") or "")
    if friday_flatten and _is_friday(date):
        return {"brent": _ZERO, "wti": _ZERO, "reason": "friday_flatten"}
    if sleeve == "flat" or haircut <= 0:
        return {"brent": _ZERO, "wti": _ZERO, "reason": route.get("reason") or "flat"}
    if sleeve == "brent_wti_spread":
        snap = briefing.get("snapshot") or {}
        brent = _px(snap.get("brent"))
        wti = _px(snap.get("wti"))
        if brent is None or wti is None:
            return {"brent": _ZERO, "wti": _ZERO, "reason": "spread_prices_missing"}
        # Long the cheap leg. Positive Brent-WTI means Brent is rich.
        if brent - wti >= 0:
            return {"brent": -unit, "wti": unit, "reason": "paper_short_rich_brent"}
        return {"brent": unit, "wti": -unit, "reason": "paper_long_cheap_brent"}
    if sleeve == "inventory_surprise":
        wow = _inventory_wow(briefing)
        if wow is None:
            return {"brent": _ZERO, "wti": _ZERO, "reason": "inventory_wow_missing"}
        if wow <= Decimal("-4000"):
            return {"brent": unit, "wti": _ZERO, "reason": "paper_inventory_draw_long"}
        if wow >= Decimal("4000"):
            return {"brent": -unit, "wti": _ZERO, "reason": "paper_inventory_build_short"}
        return {"brent": _ZERO, "wti": _ZERO, "reason": "inventory_inside_band"}
    # Directional sleeves use the expert bias.
    bias = str((briefing.get("assessment") or {}).get("bias") or "neutral")
    if bias == "bullish":
        return {"brent": unit, "wti": _ZERO, "reason": f"paper_{sleeve}_long"}
    if bias == "bearish":
        return {"brent": -unit, "wti": _ZERO, "reason": f"paper_{sleeve}_short"}
    return {"brent": _ZERO, "wti": _ZERO, "reason": "neutral_bias_flat"}


def apply_briefing(
    book: dict[str, Any],
    briefing: dict[str, Any],
    *,
    costs: CostModel | None = None,
) -> dict[str, Any]:
    cfg = costs or CostModel()
    snap = briefing.get("snapshot") or {}
    brent_mid = _px(snap.get("brent")) or _quote_mid(snap, "BRENT")
    wti_mid = _px(snap.get("wti")) or _quote_mid(snap, "WTI")
    targets = target_from_route(briefing, costs=cfg)
    book = dict(book)
    fills = list(book.get("fills") or [])
    if brent_mid is not None:
        fills.extend(_rebalance(book, "brent", D(book.get("position_brent") or 0), targets["brent"], brent_mid, cfg, briefing))
    if wti_mid is not None:
        fills.extend(_rebalance(book, "wti", D(book.get("position_wti") or 0), targets["wti"], wti_mid, cfg, briefing))
    book["fills"] = fills
    book["marks"] = {
        "date": briefing.get("date"),
        "brent": None if brent_mid is None else str(brent_mid),
        "wti": None if wti_mid is None else str(wti_mid),
    }
    book["equity"] = str(_equity(book, brent_mid, wti_mid))
    book["live_orders"] = False
    book["last_route"] = briefing.get("route")
    return book


def _rebalance(
    book: dict[str, Any],
    leg: str,
    current: Decimal,
    target: Decimal,
    mid: Decimal,
    costs: CostModel,
    briefing: dict[str, Any],
) -> list[dict[str, Any]]:
    delta = target - current
    if delta == 0:
        book[f"position_{leg}"] = str(current)
        return []
    side = "buy" if delta > 0 else "sell"
    half = mid * (costs.half_spread_bps / _BPS)
    fill_px = mid + half if side == "buy" else mid - half
    qty = abs(delta)
    fee = qty * abs(fill_px) * costs.taker_fee_rate
    shortfall = qty * half
    cash = D(book.get("cash") or 0)
    signed = qty if side == "sell" else -qty
    cash += signed * fill_px - fee
    book["cash"] = str(cash)
    book[f"position_{leg}"] = str(target)
    book["fees"] = str(D(book.get("fees") or 0) + fee)
    book["shortfall"] = str(D(book.get("shortfall") or 0) + shortfall)
    return [
        {
            "date": briefing.get("date"),
            "leg": leg,
            "side": side,
            "quantity": str(qty),
            "decision_mid": str(mid),
            "fill_price": str(fill_px),
            "fee": str(fee),
            "shortfall": str(shortfall),
            "reason": briefing.get("route", {}).get("reason"),
        }
    ]


def _equity(book: dict[str, Any], brent: Decimal | None, wti: Decimal | None) -> Decimal:
    equity = D(book.get("cash") or 0)
    if brent is not None:
        equity += D(book.get("position_brent") or 0) * brent
    if wti is not None:
        equity += D(book.get("position_wti") or 0) * wti
    return equity


def _px(block: dict[str, Any] | None) -> Decimal | None:
    if not block or block.get("value") is None:
        return None
    return D(block["value"])


def _quote_mid(snapshot: dict[str, Any], symbol: str) -> Decimal | None:
    quote = (snapshot.get("venue_quotes") or {}).get(symbol) or {}
    if quote.get("mid") is None:
        return None
    mid = D(quote["mid"])
    if mid < Decimal("5"):
        return mid / Decimal("0.01")
    return mid


def _inventory_wow(briefing: dict[str, Any]) -> Decimal | None:
    snap = briefing.get("snapshot") or {}
    crude = ((snap.get("inventories") or {}).get("series") or {}).get("us_crude_ex_spr") or {}
    if crude.get("wow_change") is None:
        return None
    return D(crude["wow_change"])


def _is_friday(date: str) -> bool:
    try:
        return datetime.strptime(date[:10], "%Y-%m-%d").weekday() == 4
    except ValueError:
        return False
