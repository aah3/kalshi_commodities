"""Format Phase-1/2 market facts, books, and account state for CLI output."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from margin.client import (
    FundingEstimate,
    MarginBalance,
    MarginPosition,
    MarketFacts,
    RiskParameters,
    RiskSummary,
)
from margin.decimal_util import fmt_decimal
from margin.orderbook import OrderBook, format_book_side

_ET = ZoneInfo("America/New_York")


def format_ts(ts: int | None) -> str:
    """Unix seconds → America/New_York display, or — if missing."""
    if ts is None:
        return "—"
    dt = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(_ET)
    return dt.strftime("%Y-%m-%d %H:%M:%S %Z")


def format_market_row(facts: MarketFacts) -> str:
    sched = facts.schedule
    open_now = "yes" if sched.is_open else ("no" if sched.is_open is False else "—")
    return (
        f"{facts.ticker}\n"
        f"  contract_size={facts.contract_size}\n"
        f"  underlying_multiplier={facts.underlying_multiplier}\n"
        f"  tick_size={facts.tick_size}\n"
        f"  fractional_trading_enabled={facts.fractional_trading_enabled}\n"
        f"  status={facts.status}\n"
        f"  schedule.open_now={open_now}\n"
        f"  schedule.next_open={format_ts(sched.next_open_ts)}\n"
        f"  schedule.next_close={format_ts(sched.next_close_ts)}"
    )


def format_book(
    book: OrderBook,
    *,
    facts: MarketFacts | None = None,
    funding: FundingEstimate | None = None,
    depth: int = 10,
) -> str:
    lines = [f"{book.ticker} order book"]
    if facts is not None:
        lines.append(
            f"  funding_limit_unit={facts.funding_limit_unit}  "
            f"funding_cap={fmt_decimal(facts.funding_cap)}  "
            f"funding_deadband={fmt_decimal(facts.funding_deadband)}"
        )
        lines.append(
            f"  reference_price={fmt_decimal(facts.reference_price)}  "
            f"status={facts.status}"
        )
    if funding is not None:
        if funding.available:
            lines.append(
                f"  funding_rate={fmt_decimal(funding.funding_rate)}  "
                f"mark={fmt_decimal(funding.mark_price)}  "
                f"next_funding={funding.next_funding_time}"
            )
        else:
            lines.append("  funding_rate=— (no estimate)")

    asks = format_book_side(book.ask_levels(depth))
    bids = format_book_side(book.bid_levels(depth))

    lines.append("  ASKS (best first)")
    if asks:
        # Show asks with best at bottom next to bids (standard book view): reverse print
        for row in reversed(asks):
            lines.append(f"    {row}")
    else:
        lines.append("    (empty)")

    mid_bid = fmt_decimal(book.best_bid)
    mid_ask = fmt_decimal(book.best_ask)
    lines.append(f"  --- best bid {mid_bid} / best ask {mid_ask} ---")

    lines.append("  BIDS (best first)")
    if bids:
        for row in bids:
            lines.append(f"    {row}")
    else:
        lines.append("    (empty)")

    if book.is_empty():
        lines.append("  note: empty book (ticker was validated separately if shown)")
    return "\n".join(lines)


def format_account(
    balance: MarginBalance,
    positions: list[MarginPosition],
    risk: RiskSummary | None = None,
    risk_params: RiskParameters | None = None,
) -> str:
    lines = ["margin account"]
    lines.append(f"  settled_funds={fmt_decimal(balance.settled_funds)}")
    if risk is not None:
        lines.append(
            f"  account_leverage={risk.account_leverage}  "
            f"total_notional={fmt_decimal(risk.total_position_notional)}  "
            f"total_mm={fmt_decimal(risk.total_maintenance_margin)}"
        )
    if risk_params is not None:
        lines.append(
            f"  liq_threshold={risk_params.liquidation_margin_ratio_threshold}  "
            f"queue_threshold={risk_params.queue_entry_margin_ratio_threshold}"
        )

    lines.append("  subaccounts:")
    if not balance.subaccounts:
        lines.append("    (none)")
    for sub in balance.subaccounts:
        lines.append(
            f"    [{sub.subaccount}/{sub.subaccount_type}] "
            f"equity={fmt_decimal(sub.account_equity)}  "
            f"available={fmt_decimal(sub.available_balance)}  "
            f"im={fmt_decimal(sub.initial_margin)}  "
            f"mm={fmt_decimal(sub.maintenance_margin)}  "
            f"pos_value={fmt_decimal(sub.position_value)}"
        )

    lines.append("  positions:")
    if not positions:
        lines.append("    (none)")
    for pos in positions:
        lines.append(
            f"    {pos.market_ticker}  qty={fmt_decimal(pos.position)}  "
            f"entry={fmt_decimal(pos.entry_price)}  "
            f"mark={fmt_decimal(pos.mark_price)}  "
            f"uPnL={fmt_decimal(pos.unrealized_pnl)}  "
            f"liq={fmt_decimal(pos.estimated_liquidation_price)}  "
            f"lev={pos.position_leverage}"
        )
    return "\n".join(lines)


def format_watch_tick(book: OrderBook, reason: str) -> str:
    return (
        f"[{reason}] {book.ticker}  "
        f"bid={fmt_decimal(book.best_bid)}  ask={fmt_decimal(book.best_ask)}  "
        f"levels={len(book.bids)}/{len(book.asks)}  seq={book.seq}"
    )


def format_size_result(facts: MarketFacts, result) -> str:
    from margin.sizing import SizeResult

    assert isinstance(result, SizeResult)
    lines = [
        f"{facts.ticker} sizing",
        f"  contract_size={facts.contract_size}  "
        f"reporting_contract_size={facts.reporting_contract_size}  "
        f"underlying_multiplier={facts.underlying_multiplier}",
        f"  quantum={fmt_decimal(result.quantum)}  "
        f"minimum_quantity={fmt_decimal(result.minimum_quantity)}  "
        f"fractional={facts.fractional_trading_enabled}",
        f"  raw_contracts={fmt_decimal(result.raw_contracts_before_round)}  "
        f"contracts={fmt_decimal(result.contracts)}  "
        f"underlying_units={fmt_decimal(result.underlying_units)}  "
        f"notional≈{fmt_decimal(result.notional_usd)}",
    ]
    if result.ok:
        lines.append("  ok=true")
    else:
        lines.append(f"  ok=false  reason={result.reason}")
    return "\n".join(lines)


def format_dry_run(order) -> str:
    import json

    lines = [
        "DRY-RUN — order will NOT be sent",
        f"  method={order.method}  endpoint={order.endpoint}",
        f"  would_submit={order.would_submit}",
    ]
    for w in order.warnings:
        lines.append(f"  warning: {w}")
    lines.append("  payload:")
    lines.append(json.dumps(order.payload, indent=2))
    return "\n".join(lines)


def format_check_results(results) -> str:
    lines = ["pretrade checks:"]
    for r in results:
        mark = "PASS" if r.ok else "FAIL"
        lines.append(f"  [{mark}] {r.name}: {r.detail}")
    return "\n".join(lines)
