"""
margin/client.py

Signed HTTP client for Kalshi margin REST (Phase 1–4).
Order create/cancel use the WRITE rate-limit bucket. Callers must enforce
safety gates before invoking write methods.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode, urljoin

import aiohttp

import config
from credentials.clock_skew import offset_ms_from_http_date
from credentials.credential_manager import CredentialManager
from execution.rate_limiter import BucketType, RateLimiter
from margin.decimal_util import to_decimal
from margin.orderbook import OrderBook, parse_rest_orderbook


class MarginApiError(Exception):
    """Base error for margin REST failures."""

    def __init__(self, message: str, *, status: int | None = None, body: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = body


class MarginNotFoundError(MarginApiError):
    """Raised when GET /margin/markets/{ticker} (or orderbook) returns 404."""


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
    funding_cap: Decimal | None = None
    funding_deadband: Decimal | None = None
    funding_limit_unit: str | None = None
    reference_price: Decimal | None = None
    minimum_quantity: str | None = None
    reporting_contract_size: str | None = None
    leverage_estimate: Decimal | None = None


@dataclass(frozen=True)
class FundingEstimate:
    market_ticker: str | None
    funding_rate: Decimal | None
    mark_price: Decimal | None
    next_funding_time: str | None
    computed_time: str | None
    premium_index: Decimal | None
    available: bool


@dataclass(frozen=True)
class SubaccountBalance:
    subaccount: int
    subaccount_type: str | None
    position_value: Decimal | None
    account_equity: Decimal | None
    maintenance_margin: Decimal | None
    initial_margin: Decimal | None
    resting_orders_margin: Decimal | None
    available_balance: Decimal | None


@dataclass(frozen=True)
class MarginBalance:
    settled_funds: Decimal | None
    subaccounts: tuple[SubaccountBalance, ...]


@dataclass(frozen=True)
class MarginPosition:
    market_ticker: str
    position: Decimal | None
    entry_price: Decimal | None
    unrealized_pnl: Decimal | None
    fees: Decimal | None
    margin_used: Decimal | None
    roe: float | None
    subaccount: int | None
    subaccount_type: str | None
    is_portfolio: bool | None
    estimated_liquidation_price: Decimal | None = None
    mark_price: Decimal | None = None
    position_leverage: float | None = None


@dataclass(frozen=True)
class RiskSummary:
    account_leverage: float | None
    total_position_notional: Decimal | None
    total_maintenance_margin: Decimal | None
    positions: tuple[MarginPosition, ...]


@dataclass(frozen=True)
class RiskParameters:
    liquidation_margin_ratio_threshold: float | None
    queue_entry_margin_ratio_threshold: float | None
    initial_margin_multiplier: dict[str, float]


def _margin_relative(resource: str) -> str:
    return resource.lstrip("/")


def _trade_api_path(resource: str) -> str:
    """Signed path including /trade-api/v2 (query string excluded by signer)."""
    return f"{config.TRADE_API_PREFIX}/margin/{_margin_relative(resource)}"


def _url(resource: str) -> str:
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
        data = await self._request_json("GET", "enabled")
        if not isinstance(data, dict) or "enabled" not in data:
            raise MarginApiError("Unexpected /margin/enabled response shape", body=data)
        return bool(data["enabled"])

    async def get_market(self, ticker: str) -> MarketFacts:
        """GET /margin/markets/{ticker}. 404 → MarginNotFoundError."""
        data = await self._request_json("GET", f"markets/{ticker}")
        market = data.get("market") if isinstance(data, dict) else None
        if not isinstance(market, dict):
            raise MarginApiError(
                f"Unexpected /margin/markets/{ticker} response shape",
                body=data,
            )
        return parse_market_facts(market)

    async def ensure_known_ticker(self, ticker: str) -> MarketFacts:
        """Resolve ticker via Get Market; raises MarginNotFoundError on 404."""
        return await self.get_market(ticker)

    async def get_orderbook(self, ticker: str, *, depth: int | None = None) -> OrderBook:
        """
        GET /margin/markets/{ticker}/orderbook.

        Prefer ``ensure_known_ticker`` first when distinguishing unknown tickers
        from an empty book; this endpoint also 404s for unknown markets.
        """
        params = {}
        if depth is not None:
            params["depth"] = str(depth)
        data = await self._request_json(
            "GET",
            f"markets/{ticker}/orderbook",
            params=params or None,
        )
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected orderbook response shape", body=data)
        try:
            return parse_rest_orderbook(ticker, data)
        except ValueError as exc:
            raise MarginApiError(str(exc), body=data) from exc

    async def get_funding_estimate(self, ticker: str) -> FundingEstimate:
        """
        GET /margin/funding_rates/estimate?ticker=...

        Unknown tickers return 200 with placeholder next_funding_time and no
        estimate fields — callers should use ensure_known_ticker for 404 checks.
        """
        data = await self._request_json(
            "GET",
            "funding_rates/estimate",
            params={"ticker": ticker},
        )
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected funding estimate response", body=data)
        return parse_funding_estimate(data)

    async def get_balance(self, *, compute_available_balance: bool = True) -> MarginBalance:
        """GET /margin/balance (auth required)."""
        params = {"compute_available_balance": "true"} if compute_available_balance else None
        data = await self._request_json("GET", "balance", params=params)
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected /margin/balance response", body=data)
        return parse_balance(data)

    async def get_positions(self, *, ticker: str | None = None) -> list[MarginPosition]:
        """GET /margin/positions (auth required)."""
        params = {"ticker": ticker} if ticker else None
        data = await self._request_json("GET", "positions", params=params)
        if not isinstance(data, dict) or "positions" not in data:
            raise MarginApiError("Unexpected /margin/positions response", body=data)
        raw = data.get("positions") or []
        return [parse_position(p) for p in raw if isinstance(p, dict)]

    async def get_risk(self) -> RiskSummary:
        """GET /margin/risk — leverage and estimated_liquidation_price (auth)."""
        data = await self._request_json("GET", "risk")
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected /margin/risk response", body=data)
        return parse_risk(data)

    async def get_risk_parameters(self) -> RiskParameters:
        """GET /margin/risk_parameters (public)."""
        data = await self._request_json("GET", "risk_parameters")
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected /margin/risk_parameters response", body=data)
        return parse_risk_parameters(data)

    async def create_order(self, payload: dict[str, Any]) -> dict[str, Any]:
        """POST /margin/orders — rate-limited write. Returns create response body."""
        data = await self._request_json(
            "POST",
            "orders",
            json_body=payload,
            bucket=BucketType.WRITE,
        )
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected create-order response", body=data)
        return data

    async def get_order(self, order_id: str) -> dict[str, Any]:
        """GET /margin/orders/{order_id} → order object."""
        data = await self._request_json("GET", f"orders/{order_id}")
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected get-order response", body=data)
        order = data.get("order", data)
        if not isinstance(order, dict):
            raise MarginApiError("Unexpected get-order shape", body=data)
        return order

    async def list_orders(
        self,
        *,
        ticker: str | None = None,
        status: str | None = None,
        limit: int = 200,
        cursor: str | None = None,
        subaccount: int | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """GET /margin/orders → (orders, next_cursor)."""
        params: dict[str, str] = {"limit": str(limit)}
        if ticker:
            params["ticker"] = ticker
        if status:
            params["status"] = status
        if cursor:
            params["cursor"] = cursor
        if subaccount is not None:
            params["subaccount"] = str(subaccount)
        data = await self._request_json("GET", "orders", params=params)
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected list-orders response", body=data)
        orders = [o for o in (data.get("orders") or []) if isinstance(o, dict)]
        next_cursor = data.get("cursor") or None
        return orders, next_cursor if next_cursor else None

    async def cancel_order(
        self,
        order_id: str,
        *,
        subaccount: int | None = None,
    ) -> dict[str, Any]:
        """DELETE /margin/orders/{order_id}."""
        params = {"subaccount": str(subaccount)} if subaccount is not None else None
        data = await self._request_json(
            "DELETE",
            f"orders/{order_id}",
            params=params,
            bucket=BucketType.WRITE,
        )
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected cancel-order response", body=data)
        return data

    async def list_fills(
        self,
        *,
        ticker: str | None = None,
        limit: int = 100,
        cursor: str | None = None,
        subaccount: int | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """GET /margin/fills → (fills, next_cursor). Filter ticker client-side if needed."""
        params: dict[str, str] = {"limit": str(limit)}
        if cursor:
            params["cursor"] = cursor
        if subaccount is not None:
            params["subaccount"] = str(subaccount)
        data = await self._request_json("GET", "fills", params=params)
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected fills response", body=data)
        fills = [f for f in (data.get("fills") or []) if isinstance(f, dict)]
        if ticker:
            fills = [f for f in fills if f.get("ticker") == ticker]
        next_cursor = data.get("cursor") or None
        return fills, next_cursor if next_cursor else None

    async def list_markets(
        self,
        *,
        status: str | None = None,
        limit: int = 200,
        cursor: str | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """GET /margin/markets (public list)."""
        params: dict[str, str] = {"limit": str(limit)}
        if status:
            params["status"] = status
        if cursor:
            params["cursor"] = cursor
        data = await self._request_json("GET", "markets", params=params)
        if not isinstance(data, dict):
            raise MarginApiError("Unexpected markets list response", body=data)
        markets = [m for m in (data.get("markets") or []) if isinstance(m, dict)]
        next_cursor = data.get("cursor") or None
        return markets, next_cursor if next_cursor else None

    async def request_json(
        self,
        method: str,
        resource: str,
        *,
        params: dict[str, str] | None = None,
        numbers_as_strings: bool = False,
        json_body: dict[str, Any] | None = None,
        bucket: BucketType = BucketType.READ,
    ) -> Any:
        """
        Public request helper for research/recording modules.

        When ``numbers_as_strings`` is True, JSON numbers are decoded as strings
        so recorders can persist raw API values without float coercion.
        """
        return await self._request_json(
            method,
            resource,
            params=params,
            json_body=json_body,
            bucket=bucket,
            numbers_as_strings=numbers_as_strings,
        )

    async def _request_json(
        self,
        method: str,
        resource: str,
        *,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        bucket: BucketType = BucketType.READ,
        numbers_as_strings: bool = False,
    ) -> Any:
        if self._session is None:
            self._session = aiohttp.ClientSession()
            self._owns_session = True

        path = _trade_api_path(resource)
        url = _url(resource)
        if params:
            url = f"{url}?{urlencode(params)}"
        headers = self._creds.sign_request(method, path)

        await self._limiter.acquire(bucket)
        assert self._session is not None
        kwargs: dict[str, Any] = {"headers": headers}
        if json_body is not None:
            kwargs["json"] = json_body
        async with self._session.request(method, url, **kwargs) as resp:
            date_hdr = resp.headers.get("Date")
            if date_hdr:
                try:
                    self._creds.set_clock_offset_ms(offset_ms_from_http_date(date_hdr))
                except Exception:
                    pass

            if resp.status == 429:
                await self._limiter.on_429(bucket)
                raise MarginApiError("Rate limited (429)", status=429)

            body_text = await resp.text()
            if not body_text:
                body: Any = None
            else:
                try:
                    if numbers_as_strings:
                        body = json.loads(
                            body_text,
                            parse_float=str,
                            parse_int=str,
                        )
                    else:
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

            self._limiter.reset_backoff(bucket)
            return body


def parse_market_facts(market: dict[str, Any]) -> MarketFacts:
    raw_sched = market.get("schedule")
    if isinstance(raw_sched, dict):
        schedule = MarketSchedule(
            is_open=_as_optional_bool(raw_sched.get("is_open")),
            next_open_ts=_as_optional_int(raw_sched.get("next_open_ts")),
            next_close_ts=_as_optional_int(raw_sched.get("next_close_ts")),
        )
    else:
        schedule = MarketSchedule(is_open=True, next_open_ts=None, next_close_ts=None)

    ref = market.get("reference_price")
    ref_price = None
    if isinstance(ref, dict):
        ref_price = to_decimal(ref.get("price"))

    return MarketFacts(
        ticker=str(market.get("ticker", "")),
        contract_size=_as_optional_str(market.get("contract_size")),
        underlying_multiplier=_as_optional_str(market.get("underlying_multiplier")),
        tick_size=_as_optional_str(market.get("tick_size")),
        fractional_trading_enabled=_as_optional_bool(market.get("fractional_trading_enabled")),
        status=_as_optional_str(market.get("status")),
        schedule=schedule,
        funding_cap=to_decimal(market.get("funding_cap")),
        funding_deadband=to_decimal(market.get("funding_deadband")),
        funding_limit_unit=_as_optional_str(market.get("funding_limit_unit")),
        reference_price=ref_price,
        minimum_quantity=_as_optional_str(market.get("minimum_quantity")),
        reporting_contract_size=_as_optional_str(market.get("reporting_contract_size")),
        leverage_estimate=to_decimal(market.get("leverage_estimate")),
    )


def parse_funding_estimate(data: dict[str, Any]) -> FundingEstimate:
    next_ft = _as_optional_str(data.get("next_funding_time"))
    available = bool(
        data.get("market_ticker")
        and data.get("funding_rate") is not None
        and data.get("mark_price") is not None
    )
    return FundingEstimate(
        market_ticker=_as_optional_str(data.get("market_ticker")),
        funding_rate=to_decimal(data.get("funding_rate")),
        mark_price=to_decimal(data.get("mark_price")),
        next_funding_time=next_ft,
        computed_time=_as_optional_str(data.get("computed_time")),
        premium_index=to_decimal(data.get("premium_index")),
        available=available,
    )


def parse_balance(data: dict[str, Any]) -> MarginBalance:
    subs_raw = data.get("subaccount_balances") or []
    subs: list[SubaccountBalance] = []
    for item in subs_raw:
        if not isinstance(item, dict):
            continue
        subs.append(
            SubaccountBalance(
                subaccount=int(item.get("subaccount", 0)),
                subaccount_type=_as_optional_str(item.get("subaccount_type")),
                position_value=to_decimal(item.get("position_value")),
                account_equity=to_decimal(item.get("account_equity")),
                maintenance_margin=to_decimal(item.get("maintenance_margin")),
                initial_margin=to_decimal(item.get("initial_margin")),
                resting_orders_margin=to_decimal(item.get("resting_orders_margin")),
                available_balance=to_decimal(item.get("available_balance")),
            )
        )
    return MarginBalance(
        settled_funds=to_decimal(data.get("settled_funds")),
        subaccounts=tuple(subs),
    )


def parse_position(raw: dict[str, Any]) -> MarginPosition:
    return MarginPosition(
        market_ticker=str(raw.get("market_ticker", "")),
        position=to_decimal(raw.get("position")),
        entry_price=to_decimal(raw.get("entry_price")),
        unrealized_pnl=to_decimal(raw.get("unrealized_pnl")),
        fees=to_decimal(raw.get("fees")),
        margin_used=to_decimal(raw.get("margin_used")),
        roe=_as_optional_float(raw.get("roe")),
        subaccount=_as_optional_int(raw.get("subaccount")),
        subaccount_type=_as_optional_str(raw.get("subaccount_type")),
        is_portfolio=_as_optional_bool(raw.get("is_portfolio")),
        estimated_liquidation_price=to_decimal(raw.get("estimated_liquidation_price")),
        mark_price=to_decimal(raw.get("mark_price")),
        position_leverage=_as_optional_float(raw.get("position_leverage")),
    )


def parse_risk(data: dict[str, Any]) -> RiskSummary:
    positions = tuple(
        parse_position(p) for p in (data.get("positions") or []) if isinstance(p, dict)
    )
    return RiskSummary(
        account_leverage=_as_optional_float(data.get("account_leverage")),
        total_position_notional=to_decimal(data.get("total_position_notional")),
        total_maintenance_margin=to_decimal(data.get("total_maintenance_margin")),
        positions=positions,
    )


def parse_risk_parameters(data: dict[str, Any]) -> RiskParameters:
    mult_raw = data.get("initial_margin_multiplier") or {}
    mult: dict[str, float] = {}
    if isinstance(mult_raw, dict):
        for k, v in mult_raw.items():
            try:
                mult[str(k)] = float(v)
            except (TypeError, ValueError):
                continue
    return RiskParameters(
        liquidation_margin_ratio_threshold=_as_optional_float(
            data.get("liquidation_margin_ratio_threshold")
        ),
        queue_entry_margin_ratio_threshold=_as_optional_float(
            data.get("queue_entry_margin_ratio_threshold")
        ),
        initial_margin_multiplier=mult,
    )


def merge_positions_with_risk(
    positions: list[MarginPosition],
    risk: RiskSummary,
) -> list[MarginPosition]:
    """Attach estimated_liquidation_price / mark from /margin/risk onto /positions rows."""
    by_key = {
        (p.market_ticker, p.subaccount): p for p in risk.positions
    }
    merged: list[MarginPosition] = []
    for pos in positions:
        risk_pos = by_key.get((pos.market_ticker, pos.subaccount))
        if risk_pos is None:
            merged.append(pos)
            continue
        merged.append(
            MarginPosition(
                market_ticker=pos.market_ticker,
                position=pos.position,
                entry_price=pos.entry_price,
                unrealized_pnl=pos.unrealized_pnl,
                fees=pos.fees,
                margin_used=pos.margin_used,
                roe=pos.roe,
                subaccount=pos.subaccount,
                subaccount_type=pos.subaccount_type,
                is_portfolio=pos.is_portfolio,
                estimated_liquidation_price=risk_pos.estimated_liquidation_price,
                mark_price=risk_pos.mark_price,
                position_leverage=risk_pos.position_leverage,
            )
        )
    return merged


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


def _as_optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
