"""
cli.py — Kalshi margin futures CLI (Phase 0–1).

Commands:
  python cli.py markets   Print contract facts for the five energy tickers.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

import config
from credentials.credential_manager import CredentialManager
from credentials.env_credentials import CredentialError
from margin.client import (
    MarginClient,
    MarginNotFoundError,
    MarginApiError,
)
from margin.display import format_market_row


async def cmd_markets(tickers: list[str] | None = None) -> int:
    symbols = tickers or list(config.ENERGY_TICKERS)
    try:
        creds = CredentialManager()
    except CredentialError as exc:
        print(f"error: credentials unavailable: {exc}", file=sys.stderr)
        return 2

    async with MarginClient(credentials=creds) as client:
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="Kalshi margin futures — Phase 0/1 read-only CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    markets = sub.add_parser(
        "markets",
        help="Print contract_size, multipliers, tick, schedule, and status for energy tickers",
    )
    markets.add_argument(
        "tickers",
        nargs="*",
        help="Optional tickers (default: the five energy contracts)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "markets":
        return asyncio.run(cmd_markets(args.tickers or None))
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
