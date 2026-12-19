"""
cli.py — Kalshi margin futures CLI (Phase 0–5).

Order lifecycle: ``margin.order_cli``. Recorder: ``recording.commands``.
Research backtest/paper/validate: ``research.commands`` (never sends real orders).
Default for writes is dry-run; see ``place --send``.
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
from margin.decimal_util import dec
from margin.display import (
    format_account,
    format_book,
    format_check_results,
    format_dry_run,
    format_market_row,
    format_size_result,
    format_watch_tick,
)
from margin.orderbook import OrderBook
from margin.orders import DryRunError, assert_no_submit, build_limit_order_dry_run
from margin.risk_checks import run_pretrade_checks
from margin.sizing import SizingError, size_from_notional, size_from_underlying
from margin.ws import MarginWebSocket
from margin.order_cli import ORDER_COMMANDS, dispatch_order_command, register_order_parsers
from recording.commands import cmd_backfill_funding, cmd_record
from energy.commands import (
    cmd_energy_assess,
    cmd_energy_backtest,
    cmd_energy_brief,
    cmd_energy_event_study,
    cmd_energy_execute,
    cmd_energy_ingest,
    cmd_energy_kill_drill,
    cmd_energy_paper,
    cmd_energy_paper_replay,
    cmd_energy_phase4,
    cmd_energy_review,
    cmd_energy_risk_report,
    cmd_energy_route,
    cmd_energy_snapshot,
    cmd_venues,
)
from research.commands import cmd_backtest, cmd_paper, cmd_validate_research
from research.run_commands import cmd_run, cmd_status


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


async def cmd_size(
    ticker: str,
    *,
    notional: str | None,
    quantity: str | None,
    price: str | None,
) -> int:
    if (notional is None) == (quantity is None):
        print("error: provide exactly one of --notional or --quantity", file=sys.stderr)
        return 2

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
            print(f"error: unknown ticker {ticker!r} (HTTP 404)")
            return 1
        except MarginApiError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    try:
        if quantity is not None:
            result = size_from_underlying(facts, quantity)
        else:
            assert notional is not None
            result = size_from_notional(
                facts,
                notional,
                price_per_contract=price,
            )
    except (SizingError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(format_size_result(facts, result))
    return 0 if result.ok else 1


async def cmd_dry_run(
    ticker: str,
    *,
    side: str,
    quantity: str,
    price: str,
    skip_account_checks: bool = False,
) -> int:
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
            print(f"error: unknown ticker {ticker!r} (HTTP 404)")
            return 1
        except MarginApiError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

        balance = None
        positions = None
        if not skip_account_checks:
            try:
                balance = await client.get_balance(compute_available_balance=True)
                raw_positions = await client.get_positions(ticker=ticker)
                risk = await client.get_risk()
                positions = merge_positions_with_risk(raw_positions, risk)
            except MarginApiError as exc:
                print(f"warning: account checks skipped ({exc})", file=sys.stderr)

    try:
        order = build_limit_order_dry_run(
            facts,
            side=side,
            quantity=quantity,
            price=price,
        )
    except (DryRunError, SizingError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    assert_no_submit(order)
    print(format_dry_run(order))

    qty = dec(order.payload["count"])
    px = dec(order.payload["price"])
    checks = run_pretrade_checks(
        facts=facts,
        balance=balance,
        contracts=qty,
        price=px,
        positions=positions,
    )
    print()
    print(format_check_results(checks))
    if any(not c.ok for c in checks):
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="Kalshi margin futures — Phase 0–5 (orders default dry-run; research never sends)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("venues", help="List energy framework venues (Kalshi default)")

    energy_snapshot = sub.add_parser(
        "energy-snapshot",
        help="Build a free-data oil snapshot (read-only; never sends orders)",
    )
    energy_snapshot.add_argument("--offline", action="store_true", help="Use tests/fixtures/energy/snapshot.json")
    energy_snapshot.add_argument("--venue", default=None, help="kalshi|paper (default ENERGY_VENUE or kalshi)")
    energy_snapshot.add_argument("--refresh", action="store_true", help="Bypass local HTTP cache")

    energy_assess = sub.add_parser(
        "energy-assess",
        help="Oil-expert assessment from the snapshot (advisory only; never sends orders)",
    )
    energy_assess.add_argument("--offline", action="store_true")
    energy_assess.add_argument("--venue", default=None)
    energy_assess.add_argument("--refresh", action="store_true")
    energy_assess.add_argument("--no-llm", action="store_true", help="Force the deterministic rules assessor")

    energy_route = sub.add_parser(
        "energy-route",
        help="Choose a strategy sleeve from regime + assessment (never sends orders)",
    )
    energy_route.add_argument("--offline", action="store_true")
    energy_route.add_argument("--venue", default=None)
    energy_route.add_argument("--refresh", action="store_true")
    energy_route.add_argument("--no-llm", action="store_true")

    energy_ingest = sub.add_parser(
        "energy-ingest",
        help="Ingest FRED/EIA/CFTC/GDELT/RSS history into data/energy (never sends orders)",
    )
    energy_ingest.add_argument("--refresh", action="store_true", help="Bypass local HTTP cache")
    energy_ingest.add_argument("--loop", action="store_true", help="Repeat ingest on an interval")
    energy_ingest.add_argument("--interval", type=float, default=3600.0, help="Loop interval seconds")

    energy_study = sub.add_parser(
        "energy-event-study",
        help="Run the Iran-war pricing-gap, inventory, and news/vol study (never sends orders)",
    )
    energy_study.add_argument("--offline", action="store_true", help="Use tests/fixtures/energy/event_study.json")
    energy_study.add_argument("--refresh", action="store_true")

    energy_backtest = sub.add_parser(
        "energy-backtest",
        help="Costed walk-forward of Phase 2 sleeves vs flat and buy-and-hold (never sends orders)",
    )
    energy_backtest.add_argument("--offline", action="store_true", help="Use tests/fixtures/energy/phase2_daily.json")
    energy_backtest.add_argument("--refresh", action="store_true")

    energy_brief = sub.add_parser(
        "energy-brief",
        help="Write the daily oil-expert briefing and route (never sends orders)",
    )
    energy_brief.add_argument("--offline", action="store_true")
    energy_brief.add_argument("--venue", default=None)
    energy_brief.add_argument("--refresh", action="store_true")
    energy_brief.add_argument("--no-llm", action="store_true")
    energy_brief.add_argument("--store", action="store_true", help="Save briefing under data/energy/briefings")

    energy_paper = sub.add_parser(
        "energy-paper",
        help="Apply the routed briefing to the paper book (never sends orders)",
    )
    energy_paper.add_argument("--offline", action="store_true")
    energy_paper.add_argument("--venue", default=None)
    energy_paper.add_argument("--refresh", action="store_true")
    energy_paper.add_argument("--no-llm", action="store_true")

    energy_replay = sub.add_parser(
        "energy-paper-replay",
        help="Replay the paper routed book and score expert calibration (never sends orders)",
    )
    energy_replay.add_argument("--offline", action="store_true")
    energy_replay.add_argument("--refresh", action="store_true")

    energy_review = sub.add_parser(
        "energy-review",
        help="Read or append the human review log (never sends orders)",
    )
    energy_review.add_argument("--date", default=None)
    energy_review.add_argument("--notes", default=None)

    energy_execute = sub.add_parser(
        "energy-execute",
        help="Plan tiny Kalshi intents from the routed briefing (dry-run; never sends)",
    )
    energy_execute.add_argument("--offline", action="store_true")
    energy_execute.add_argument("--venue", default=None)
    energy_execute.add_argument("--refresh", action="store_true")
    energy_execute.add_argument("--no-llm", action="store_true")
    energy_execute.add_argument("--mode", choices=("paper", "live"), default="paper")
    energy_execute.add_argument("--confirm-prod", action="store_true")
    energy_execute.add_argument("--send", action="store_true", help="Request a live send; still refused while research gates fail")

    sub.add_parser(
        "energy-kill-drill",
        help="Simulate the kill-switch halt without writing the live sentinel (never sends orders)",
    )

    energy_risk = sub.add_parser(
        "energy-risk-report",
        help="Weekly paper risk report with caps, drawdown, and research blocks (never sends orders)",
    )
    energy_risk.add_argument("--offline", action="store_true")
    energy_risk.add_argument("--refresh", action="store_true")

    energy_phase4 = sub.add_parser(
        "energy-phase4",
        help="Phase 4 execution proof: dry-run intents, fill compare, kill drill, risk report",
    )
    energy_phase4.add_argument("--offline", action="store_true")
    energy_phase4.add_argument("--refresh", action="store_true")

    markets = sub.add_parser("markets", help="Contract facts for energy tickers")
    markets.add_argument("tickers", nargs="*", help="Optional tickers (default: energy five)")

    book = sub.add_parser("book", help="Order book + funding limits/estimate")
    book.add_argument("ticker", help="Margin market ticker, e.g. KXWTIFUTURE")
    book.add_argument("--depth", type=int, default=10, help="Book depth (default 10)")

    sub.add_parser("account", help="Margin cash, positions, liquidation prices")

    watch = sub.add_parser("watch", help="Stream book via margin WebSocket")
    watch.add_argument("tickers", nargs="*", help="Tickers to watch (default: energy five)")
    watch.add_argument("--depth", type=int, default=5, help="Levels to print on snapshot")

    size = sub.add_parser("size", help="Convert notional/underlying units → API contracts")
    size.add_argument("ticker")
    size_group = size.add_mutually_exclusive_group(required=True)
    size_group.add_argument("--notional", help="USD notional to size")
    size_group.add_argument(
        "--quantity",
        help="Quantity in underlying units (barrels / MMBtu / gallons)",
    )
    size.add_argument(
        "--price",
        help="Dollars per API contract (default: market reference_price for --notional)",
    )

    dry = sub.add_parser(
        "dry-run",
        help="Build/validate a limit-order payload (NEVER submits)",
    )
    dry.add_argument("ticker")
    dry.add_argument("--side", required=True, choices=("buy", "sell", "bid", "ask"))
    dry.add_argument("--quantity", required=True, help="API contract count")
    dry.add_argument("--price", required=True, help="Limit price in dollars per API contract")
    dry.add_argument(
        "--skip-account-checks",
        action="store_true",
        help="Do not fetch balance/positions for pretrade checks",
    )

    # Recorder commands (recording/) — kept separate from order_cli for clean merges.
    record = sub.add_parser(
        "record",
        help="Record WS book/ticker + REST market/trades/funding to JSONL (no orders)",
    )
    record.add_argument(
        "--tickers",
        nargs="*",
        default=None,
        help="Tickers to record (default: energy five)",
    )
    record.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Stop after N seconds (default: run until Ctrl+C)",
    )
    record.add_argument(
        "--data-dir",
        default=None,
        help="JSONL output directory (default: config.DATA_DIR)",
    )

    backfill = sub.add_parser(
        "backfill-funding",
        help="Backfill historical funding rates into JSONL (public REST)",
    )
    backfill.add_argument(
        "--tickers",
        nargs="*",
        default=None,
        help="Tickers (default: energy five)",
    )
    backfill.add_argument(
        "--days",
        type=int,
        default=30,
        help="Lookback days when --start-ts omitted (default 30)",
    )
    backfill.add_argument("--start-ts", type=int, default=None, help="Unix seconds")
    backfill.add_argument("--end-ts", type=int, default=None, help="Unix seconds")
    backfill.add_argument(
        "--data-dir",
        default=None,
        help="JSONL output directory (default: config.DATA_DIR)",
    )

    # Phase 5 research — backtest / paper (research.commands; never live sends).
    backtest = sub.add_parser(
        "backtest",
        help="Replay recorded JSONL through a research strategy (no live orders)",
    )
    backtest.add_argument(
        "--strategy",
        default="funding_carry",
        help="funding_carry|brent_wti_spread|commodity_zscore|flat|buy_and_hold",
    )
    backtest.add_argument("--ticker", default="KXWTIFUTURE")
    backtest.add_argument("--data-dir", default=None, help="Recorder/fixture data dir")
    backtest.add_argument("--start", default=None, help="ISO date/time or unix seconds")
    backtest.add_argument("--end", default=None, help="ISO date/time or unix seconds")
    backtest.add_argument("--starting-cash", default="1000")
    backtest.add_argument("--target-contracts", default=None, help="Strategy size in API contracts")
    backtest.add_argument("--taker-fee", default=None, help="Fee as fraction of notional (default 0.00008)")
    backtest.add_argument("--slippage-bps", default=None, help="Extra slippage in bps")
    backtest.add_argument(
        "--no-baselines",
        action="store_true",
        help="Do not also run flat / buy_and_hold comparison",
    )
    backtest.add_argument("--hedge-ratio", default=None, help="Brent/WTI notional hedge ratio (default 1.0)")
    backtest.add_argument("--base-notional", default=None, help="Brent-leg USD notional for spread sizing")
    backtest.add_argument("--lookback", type=int, default=None, help="Z-score lookback (spread or commodity_zscore)")
    backtest.add_argument("--z-enter", default=None, help="|z| entry threshold")
    backtest.add_argument(
        "--z-exit",
        default=None,
        help="commodity_zscore |z| exit level when --signal-exit is set. brent_wti_spread does not flatten on |z|",
    )
    backtest.add_argument(
        "--momentum",
        action="store_true",
        help="brent_wti_spread or commodity_zscore: follow z instead of mean-reversion fade",
    )
    backtest.add_argument(
        "--take-profit",
        default=None,
        help="Dollars of PnL. commodity_zscore: per API contract. brent_wti_spread: spread book. Wins over --take-profit-pct",
    )
    backtest.add_argument(
        "--stop-loss",
        default=None,
        help="Dollars of PnL. commodity_zscore: per API contract. brent_wti_spread: spread book. Wins over --stop-loss-pct",
    )
    backtest.add_argument(
        "--take-profit-pct",
        default=None,
        help="Percent (3 means 3%%). commodity_zscore: of entry mark. brent_wti_spread: of spread notional, default 3. Dollar flag wins",
    )
    backtest.add_argument(
        "--stop-loss-pct",
        default=None,
        help="Percent (5 means 5%%). commodity_zscore: of entry mark. brent_wti_spread: of spread notional, default 5. Dollar flag wins",
    )
    backtest.add_argument(
        "--vol-lookback",
        type=int,
        default=None,
        help="commodity_zscore: one-minute return bars when neither dollar nor percent is set (default 60)",
    )
    backtest.add_argument(
        "--stop-vol-mult",
        default=None,
        help="commodity_zscore: stop = this × vol, dollars per API contract (default 1)",
    )
    backtest.add_argument(
        "--take-profit-vol-mult",
        default=None,
        help="commodity_zscore: take-profit = this × vol, dollars per API contract (default 2)",
    )
    backtest.add_argument(
        "--signal-exit",
        action="store_true",
        help="commodity_zscore: accepted and ignored. An open position is held through z",
    )

    paper = sub.add_parser(
        "paper",
        help="Paper-trade a strategy on live WS with simulated fills (NEVER sends orders)",
    )
    paper.add_argument("--strategy", default="funding_carry")
    paper.add_argument("--ticker", default="KXWTIFUTURE")
    paper.add_argument("--starting-cash", default="1000")
    paper.add_argument("--duration", type=float, default=None, help="Stop after N seconds")
    paper.add_argument("--data-dir", default=None, help="Where to write paper JSONL")
    paper.add_argument("--target-contracts", default=None)
    paper.add_argument("--taker-fee", default=None)
    paper.add_argument("--slippage-bps", default=None)
    paper.add_argument("--hedge-ratio", default=None)
    paper.add_argument("--base-notional", default=None)
    paper.add_argument("--lookback", type=int, default=None)
    paper.add_argument("--z-enter", default=None)
    paper.add_argument("--z-exit", default=None)
    paper.add_argument("--momentum", action="store_true")
    paper.add_argument(
        "--take-profit",
        default=None,
        help="Dollars of PnL. commodity_zscore: per API contract. brent_wti_spread: spread book. Wins over --take-profit-pct",
    )
    paper.add_argument(
        "--stop-loss",
        default=None,
        help="Dollars of PnL. commodity_zscore: per API contract. brent_wti_spread: spread book. Wins over --stop-loss-pct",
    )
    paper.add_argument(
        "--take-profit-pct",
        default=None,
        help="Percent (3 means 3%%). commodity_zscore: of entry mark. brent_wti_spread: of spread notional, default 3. Dollar flag wins",
    )
    paper.add_argument(
        "--stop-loss-pct",
        default=None,
        help="Percent (5 means 5%%). commodity_zscore: of entry mark. brent_wti_spread: of spread notional, default 5. Dollar flag wins",
    )
    paper.add_argument(
        "--vol-lookback",
        type=int,
        default=None,
        help="one-minute return bars when neither dollar nor percent is set (default 60)",
    )
    paper.add_argument("--stop-vol-mult", default=None, help="Stop multiplier on realized vol (default 1)")
    paper.add_argument(
        "--take-profit-vol-mult",
        default=None,
        help="Take-profit multiplier on realized vol (default 2)",
    )
    paper.add_argument(
        "--signal-exit",
        action="store_true",
        help="commodity_zscore: accepted and ignored. An open position is held through z",
    )

    validate = sub.add_parser(
        "validate-research",
        help="Harden check: run funding_carry vs baselines on recorded/fixture data (no orders)",
    )
    validate.add_argument(
        "--data-dir",
        default=None,
        help="Recorder dir (default config.DATA_DIR, else tests/fixtures/backtest_sparse)",
    )
    validate.add_argument("--ticker", default="KXWTIFUTURE")
    validate.add_argument("--starting-cash", default="1000")
    validate.add_argument(
        "--live-risk-check",
        action="store_true",
        help="Optional read-only cross-check vs GET /margin/risk + positions (needs keys)",
    )

    run = sub.add_parser(
        "run",
        help="Long-running strategy (default paper; live is gated)",
    )
    run.add_argument(
        "--strategy",
        required=True,
        choices=("funding_carry", "brent_wti_spread", "commodity_zscore"),
    )
    run.add_argument(
        "--mode",
        default="paper",
        choices=("paper", "live"),
        help="paper (default, never sends) or live (requires --confirm-prod and KALSHI_ALLOW_PROD_ORDERS=1)",
    )
    run.add_argument("--ticker", default="KXWTIFUTURE", help="funding_carry ticker")
    run.add_argument("--starting-cash", default="1000")
    run.add_argument(
        "--state-dir",
        default=None,
        help="State dir (default: DATA_DIR/runner, or DATA_DIR/runner/commodity_zscore/<TICKER>)",
    )
    run.add_argument("--heartbeat", type=float, default=30.0, help="Heartbeat log interval seconds")
    run.add_argument("--target-contracts", default=None)
    run.add_argument("--hedge-ratio", default=None)
    run.add_argument("--base-notional", default=None)
    run.add_argument("--lookback", type=int, default=None)
    run.add_argument("--z-enter", default=None)
    run.add_argument("--z-exit", default=None)
    run.add_argument("--momentum", action="store_true")
    run.add_argument(
        "--take-profit",
        default=None,
        help="Dollars of PnL. commodity_zscore: per API contract. brent_wti_spread: spread book. Wins over --take-profit-pct",
    )
    run.add_argument(
        "--stop-loss",
        default=None,
        help="Dollars of PnL. commodity_zscore: per API contract. brent_wti_spread: spread book. Wins over --stop-loss-pct",
    )
    run.add_argument(
        "--take-profit-pct",
        default=None,
        help="Percent (3 means 3%%). commodity_zscore: of entry mark. brent_wti_spread: of spread notional, default 3. Dollar flag wins",
    )
    run.add_argument(
        "--stop-loss-pct",
        default=None,
        help="Percent (5 means 5%%). commodity_zscore: of entry mark. brent_wti_spread: of spread notional, default 5. Dollar flag wins",
    )
    run.add_argument(
        "--vol-lookback",
        type=int,
        default=None,
        help="one-minute return bars when neither dollar nor percent is set (default 60)",
    )
    run.add_argument("--stop-vol-mult", default=None, help="Stop multiplier on realized vol (default 1)")
    run.add_argument(
        "--take-profit-vol-mult",
        default=None,
        help="Take-profit multiplier on realized vol (default 2)",
    )
    run.add_argument(
        "--signal-exit",
        action="store_true",
        help="commodity_zscore: accepted and ignored. An open position is held through z",
    )
    run.add_argument(
        "--confirm-prod",
        action="store_true",
        help="Required for --mode live (with KALSHI_ALLOW_PROD_ORDERS=1). Not used by paper.",
    )
    run.add_argument(
        "--cancel-on-exit",
        action="store_true",
        help="Live only: cancel resting orders on SIGINT/SIGTERM",
    )
    run.add_argument(
        "--no-flatten-on-exit",
        action="store_true",
        help="Do not flatten an open position on SIGINT/SIGTERM",
    )

    status = sub.add_parser(
        "status",
        help="Show runner mode, strategy, positions, and open-leg fields",
    )
    status.add_argument("--state-dir", default=None)

    register_order_parsers(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command in ORDER_COMMANDS:
        return asyncio.run(dispatch_order_command(args))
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
    if args.command == "size":
        return asyncio.run(
            cmd_size(
                args.ticker,
                notional=args.notional,
                quantity=args.quantity,
                price=args.price,
            )
        )
    if args.command == "dry-run":
        return asyncio.run(
            cmd_dry_run(
                args.ticker,
                side=args.side,
                quantity=args.quantity,
                price=args.price,
                skip_account_checks=args.skip_account_checks,
            )
        )
    if args.command == "record":
        try:
            return asyncio.run(
                cmd_record(
                    args.tickers,
                    duration=args.duration,
                    data_dir=args.data_dir,
                )
            )
        except KeyboardInterrupt:
            return 0
    if args.command == "backfill-funding":
        return asyncio.run(
            cmd_backfill_funding(
                args.tickers,
                days=args.days,
                start_ts=args.start_ts,
                end_ts=args.end_ts,
                data_dir=args.data_dir,
            )
        )
    if args.command == "backtest":
        return asyncio.run(
            cmd_backtest(
                strategy=args.strategy,
                ticker=args.ticker,
                data_dir=args.data_dir,
                start=args.start,
                end=args.end,
                starting_cash=args.starting_cash,
                target_contracts=args.target_contracts,
                compare_baselines=not args.no_baselines,
                taker_fee=args.taker_fee,
                slippage_bps=args.slippage_bps,
                hedge_ratio=args.hedge_ratio,
                base_notional=args.base_notional,
                lookback=args.lookback,
                z_enter=args.z_enter,
                z_exit=args.z_exit,
                momentum=args.momentum,
                take_profit=args.take_profit,
                stop_loss=args.stop_loss,
                vol_lookback=args.vol_lookback,
                stop_vol_mult=args.stop_vol_mult,
                take_profit_vol_mult=args.take_profit_vol_mult,
                take_profit_pct=args.take_profit_pct,
                stop_loss_pct=args.stop_loss_pct,
                signal_exit=args.signal_exit,
            )
        )
    if args.command == "paper":
        try:
            return asyncio.run(
                cmd_paper(
                    strategy=args.strategy,
                    ticker=args.ticker,
                    starting_cash=args.starting_cash,
                    duration=args.duration,
                    data_dir=args.data_dir,
                    target_contracts=args.target_contracts,
                    taker_fee=args.taker_fee,
                    slippage_bps=args.slippage_bps,
                    hedge_ratio=args.hedge_ratio,
                    base_notional=args.base_notional,
                    lookback=args.lookback,
                    z_enter=args.z_enter,
                    z_exit=args.z_exit,
                    momentum=args.momentum,
                    take_profit=args.take_profit,
                    stop_loss=args.stop_loss,
                    vol_lookback=args.vol_lookback,
                    stop_vol_mult=args.stop_vol_mult,
                    take_profit_vol_mult=args.take_profit_vol_mult,
                    take_profit_pct=args.take_profit_pct,
                    stop_loss_pct=args.stop_loss_pct,
                    signal_exit=args.signal_exit,
                )
            )
        except KeyboardInterrupt:
            return 0
    if args.command == "validate-research":
        return asyncio.run(
            cmd_validate_research(
                data_dir=args.data_dir,
                ticker=args.ticker,
                starting_cash=args.starting_cash,
                live_risk_check=args.live_risk_check,
            )
        )
    if args.command == "run":
        try:
            return asyncio.run(
                cmd_run(
                    strategy=args.strategy,
                    mode=args.mode,
                    ticker=args.ticker,
                    starting_cash=args.starting_cash,
                    state_dir=args.state_dir,
                    confirm_prod=args.confirm_prod,
                    cancel_on_exit=args.cancel_on_exit,
                    flatten_on_exit=not args.no_flatten_on_exit,
                    heartbeat=args.heartbeat,
                    target_contracts=args.target_contracts,
                    hedge_ratio=args.hedge_ratio,
                    base_notional=args.base_notional,
                    lookback=args.lookback,
                    z_enter=args.z_enter,
                    z_exit=args.z_exit,
                    momentum=args.momentum,
                    take_profit=args.take_profit,
                    stop_loss=args.stop_loss,
                    vol_lookback=args.vol_lookback,
                    stop_vol_mult=args.stop_vol_mult,
                    take_profit_vol_mult=args.take_profit_vol_mult,
                    take_profit_pct=args.take_profit_pct,
                    stop_loss_pct=args.stop_loss_pct,
                    signal_exit=args.signal_exit,
                )
            )
        except KeyboardInterrupt:
            return 0
    if args.command == "status":
        return cmd_status(state_dir=args.state_dir)
    if args.command == "venues":
        return cmd_venues()
    if args.command == "energy-snapshot":
        return cmd_energy_snapshot(offline=args.offline, venue=args.venue, refresh=args.refresh)
    if args.command == "energy-assess":
        return cmd_energy_assess(
            offline=args.offline,
            venue=args.venue,
            refresh=args.refresh,
            use_llm=not args.no_llm,
        )
    if args.command == "energy-route":
        return cmd_energy_route(
            offline=args.offline,
            venue=args.venue,
            refresh=args.refresh,
            use_llm=not args.no_llm,
        )
    if args.command == "energy-ingest":
        try:
            return cmd_energy_ingest(loop=args.loop, interval=args.interval, refresh=args.refresh)
        except KeyboardInterrupt:
            return 0
    if args.command == "energy-event-study":
        return cmd_energy_event_study(offline=args.offline, refresh=args.refresh)
    if args.command == "energy-backtest":
        return cmd_energy_backtest(offline=args.offline, refresh=args.refresh)
    if args.command == "energy-brief":
        return cmd_energy_brief(
            offline=args.offline,
            venue=args.venue,
            refresh=args.refresh,
            use_llm=not args.no_llm,
            store=args.store,
        )
    if args.command == "energy-paper":
        return cmd_energy_paper(
            offline=args.offline,
            venue=args.venue,
            refresh=args.refresh,
            use_llm=not args.no_llm,
        )
    if args.command == "energy-paper-replay":
        return cmd_energy_paper_replay(offline=args.offline, refresh=args.refresh)
    if args.command == "energy-review":
        return cmd_energy_review(date=args.date, notes=args.notes)
    if args.command == "energy-execute":
        return cmd_energy_execute(
            offline=args.offline,
            venue=args.venue,
            refresh=args.refresh,
            use_llm=not args.no_llm,
            mode=args.mode,
            confirm_prod=args.confirm_prod,
            send=args.send,
        )
    if args.command == "energy-kill-drill":
        return cmd_energy_kill_drill()
    if args.command == "energy-risk-report":
        return cmd_energy_risk_report(offline=args.offline, refresh=args.refresh)
    if args.command == "energy-phase4":
        return cmd_energy_phase4(offline=args.offline, refresh=args.refresh)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
