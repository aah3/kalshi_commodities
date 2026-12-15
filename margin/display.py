"""Format Phase-1 market facts for CLI output."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from margin.client import MarketFacts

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
