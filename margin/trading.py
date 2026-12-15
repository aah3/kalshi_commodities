"""
margin/trading.py

Order placement and lifecycle orchestration (Phase 4).
Uses Phase 3 dry-run builder; live POST only after safety gates.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from logging_.structured_logger import logger
from margin.client import MarginApiError, MarginClient, MarginNotFoundError, MarketFacts
from margin.decimal_util import dec, fmt_decimal, to_decimal
from margin.orders import DryRunOrder, build_limit_order_dry_run
from margin.safety import (
    SafetyDecision,
    SafetyError,
    check_order_caps,
    evaluate_send_gates,
    open_notional_from_orders,
    position_abs_for_ticker,
)


@dataclass
class PlaceResult:
    sent: bool
    decision: SafetyDecision
    dry_run: DryRunOrder
    response: dict[str, Any] | None = None
    looked_up: dict[str, Any] | None = None
    error: str | None = None


@dataclass
class ReconcileReport:
    ticker: str | None
    open_orders: list[dict[str, Any]]
    fills: list[dict[str, Any]]
    positions: list[Any]
    settled_funds: Decimal | None
    available_balance: Decimal | None
    open_notional: Decimal
    position_abs: Decimal
    notes: list[str] = field(default_factory=list)


async def place_limit_order(
    client: MarginClient,
    facts: MarketFacts,
    *,
    side: str,
    quantity: Decimal | str | int,
    price: Decimal | str | int | float,
    send: bool = False,
    confirm_prod: bool = False,
    client_order_id: str | None = None,
    post_only: bool | None = True,
) -> PlaceResult:
    """
    Build (and optionally send) a limit order.

    On send timeout / unknown outcome: look up by client_order_id before any retry
    (this function itself never retries create).
    """
    dry = build_limit_order_dry_run(
        facts,
        side=side,
        quantity=quantity,
        price=price,
        client_order_id=client_order_id,
        post_only=post_only,
    )
    payload = dry.payload
    qty = dec(payload["count"])
    px = dec(payload["price"])

    decision = evaluate_send_gates(send=send, confirm_prod=confirm_prod)
    if not decision.allow_send:
        logger.info(
            "order dry-run (not sent)",
            ticker=facts.ticker,
            side=payload["side"],
            count=payload["count"],
            price=payload["price"],
            client_order_id=payload["client_order_id"],
        )
        return PlaceResult(sent=False, decision=decision, dry_run=dry)

    # Caps vs open book / position.
    # Docs mark status filter as deprecated; try resting then fall back to remaining_count>0.
    open_orders, _ = await client.list_orders(ticker=facts.ticker, status="resting")
    if not open_orders:
        all_orders, _ = await client.list_orders(ticker=facts.ticker)
        open_orders = [
            o for o in all_orders if (to_decimal(o.get("remaining_count")) or Decimal("0")) > 0
        ]
    positions = await client.get_positions(ticker=facts.ticker)
    check_order_caps(
        contracts=qty,
        price=px,
        open_notional=open_notional_from_orders(open_orders),
        position_abs=position_abs_for_ticker(positions, facts.ticker),
    )

    coid = payload["client_order_id"]
    logger.info(
        "order send starting",
        ticker=facts.ticker,
        side=payload["side"],
        count=payload["count"],
        price=payload["price"],
        client_order_id=coid,
        mode=decision.mode,
    )
    try:
        resp = await client.create_order(payload)
    except (asyncio.TimeoutError, TimeoutError) as exc:
        logger.warning(
            "order create timed out — looking up by client_order_id (no retry)",
            client_order_id=coid,
            error=str(exc),
        )
        found = await find_order_by_client_order_id(client, coid, ticker=facts.ticker)
        return PlaceResult(
            sent=found is not None,
            decision=decision,
            dry_run=dry,
            response=None,
            looked_up=found,
            error=f"timeout: {exc}",
        )
    except MarginApiError as exc:
        # 409 order_already_exists → look up existing
        if exc.status == 409:
            found = await find_order_by_client_order_id(client, coid, ticker=facts.ticker)
            logger.warning(
                "order create conflict — looked up client_order_id",
                client_order_id=coid,
                found=bool(found),
            )
            return PlaceResult(
                sent=found is not None,
                decision=decision,
                dry_run=dry,
                response=None,
                looked_up=found,
                error=str(exc),
            )
        raise

    logger.info(
        "order send ok",
        client_order_id=coid,
        order_id=resp.get("order_id") or (resp.get("order") or {}).get("order_id"),
        fill_count=resp.get("fill_count"),
        remaining_count=resp.get("remaining_count"),
    )
    return PlaceResult(sent=True, decision=decision, dry_run=dry, response=resp)


async def find_order_by_client_order_id(
    client: MarginClient,
    client_order_id: str,
    *,
    ticker: str | None = None,
) -> dict[str, Any] | None:
    """Scan list orders for a client_order_id (API has no direct filter)."""
    cursor = None
    for _ in range(20):
        orders, cursor = await client.list_orders(ticker=ticker, cursor=cursor, limit=200)
        for o in orders:
            if o.get("client_order_id") == client_order_id:
                return o
        if not cursor:
            break
    return None


async def cancel_one(
    client: MarginClient,
    order_id: str,
    *,
    send: bool = False,
    confirm_prod: bool = False,
    subaccount: int | None = None,
) -> dict[str, Any] | DryRunOrder:
    decision = evaluate_send_gates(
        send=send,
        confirm_prod=confirm_prod,
        allow_when_kill_switch=True,
    )
    if not decision.allow_send:
        logger.info("cancel dry-run", order_id=order_id)
        return DryRunOrder(
            endpoint=f"/trade-api/v2/margin/orders/{order_id}",
            method="DELETE",
            payload={"order_id": order_id, "subaccount": subaccount},
            side_input="cancel",
            warnings=("dry-run: pass --send to cancel",),
        )
    logger.info("cancel send", order_id=order_id)
    return await client.cancel_order(order_id, subaccount=subaccount)


async def cancel_all_for_ticker(
    client: MarginClient,
    ticker: str,
    *,
    send: bool = False,
    confirm_prod: bool = False,
) -> list[Any]:
    """Cancel resting orders for a ticker. Allowed even when kill-switch is active."""
    decision = evaluate_send_gates(
        send=send,
        confirm_prod=confirm_prod,
        allow_when_kill_switch=True,
    )
    orders, _ = await client.list_orders(ticker=ticker, status="resting")
    if not orders:
        all_orders, _ = await client.list_orders(ticker=ticker)
        orders = [
            o for o in all_orders if (to_decimal(o.get("remaining_count")) or Decimal("0")) > 0
        ]
    results: list[Any] = []
    if not decision.allow_send:
        logger.info(
            "cancel-all dry-run",
            ticker=ticker,
            would_cancel=len(orders),
        )
        for o in orders:
            results.append(
                {
                    "dry_run": True,
                    "order_id": o.get("order_id"),
                    "client_order_id": o.get("client_order_id"),
                    "remaining_count": o.get("remaining_count"),
                }
            )
        return results

    for o in orders:
        oid = o.get("order_id")
        if not oid:
            continue
        try:
            resp = await client.cancel_order(str(oid))
            logger.info("cancel-all canceled", order_id=oid, reduced_by=resp.get("reduced_by"))
            results.append(resp)
        except MarginApiError as exc:
            logger.error("cancel-all failed", order_id=oid, error=str(exc))
            results.append({"order_id": oid, "error": str(exc)})
    return results


async def reconcile(
    client: MarginClient,
    *,
    ticker: str | None = None,
) -> ReconcileReport:
    """Compare open orders / fills with positions and margin cash."""
    open_orders, _ = await client.list_orders(ticker=ticker, status="resting")
    if not open_orders:
        all_orders, _ = await client.list_orders(ticker=ticker)
        open_orders = [
            o for o in all_orders if (to_decimal(o.get("remaining_count")) or Decimal("0")) > 0
        ]
    fills, _ = await client.list_fills(ticker=ticker, limit=100)
    positions = await client.get_positions(ticker=ticker)
    balance = await client.get_balance(compute_available_balance=True)
    available = None
    if balance.subaccounts:
        available = balance.subaccounts[0].available_balance
    open_n = open_notional_from_orders(open_orders)
    pos_abs = position_abs_for_ticker(positions, ticker) if ticker else sum(
        (abs(to_decimal(getattr(p, "position", None)) or Decimal("0")) for p in positions),
        Decimal("0"),
    )
    notes: list[str] = []
    resting_contracts = sum(
        (to_decimal(o.get("remaining_count")) or Decimal("0") for o in open_orders),
        Decimal("0"),
    )
    notes.append(f"resting_orders={len(open_orders)} remaining_contracts={fmt_decimal(resting_contracts)}")
    notes.append(f"recent_fills_listed={len(fills)}")
    notes.append(f"positions={len(positions)} abs_contracts={fmt_decimal(pos_abs)}")
    notes.append(f"open_notional≈{fmt_decimal(open_n)}")
    if available is not None and open_n > available:
        notes.append("WARNING: open order notional exceeds available margin cash")
    return ReconcileReport(
        ticker=ticker,
        open_orders=open_orders,
        fills=fills,
        positions=positions,
        settled_funds=balance.settled_funds,
        available_balance=available,
        open_notional=open_n,
        position_abs=pos_abs,
        notes=notes,
    )
