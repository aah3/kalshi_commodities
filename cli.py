"""
cli.py — Kalshi margin futures CLI (Phase 0–2).

Commands:
  python cli.py markets              Contract facts for energy tickers
  python cli.py book TICKER          Order book + funding limits/estimate
  python cli.py account              Margin cash, positions, liquidation prices
  python cli.py watch TICKER [...]   Stream book via margin WebSocket
"""

from __future__ import annotations

import argparse
import asyncio
import sys

import config
from credentials.credential_manager import CredentialManager
from credentials.env_credentials import CredentialError
from margin.client import (
    MarginApiError,
    MarginClient,
    MarginNotFoundError,
    merge_positions_with_risk,
)
from margin.display import (
    format_account,
    format_book,
    format_market_row,
    format_watch_tick,
)
from margin.orderbook import OrderBook
from margin.ws import MarginWebSocket


def _load_creds() -> CredentialManager | int:
    try:
        return CredentialManager()
    except CredentialError as exc:
        print(f"error: credentials unavailable: {exc}", file=sys.stderr)
        return 2


async def _require_margin_enabled(client: MarginClient) -> int | None:
    try:
        enabled = await client.get_enabled()
    except MarginApiError as exc:
        print(f"error: could not check margin enabled: {exc}", file=sys.stderr)
        return 1
    if not enabled:
        print(
            "error: margin trading is not enabled on this account "
            f"(env={config.ENV}, host={config.MARGIN_REST_BASE})",
            file=sys.stderr,
        )
        return 1
    return None


async def cmd_markets(tickers: list[str] | None = None) -> int:
    symbols = tickers or list(config.ENERGY_TICKERS)
    creds = _load_creds()
    if isinstance(creds, int):
        return creds

    async with MarginClient(credentials=creds) as client:
        err = await _require_margin_enabled(client)
        if err is not None:
            return err

        exit_code = 0
        for ticker in symbols:
            try:
                facts = await client.get_market(ticker)
            except MarginNotFoundError:
                print(f"{ticker}\n  error: unknown ticker (HTTP 404)")
                exit_code = 1
                continue
            except MarginApiError as exc:
                print(f"{ticker}\n  error: {exc}")
                exit_code = 1
                continue
            print(format_market_row(facts))
            print()
        return exit_code


async def cmd_book(ticker: str, *, depth: int = 10) -> int:
    creds = _load_creds()
    if isinstance(creds, int):
        return creds

    async with MarginClient(credentials=creds) as client:
        err = await _require_margin_enabled(client)
        if err is not None:
            return err

        try:
            facts = await client.ensure_known_ticker(ticker)
        except MarginNotFoundError:
            print(f"error: unknown ticker {ticker!r} (HTTP 404 from GET /margin/markets/{{ticker}})")
            return 1
        except MarginApiError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

        try:
            book = await client.get_orderbook(ticker, depth=depth)
            funding = await client.get_funding_estimate(ticker)
        except MarginNotFoundError:
            print(f"error: unknown ticker {ticker!r} (HTTP 404)")
            return 1
        except MarginApiError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

        print(format_book(book, facts=facts, funding=funding, depth=depth))
        return 0


async def cmd_account() -> int:
    creds = _load_creds()
    if isinstance(creds, int):
        return creds

    async with MarginClient(credentials=creds) as client:
        err = await _require_margin_enabled(client)
        if err is not None:
            return err

        try:
            balance = await client.get_balance(compute_available_balance=True)
            positions = await client.get_positions()
            risk = await client.get_risk()
            risk_params = await client.get_risk_parameters()
        except MarginApiError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

        merged = merge_positions_with_risk(positions, risk)
        print(format_account(balance, merged, risk=risk, risk_params=risk_params))
        return 0


async def cmd_watch(tickers: list[str], *, depth: int = 5) -> int:
    symbols = tickers or list(config.ENERGY_TICKERS)
    creds = _load_creds()
    if isinstance(creds, int):
        return creds

    async with MarginClient(credentials=creds) as client:
        err = await _require_margin_enabled(client)
        if err is not None:
            return err

        known: list[str] = []
        for ticker in symbols:
            try:
                await client.ensure_known_ticker(ticker)
            except MarginNotFoundError:
                print(f"error: unknown ticker {ticker!r} (HTTP 404)", file=sys.stderr)
                return 1
            except MarginApiError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 1
            known.append(ticker)

    def on_book(book: OrderBook, reason: str) -> None:
        print(format_watch_tick(book, reason), flush=True)
        if reason == "snapshot":
            print(format_book(book, depth=depth), flush=True)
            print(flush=True)

    def on_ticker(msg: dict) -> None:
        ticker = msg.get("market_ticker") or msg.get("ticker")
        bid = msg.get("bid")
        ask = msg.get("ask")
        funding = msg.get("funding_rate") or {}
        next_ms = funding.get("next_funding_time_ms") if isinstance(funding, dict) else None
        print(
            f"[ticker] {ticker} bid={bid} ask={ask} next_funding_ms={next_ms}",
            flush=True,
        )

    ws = MarginWebSocket(known, creds, on_book=on_book, on_ticker=on_ticker)
    print(f"watching {', '.join(known)} on {config.MARGIN_WS_URL}", flush=True)
    print("Ctrl+C to stop", flush=True)
    try:
        await ws.run()
    except KeyboardInterrupt:
        ws.stop()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="Kalshi margin futures — Phase 0–2 read-only CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    markets = sub.add_parser("markets", help="Contract facts for energy tickers")
    markets.add_argument("tickers", nargs="*", help="Optional tickers (default: energy five)")

    book = sub.add_parser("book", help="Order book + funding limits/estimate")
    book.add_argument("ticker", help="Margin market ticker, e.g. KXWTIFUTURE")
    book.add_argument("--depth", type=int, default=10, help="Book depth (default 10)")

    sub.add_parser("account", help="Margin cash, positions, liquidation prices")

    watch = sub.add_parser("watch", help="Stream book via margin WebSocket")
    watch.add_argument(
        "tickers",
        nargs="*",
        help="Tickers to watch (default: energy five)",
    )
    watch.add_argument("--depth", type=int, default=5, help="Levels to print on snapshot")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "markets":
        return asyncio.run(cmd_markets(args.tickers or None))
    if args.command == "book":
        return asyncio.run(cmd_book(args.ticker, depth=args.depth))
    if args.command == "account":
        return asyncio.run(cmd_account())
    if args.command == "watch":
        try:
            return asyncio.run(cmd_watch(args.tickers or None, depth=args.depth))
        except KeyboardInterrupt:
            return 0
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
