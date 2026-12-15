"""
margin/client.py

Read-only signed HTTP client for Kalshi margin REST (Phase 1).
No orders, no WebSocket.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin

import aiohttp

import config
from credentials.credential_manager import CredentialManager
from credentials.clock_skew import offset_ms_from_http_date
from execution.rate_limiter import BucketType, RateLimiter


class MarginApiError(Exception):
    """Base error for margin REST failures."""

    def __init__(self, message: str, *, status: int | None = None, body: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = body


class MarginNotFoundError(MarginApiError):
    """Raised when GET /margin/markets/{ticker} returns 404 (unknown ticker)."""


@dataclass(frozen=True)
class MarketSchedule:
    is_open: bool | None
    next_open_ts: int | None
    next_close_ts: int | None


@dataclass(frozen=True)
class MarketFacts:
    ticker: str
    contract_size: str | None
    underlying_multiplier: str | None
    tick_size: str | None
    fractional_trading_enabled: bool | None
    status: str | None
    schedule: MarketSchedule


def _margin_relative(resource: str) -> str:
    """Path under /margin/ (no leading slash), e.g. enabled or markets/KXWTIFUTURE."""
    return resource.lstrip("/")


def _trade_api_path(resource: str) -> str:
    """
    Build the signed path including /trade-api/v2 (query string excluded by signer).

    resource examples: "enabled", "markets/KXWTIFUTURE"
    → /trade-api/v2/margin/enabled
    """
    return f"{config.TRADE_API_PREFIX}/margin/{_margin_relative(resource)}"


def _url(resource: str) -> str:
    """Absolute URL under the configured margin REST base (.../v2/margin/)."""
    base = config.MARGIN_REST_BASE
    if not base.endswith("/"):
        base = base + "/"
    return urljoin(base, _margin_relative(resource))


class MarginClient:
    """Async signed client for margin read endpoints."""

    def __init__(
        self,
        credentials: CredentialManager | None = None,
        rate_limiter: RateLimiter | None = None,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self._creds = credentials or CredentialManager()
        self._limiter = rate_limiter or RateLimiter()
        self._session = session
        self._owns_session = session is None

    async def __aenter__(self) -> "MarginClient":
        if self._session is None:
            self._session = aiohttp.ClientSession()
            self._owns_session = True
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()

    async def close(self) -> None:
        if self._owns_session and self._session is not None:
            await self._session.close()
            self._session = None

    async def get_enabled(self) -> bool:
        """GET /margin/enabled → whether margin is enabled for this account."""
        data = await self._request_json("GET", "enabled")
        if not isinstance(data, dict) or "enabled" not in data:
            raise MarginApiError(
                "Unexpected /margin/enabled response shape",
                body=data,
            )
        return bool(data["enabled"])

    async def get_market(self, ticker: str) -> MarketFacts:
        """
        GET /margin/markets/{ticker}.

        404 → MarginNotFoundError (unknown ticker), never treated as an empty book.
        """
        try:
            data = await self._request_json("GET", f"markets/{ticker}")
        except MarginNotFoundError:
            raise
        market = data.get("market") if isinstance(data, dict) else None
        if not isinstance(market, dict):
            raise MarginApiError(
                f"Unexpected /margin/markets/{ticker} response shape",
                body=data,
            )
        return parse_market_facts(market)

    async def _request_json(self, method: str, resource: str) -> Any:
        if self._session is None:
            self._session = aiohttp.ClientSession()
            self._owns_session = True

        path = _trade_api_path(resource)
        url = _url(resource)
        headers = self._creds.sign_request(method, path)

        await self._limiter.acquire(BucketType.READ)
        assert self._session is not None
        async with self._session.request(method, url, headers=headers) as resp:
            date_hdr = resp.headers.get("Date")
            if date_hdr:
                try:
                    self._creds.set_clock_offset_ms(offset_ms_from_http_date(date_hdr))
                except Exception:
                    pass

            if resp.status == 429:
                await self._limiter.on_429(BucketType.READ)
                raise MarginApiError("Rate limited (429)", status=429)

            body_text = await resp.text()
            body: Any
            if not body_text:
                body = None
            else:
                try:
                    body = json.loads(body_text)
                except Exception:
                    body = body_text

            if resp.status == 404:
                raise MarginNotFoundError(
                    f"Not found: margin/{resource}",
                    status=404,
                    body=body,
                )

            if resp.status >= 400:
                raise MarginApiError(
                    f"HTTP {resp.status} for margin/{resource}: {body}",
                    status=resp.status,
                    body=body,
                )

            self._limiter.reset_backoff(BucketType.READ)
            return body


def parse_market_facts(market: dict[str, Any]) -> MarketFacts:
    """Map a MarginMarket object into the Phase-1 CLI fields."""
    raw_sched = market.get("schedule")
    if isinstance(raw_sched, dict):
        schedule = MarketSchedule(
            is_open=_as_optional_bool(raw_sched.get("is_open")),
            next_open_ts=_as_optional_int(raw_sched.get("next_open_ts")),
            next_close_ts=_as_optional_int(raw_sched.get("next_close_ts")),
        )
    else:
        # Null schedule means 24/7 per Kalshi docs.
        schedule = MarketSchedule(is_open=True, next_open_ts=None, next_close_ts=None)

    return MarketFacts(
        ticker=str(market.get("ticker", "")),
        contract_size=_as_optional_str(market.get("contract_size")),
        underlying_multiplier=_as_optional_str(market.get("underlying_multiplier")),
        tick_size=_as_optional_str(market.get("tick_size")),
        fractional_trading_enabled=_as_optional_bool(market.get("fractional_trading_enabled")),
        status=_as_optional_str(market.get("status")),
        schedule=schedule,
    )


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _as_optional_bool(value: Any) -> bool | None:
    if value is None:
        return None
    return bool(value)


def _as_optional_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
