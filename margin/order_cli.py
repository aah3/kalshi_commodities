"""
margin/order_cli.py

Phase 4 order CLI commands (separate module for clean merges with recorder work).
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from credentials.credential_manager import CredentialManager
from credentials.env_credentials import CredentialError
from margin.client import MarginApiError, MarginClient, MarginNotFoundError
from margin.display import format_dry_run
from margin.orders import DryRunError, DryRunOrder, assert_no_submit
from margin.safety import SafetyError
from margin.trading import (
    cancel_all_for_ticker,
    cancel_one,
    place_limit_order,
    reconcile,
)


def _load_creds() -> CredentialManager:
    return CredentialManager()


async def _enabled(client: MarginClient) -> int | None:
    import config

    try:
        enabled = await client.get_enabled()
    except MarginApiError as exc:
        print(f"error: could not check margin enabled: {exc}", file=sys.stderr)
        return 1
    if not enabled:
        print(
            "error: margin trading is not enabled "
            f"(env={config.ENV}, host={config.MARGIN_REST_BASE})",
            file=sys.stderr,
        )
        return 1
    return None


def register_order_parsers(sub: Any) -> None:
    """Add order lifecycle subcommands to an argparse subparsers object."""
    place = sub.add_parser(
        "place",
        help="Place limit order (dry-run by default; requires --send to submit)",
    )
    place.add_argument("ticker")
    place.add_argument("--side", required=True, choices=("buy", "sell", "bid", "ask"))
    place.add_argument("--quantity", required=True, help="API contract count")
    place.add_argument("--price", required=True, help="Limit $/API contract")
    place.add_argument("--send", action="store_true", help="Actually submit (default: dry-run)")
    place.add_argument(
        "--confirm-prod",
        action="store_true",
        help="Required with --send when KALSHI_ENV=production",
    )
    place.add_argument("--client-order-id", default=None, help="Idempotency key (uuid default)")
    place.add_argument("--post-only", action=argparse.BooleanOptionalAction, default=True)

    cancel = sub.add_parser("cancel", help="Cancel one order by order_id (dry-run default)")
    cancel.add_argument("order_id")
    cancel.add_argument("--send", action="store_true")
    cancel.add_argument("--confirm-prod", action="store_true")

    cancel_all = sub.add_parser(
        "cancel-all",
        help="Cancel resting orders for a ticker (dry-run default; allowed under kill-switch)",
    )
    cancel_all.add_argument("ticker")
    cancel_all.add_argument("--send", action="store_true")
    cancel_all.add_argument("--confirm-prod", action="store_true")

    get_o = sub.add_parser("get-order", help="GET /margin/orders/{order_id}")
    get_o.add_argument("order_id")

    list_o = sub.add_parser("orders", help="List orders (optional ticker / resting)")
    list_o.add_argument("--ticker", default=None)
    list_o.add_argument("--resting", action="store_true", help="status=resting")
    list_o.add_argument("--limit", type=int, default=50)

    fills = sub.add_parser("fills", help="List recent fills")
    fills.add_argument("--ticker", default=None)
    fills.add_argument("--limit", type=int, default=50)

    recon = sub.add_parser(
        "reconcile",
        help="Reconcile open orders/fills vs positions and margin cash",
    )
    recon.add_argument("--ticker", default=None)


ORDER_COMMANDS = frozenset(
    {"place", "cancel", "cancel-all", "get-order", "orders", "fills", "reconcile"}
)


async def dispatch_order_command(args: argparse.Namespace) -> int:
    try:
        creds = _load_creds()
    except CredentialError as exc:
        print(f"error: credentials unavailable: {exc}", file=sys.stderr)
        return 2

    cmd = args.command
    async with MarginClient(credentials=creds) as client:
        err = await _enabled(client)
        if err is not None:
            return err

        if cmd == "place":
            return await _cmd_place(client, args)
        if cmd == "cancel":
            return await _cmd_cancel(client, args)
        if cmd == "cancel-all":
            return await _cmd_cancel_all(client, args)
        if cmd == "get-order":
            return await _cmd_get_order(client, args)
        if cmd == "orders":
            return await _cmd_orders(client, args)
        if cmd == "fills":
            return await _cmd_fills(client, args)
        if cmd == "reconcile":
            return await _cmd_reconcile(client, args)
    return 2


async def _cmd_place(client: MarginClient, args: argparse.Namespace) -> int:
    try:
        facts = await client.ensure_known_ticker(args.ticker)
    except MarginNotFoundError:
        print(f"error: unknown ticker {args.ticker!r} (HTTP 404)")
        return 1
    except MarginApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    try:
        result = await place_limit_order(
            client,
            facts,
            side=args.side,
            quantity=args.quantity,
            price=args.price,
            send=bool(args.send),
            confirm_prod=bool(args.confirm_prod),
            client_order_id=args.client_order_id,
            post_only=args.post_only,
        )
    except (SafetyError, DryRunError, MarginApiError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if not result.sent:
        assert_no_submit(result.dry_run)
        print(format_dry_run(result.dry_run))
        print(f"\nmode={result.decision.mode}")
        for r in result.decision.reasons:
            print(f"  {r}")
        if result.error:
            print(f"  note: {result.error}")
        if result.looked_up:
            print("  looked_up_order:")
            print(json.dumps(result.looked_up, indent=2, default=str))
        return 0

    print("ORDER SENT")
    print(f"  mode={result.decision.mode}")
    print(f"  client_order_id={result.dry_run.payload['client_order_id']}")
    print(json.dumps(result.response or result.looked_up, indent=2, default=str))
    return 0


async def _cmd_cancel(client: MarginClient, args: argparse.Namespace) -> int:
    try:
        out = await cancel_one(
            client,
            args.order_id,
            send=bool(args.send),
            confirm_prod=bool(args.confirm_prod),
        )
    except (SafetyError, MarginApiError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if isinstance(out, DryRunOrder):
        print(format_dry_run(out))
        return 0
    print(json.dumps(out, indent=2, default=str))
    return 0


async def _cmd_cancel_all(client: MarginClient, args: argparse.Namespace) -> int:
    try:
        await client.ensure_known_ticker(args.ticker)
    except MarginNotFoundError:
        print(f"error: unknown ticker {args.ticker!r} (HTTP 404)")
        return 1
    except MarginApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        results = await cancel_all_for_ticker(
            client,
            args.ticker,
            send=bool(args.send),
            confirm_prod=bool(args.confirm_prod),
        )
    except (SafetyError, MarginApiError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(results, indent=2, default=str))
    return 0


async def _cmd_get_order(client: MarginClient, args: argparse.Namespace) -> int:
    try:
        order = await client.get_order(args.order_id)
    except MarginNotFoundError:
        print(f"error: order not found {args.order_id!r}")
        return 1
    except MarginApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(order, indent=2, default=str))
    return 0


async def _cmd_orders(client: MarginClient, args: argparse.Namespace) -> int:
    status = "resting" if args.resting else None
    try:
        orders, _ = await client.list_orders(
            ticker=args.ticker,
            status=status,
            limit=args.limit,
        )
    except MarginApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(orders, indent=2, default=str))
    return 0


async def _cmd_fills(client: MarginClient, args: argparse.Namespace) -> int:
    try:
        fills, _ = await client.list_fills(ticker=args.ticker, limit=args.limit)
    except MarginApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(fills, indent=2, default=str))
    return 0


async def _cmd_reconcile(client: MarginClient, args: argparse.Namespace) -> int:
    try:
        report = await reconcile(client, ticker=args.ticker)
    except MarginApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"reconcile ticker={report.ticker or 'ALL'}")
    for n in report.notes:
        print(f"  {n}")
    print(f"  settled_funds={report.settled_funds}")
    print(f"  available_balance={report.available_balance}")
    print("  open_orders:")
    print(json.dumps(report.open_orders, indent=2, default=str))
    print("  fills:")
    print(json.dumps(report.fills, indent=2, default=str))
    return 0
