"""
margin/safety.py

Phase 4 safety gates for live order sends.
Default is dry-run; production requires layered confirmation.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

import config
from margin.decimal_util import dec, to_decimal
from risk.kill_switch_alert import read_kill_switch_alert


class SafetyError(RuntimeError):
    """Raised when a live send is refused by a safety gate."""


@dataclass(frozen=True)
class SafetyDecision:
    allow_send: bool
    mode: str  # "dry-run" | "demo-send" | "prod-send"
    reasons: tuple[str, ...]


def kill_switch_active() -> bool:
    return read_kill_switch_alert() is not None


def evaluate_send_gates(
    *,
    send: bool,
    confirm_prod: bool = False,
    allow_when_kill_switch: bool = False,
) -> SafetyDecision:
    """
    Decide whether a write may proceed.

    - send=False → dry-run (always allowed for building/printing)
    - kill switch active → refuse new orders (cancel-all callers pass allow_when_kill_switch)
    - production → require confirm_prod and KALSHI_ALLOW_PROD_ORDERS=1
    """
    reasons: list[str] = []
    if not send:
        return SafetyDecision(allow_send=False, mode="dry-run", reasons=("default dry-run (pass --send to submit)",))

    if kill_switch_active() and not allow_when_kill_switch:
        raise SafetyError(
            "kill-switch sentinel is active — refusing new orders. "
            f"Clear {config.DB_PATH.rsplit('.', 1)[0]}.kill_switch_alert.json after review. "
            "cancel-all remains allowed."
        )

    if config.IS_PRODUCTION:
        if not confirm_prod:
            raise SafetyError(
                "production send refused: pass --confirm-prod "
                "(and set KALSHI_ALLOW_PROD_ORDERS=1)"
            )
        if not config.ALLOW_PROD_ORDERS:
            raise SafetyError(
                "production send refused: set env KALSHI_ALLOW_PROD_ORDERS=1 "
                "in addition to --send --confirm-prod"
            )
        return SafetyDecision(allow_send=True, mode="prod-send", reasons=tuple(reasons))

    return SafetyDecision(allow_send=True, mode="demo-send", reasons=tuple(reasons))


def check_order_caps(
    *,
    contracts: Decimal | str,
    price: Decimal | str,
    open_notional: Decimal | str | None = None,
    position_abs: Decimal | str | None = None,
) -> None:
    """Refuse if order or portfolio would exceed configured caps."""
    qty = abs(dec(contracts))
    px = abs(dec(price))
    notional = qty * px
    max_order = Decimal(str(config.MAX_NOTIONAL_PER_ORDER_USD))
    if notional > max_order:
        raise SafetyError(
            f"order notional {notional} exceeds MAX_NOTIONAL_PER_ORDER_USD={max_order}"
        )

    if open_notional is not None:
        total = abs(dec(open_notional)) + notional
        max_open = Decimal(str(config.MAX_TOTAL_OPEN_NOTIONAL_USD))
        if total > max_open:
            raise SafetyError(
                f"open notional {total} would exceed "
                f"MAX_TOTAL_OPEN_NOTIONAL_USD={max_open}"
            )

    if position_abs is not None:
        # Worst-case: long order adds to abs position (conservative).
        projected = abs(dec(position_abs)) + qty
        max_pos = Decimal(str(config.MAX_POSITION_ABS_CONTRACTS))
        if projected > max_pos:
            raise SafetyError(
                f"projected |position| {projected} exceeds "
                f"MAX_POSITION_ABS_CONTRACTS={max_pos}"
            )


def open_notional_from_orders(orders: list[dict]) -> Decimal:
    total = Decimal("0")
    for o in orders:
        rem = to_decimal(o.get("remaining_count")) or Decimal("0")
        px = to_decimal(o.get("price")) or Decimal("0")
        if rem > 0:
            total += abs(rem * px)
    return total


def position_abs_for_ticker(positions: list, ticker: str) -> Decimal:
    total = Decimal("0")
    for p in positions:
        t = getattr(p, "market_ticker", None) or (p.get("market_ticker") if isinstance(p, dict) else None)
        if t != ticker:
            continue
        qty = getattr(p, "position", None)
        if qty is None and isinstance(p, dict):
            qty = p.get("position")
        total += abs(to_decimal(qty) or Decimal("0"))
    return total
