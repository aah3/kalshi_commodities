"""CFTC disaggregated COT via public Socrata. No API key."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from energy.data.http import cached_json

CFTC_DISAGG = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
WTI_MARKET = "WTI-PHYSICAL - NEW YORK MERCANTILE EXCHANGE"
WTI_CONTRACT_CODE = "067651"


def cot_url(market: str = WTI_MARKET, limit: int = 8, start: str | None = None) -> str:
    # Contract code is stable; the market name string has changed over time.
    where = f"cftc_contract_market_code='{WTI_CONTRACT_CODE}'"
    if start:
        where += f" AND report_date_as_yyyy_mm_dd>='{start}T00:00:00.000'"
    query = urlencode(
        {
            "$limit": str(limit),
            "$order": "report_date_as_yyyy_mm_dd DESC",
            "$where": where,
        }
    )
    return f"{CFTC_DISAGG}?{query}"


def parse_cot_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for raw in rows:
        try:
            mm_long = float(raw.get("m_money_positions_long_all") or 0)
            mm_short = float(raw.get("m_money_positions_short_all") or 0)
        except (TypeError, ValueError):
            continue
        out.append(
            {
                "date": str(raw.get("report_date_as_yyyy_mm_dd") or "")[:10],
                "market": raw.get("market_and_exchange_names"),
                "open_interest": _maybe_float(raw.get("open_interest_all")),
                "managed_money_long": mm_long,
                "managed_money_short": mm_short,
                "managed_money_net": mm_long - mm_short,
            }
        )
    return out


def latest_wti_cot(*, refresh: bool = False, limit: int = 8, start: str | None = None) -> dict[str, Any]:
    rows = parse_cot_rows(cached_json(cot_url(limit=limit, start=start), refresh=refresh))
    if not rows:
        return {"available": False, "reason": "no CFTC rows"}
    latest = rows[0]
    prev = rows[1] if len(rows) > 1 else None
    change = None if prev is None else latest["managed_money_net"] - prev["managed_money_net"]
    return {
        "available": True,
        "latest": latest,
        "wow_net_change": change,
        "history": rows,
    }


def _maybe_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    return float(value)
