"""JSONL record schema for margin market-data recordings."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

SCHEMA_VERSION = 1
ET = ZoneInfo("America/New_York")

# Known record_type values written by the recorder / backfill.
RECORD_TYPES = frozenset(
    {
        "meta",
        "session",
        "ws_book",
        "ws_ticker",
        "trade",
        "market_snapshot",
        "funding_estimate",
        "funding_historical",
        "premium_index",
        "risk_parameters",
        "fee_tiers",
        "auth_probe",
    }
)


def loads_api_json(text: str) -> Any:
    """Decode API JSON preserving numbers as strings (Decimal-safe)."""
    if not text:
        return None
    return json.loads(text, parse_float=str, parse_int=str)


def stringify_numbers(value: Any) -> Any:
    """Recursively convert ints/floats to strings; leave bool/None/str alone."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        # Avoid float repr surprises for ints that arrived as float JSON.
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(value, dict):
        return {str(k): stringify_numbers(v) for k, v in value.items()}
    if isinstance(value, list):
        return [stringify_numbers(v) for v in value]
    if isinstance(value, tuple):
        return [stringify_numbers(v) for v in value]
    return value


def now_timestamps() -> tuple[int, str, str]:
    """Return (ts_ms, ts_utc_iso, ts_et_iso) for wall-clock receive time."""
    now = datetime.now(timezone.utc)
    ts_ms = int(now.timestamp() * 1000)
    ts_utc = now.isoformat().replace("+00:00", "Z")
    ts_et = now.astimezone(ET).isoformat()
    return ts_ms, ts_utc, ts_et


def et_date_str(when: datetime | None = None) -> str:
    """Calendar date in America/New_York for daily file rotation."""
    dt = when or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ET).strftime("%Y-%m-%d")


def make_record(
    record_type: str,
    payload: Any,
    *,
    ticker: str | None = None,
    source_ts_ms: int | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build one schema-versioned record.

    ``payload`` should already use stringified API numerics where possible.
    ``source_ts_ms`` preserves exchange/API millisecond timestamps when present.
    """
    ts_ms, ts_utc, ts_et = now_timestamps()
    record: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "record_type": record_type,
        "ts_ms": ts_ms,
        "ts_utc": ts_utc,
        "ts_et": ts_et,
        "payload": stringify_numbers(payload),
    }
    if ticker is not None:
        record["ticker"] = ticker
    if source_ts_ms is not None:
        record["source_ts_ms"] = int(source_ts_ms)
    if extra:
        for key, value in extra.items():
            if key in record:
                continue
            record[key] = stringify_numbers(value)
    return record


def extract_source_ts_ms(payload: Any) -> int | None:
    """Best-effort pull of an ms timestamp from a raw API/WS payload."""
    if not isinstance(payload, dict):
        return None
    for key in (
        "sending_ts_ms",
        "ts_ms",
        "timestamp_ms",
        "created_ts_ms",
        "premium_index_ts_ms",
    ):
        raw = payload.get(key)
        if raw is None:
            continue
        try:
            return int(str(raw))
        except (TypeError, ValueError):
            continue
    # Nested mark objects: {"price": "...", "ts_ms": ...}
    for nested_key in ("reference_price", "settlement_mark_price", "liquidation_mark_price"):
        nested = payload.get(nested_key)
        if isinstance(nested, dict) and nested.get("ts_ms") is not None:
            try:
                return int(str(nested["ts_ms"]))
            except (TypeError, ValueError):
                pass
    return None
