"""
margin/market_data.py

Additional read-only margin REST helpers for recording / research.
Kept separate from order modules to reduce merge conflicts with live-order work.

Auth notes (unauthenticated prod probes, 2026-12-15):
  PUBLIC (200 without keys): markets, orderbook, funding estimate/historical,
    premium_index, trades, risk_parameters
  AUTH REQUIRED (401): fee_tiers, balance, account funding_history
  NOT FOUND (404): fee_schedule, fees
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from margin.client import MarginApiError, MarginClient


@dataclass(frozen=True)
class TradesPage:
    trades: list[dict[str, Any]]
    cursor: str | None
    raw: dict[str, Any]


@dataclass(frozen=True)
class AuthProbeResult:
    endpoint: str
    status: int | None
    ok: bool
    requires_auth: bool
    detail: str | None = None


async def get_market_raw(client: MarginClient, ticker: str) -> dict[str, Any]:
    """GET /margin/markets/{ticker} with numeric fields preserved as strings."""
    data = await client.request_json(
        "GET",
        f"markets/{ticker}",
        numbers_as_strings=True,
    )
    if not isinstance(data, dict) or "market" not in data:
        raise MarginApiError(f"Unexpected market response for {ticker}", body=data)
    return data


async def get_historical_funding_rates(
    client: MarginClient,
    ticker: str,
    *,
    start_ts: int | None = None,
    end_ts: int | None = None,
) -> dict[str, Any]:
    """
    GET /margin/funding_rates/historical — public.

    Shape: ``{"funding_rates":[{"funding_rate","funding_time","mark_price","market_ticker"}, ...]}``
    ``start_ts`` / ``end_ts`` are optional Unix seconds.
    """
    params: dict[str, str] = {"ticker": ticker}
    if start_ts is not None:
        params["start_ts"] = str(int(start_ts))
    if end_ts is not None:
        params["end_ts"] = str(int(end_ts))
    data = await client.request_json(
        "GET",
        "funding_rates/historical",
        params=params,
        numbers_as_strings=True,
    )
    if not isinstance(data, dict) or "funding_rates" not in data:
        raise MarginApiError("Unexpected historical funding response", body=data)
    return data


async def get_premium_index(
    client: MarginClient,
    ticker: str,
    *,
    start_ts: int,
    end_ts: int,
) -> dict[str, Any]:
    """
    GET /margin/funding_rates/premium_index — public.

    Shape: ``{"points":[{"second_ts":"RFC3339","premium_index":"..."}, ...]}``
    """
    data = await client.request_json(
        "GET",
        "funding_rates/premium_index",
        params={
            "ticker": ticker,
            "start_ts": str(int(start_ts)),
            "end_ts": str(int(end_ts)),
        },
        numbers_as_strings=True,
    )
    if not isinstance(data, dict) or "points" not in data:
        raise MarginApiError("Unexpected premium_index response", body=data)
    return data


async def get_trades(
    client: MarginClient,
    ticker: str,
    *,
    limit: int = 100,
    cursor: str | None = None,
) -> TradesPage:
    """
    GET /margin/trades?ticker= — public, cursor-paginated.

    Shape: ``{"trades":[...], "cursor":"..."}``
    Trade fields: trade_id, ticker, price, count, taker_side, created_time, is_block_trade.
    """
    params: dict[str, str] = {"ticker": ticker, "limit": str(limit)}
    if cursor:
        params["cursor"] = cursor
    data = await client.request_json(
        "GET",
        "trades",
        params=params,
        numbers_as_strings=True,
    )
    if not isinstance(data, dict) or "trades" not in data:
        raise MarginApiError("Unexpected trades response", body=data)
    trades = [t for t in (data.get("trades") or []) if isinstance(t, dict)]
    next_cursor = data.get("cursor")
    cursor_s = str(next_cursor) if next_cursor else None
    return TradesPage(trades=trades, cursor=cursor_s, raw=data)


async def get_fee_tiers(client: MarginClient) -> dict[str, Any]:
    """GET /margin/fee_tiers — authenticated (401 without keys / bad token)."""
    data = await client.request_json("GET", "fee_tiers", numbers_as_strings=True)
    if not isinstance(data, dict):
        raise MarginApiError("Unexpected fee_tiers response", body=data)
    return data


async def get_risk_parameters_raw(client: MarginClient) -> dict[str, Any]:
    """GET /margin/risk_parameters — public; string-preserving."""
    data = await client.request_json("GET", "risk_parameters", numbers_as_strings=True)
    if not isinstance(data, dict):
        raise MarginApiError("Unexpected risk_parameters response", body=data)
    return data


async def get_funding_estimate_raw(client: MarginClient, ticker: str) -> dict[str, Any]:
    """GET /margin/funding_rates/estimate — public; string-preserving."""
    data = await client.request_json(
        "GET",
        "funding_rates/estimate",
        params={"ticker": ticker},
        numbers_as_strings=True,
    )
    if not isinstance(data, dict):
        raise MarginApiError("Unexpected funding estimate response", body=data)
    return data


async def probe_endpoint_auth(
    client: MarginClient,
    resource: str,
    *,
    params: dict[str, str] | None = None,
) -> AuthProbeResult:
    """
    Probe whether an endpoint needs auth by performing a signed GET and
    classifying 401 vs success / other errors.
    """
    try:
        await client.request_json("GET", resource, params=params, numbers_as_strings=True)
        return AuthProbeResult(
            endpoint=resource,
            status=200,
            ok=True,
            requires_auth=False,
        )
    except MarginApiError as exc:
        status = exc.status
        requires_auth = status == 401
        return AuthProbeResult(
            endpoint=resource,
            status=status,
            ok=False,
            requires_auth=requires_auth,
            detail=str(exc),
        )


__all__ = [
    "AuthProbeResult",
    "TradesPage",
    "get_fee_tiers",
    "get_funding_estimate_raw",
    "get_historical_funding_rates",
    "get_market_raw",
    "get_premium_index",
    "get_risk_parameters_raw",
    "get_trades",
    "probe_endpoint_auth",
]
