"""Phase 2 REST client + CLI tests with mocked HTTP (no network)."""

from __future__ import annotations

import asyncio
import base64
import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from credentials.credential_manager import CredentialManager
from margin.client import (
    MarginClient,
    MarginNotFoundError,
    merge_positions_with_risk,
    parse_balance,
    parse_funding_estimate,
    parse_risk,
)


def _rsa_private_key_b64() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048, backend=default_backend())
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return base64.b64encode(pem).decode()


@pytest.fixture
def creds(monkeypatch) -> CredentialManager:
    b64 = _rsa_private_key_b64()
    monkeypatch.setenv("KALSHI_ENV", "demo")
    monkeypatch.setenv("KALSHI_DEMO_API_KEY_ID", "test-key-id")
    monkeypatch.setenv("KALSHI_DEMO_PRIVATE_KEY_B64", b64)
    return CredentialManager(env="demo")


class _FakeResponse:
    def __init__(self, status: int, payload: Any, headers: dict | None = None) -> None:
        self.status = status
        self.headers = headers or {}
        self._payload = payload
        self._text = (
            payload if isinstance(payload, str) else json.dumps(payload) if payload is not None else ""
        )

    async def text(self) -> str:
        return self._text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


class _ClientCtx:
    def __init__(self, creds, session):
        self._client = MarginClient(credentials=creds, session=session)

    async def __aenter__(self):
        return self._client

    async def __aexit__(self, *args):
        return None


def _sample_market(ticker: str = "KXWTIFUTURE") -> dict[str, Any]:
    return {
        "ticker": ticker,
        "title": "WTI",
        "underlying_ticker": "WTI",
        "contract_size": "0.010000",
        "reporting_contract_size": "100.000000",
        "underlying_multiplier": "1.000000",
        "tick_size": "0.0001",
        "status": "active",
        "fractional_trading_enabled": False,
        "minimum_quantity": "1.00",
        "funding_cap": 0.01,
        "funding_deadband": 0.0001,
        "funding_limit_unit": "dollar",
        "schedule": {"is_open": True, "next_close_ts": 1_700_000_000, "next_open_ts": None},
        "market_version": 1,
        "exchange_index": 1,
        "funding_invalid_premium_handling": "dampen",
        "halt_sources": [],
        "reference_price": {"price": "0.7654", "ts_ms": 1},
    }


def test_parse_funding_estimate_available_and_placeholder():
    ok = parse_funding_estimate(
        {
            "market_ticker": "KXWTIFUTURE",
            "funding_rate": -0.0005,
            "mark_price": "0.77",
            "next_funding_time": "2026-12-15T19:30:00Z",
            "computed_time": "2026-12-15T02:00:00Z",
        }
    )
    assert ok.available is True
    assert ok.funding_rate is not None

    empty = parse_funding_estimate({"next_funding_time": "0001-01-01T00:00:00Z"})
    assert empty.available is False


def test_parse_balance_and_risk_liquidation():
    bal = parse_balance(
        {
            "settled_funds": "1000.00",
            "subaccount_balances": [
                {
                    "subaccount": 0,
                    "subaccount_type": "cross",
                    "position_value": "10.00",
                    "account_equity": "1010.00",
                    "maintenance_margin": "2.00",
                    "initial_margin": "3.00",
                    "resting_orders_margin": "0.00",
                    "available_balance": "997.00",
                }
            ],
        }
    )
    assert bal.settled_funds is not None
    assert bal.subaccounts[0].available_balance is not None

    risk = parse_risk(
        {
            "account_leverage": 2.5,
            "total_position_notional": "100.00",
            "total_maintenance_margin": "40.00",
            "positions": [
                {
                    "subaccount": 0,
                    "subaccount_type": "cross",
                    "market_ticker": "KXWTIFUTURE",
                    "position": "10.00",
                    "mark_price": "0.77",
                    "position_notional": "7.70",
                    "is_portfolio": False,
                    "estimated_liquidation_price": "0.50",
                    "position_leverage": 5.0,
                }
            ],
        }
    )
    assert risk.positions[0].estimated_liquidation_price is not None

    from decimal import Decimal

    from margin.client import MarginPosition

    base = [
        MarginPosition(
            market_ticker="KXWTIFUTURE",
            position=Decimal("10.00"),
            entry_price=Decimal("0.70"),
            unrealized_pnl=Decimal("0.70"),
            fees=Decimal("0.01"),
            margin_used=Decimal("2.00"),
            roe=35.0,
            subaccount=0,
            subaccount_type="cross",
            is_portfolio=False,
        )
    ]
    merged = merge_positions_with_risk(base, risk)
    assert merged[0].estimated_liquidation_price == Decimal("0.50")
    assert merged[0].mark_price == Decimal("0.77")


def test_get_orderbook_and_funding(creds):
    async def _run():
        market = _sample_market()
        book_body = {
            "orderbook": {
                "bids": [["0.76", "10.00"], ["0.75", "5.00"]],
                "asks": [["0.78", "4.00"], ["0.77", "8.00"]],
            }
        }
        funding_body = {
            "market_ticker": "KXWTIFUTURE",
            "funding_rate": 0.001,
            "mark_price": "0.765",
            "next_funding_time": "2026-12-15T19:30:00Z",
            "computed_time": "2026-12-15T02:00:00Z",
        }

        def _request(method, url, headers=None):
            if url.endswith("/markets/KXWTIFUTURE"):
                return _FakeResponse(200, {"market": market})
            if "/orderbook" in url:
                return _FakeResponse(200, book_body)
            if "funding_rates/estimate" in url:
                return _FakeResponse(200, funding_body)
            raise AssertionError(url)

        session = MagicMock()
        session.request = MagicMock(side_effect=_request)
        client = MarginClient(credentials=creds, session=session)
        book = await client.get_orderbook("KXWTIFUTURE", depth=10)
        assert book.best_bid is not None
        assert book.best_ask is not None
        funding = await client.get_funding_estimate("KXWTIFUTURE")
        assert funding.available is True
        # Signing path excludes query string
        estimate_call = [c for c in session.request.call_args_list if "funding_rates" in c[0][1]][0]
        headers = estimate_call[1]["headers"]
        assert "KALSHI-ACCESS-SIGNATURE" in headers

    asyncio.run(_run())


def test_unknown_ticker_404_on_market(creds):
    async def _run():
        session = MagicMock()
        session.request = MagicMock(
            return_value=_FakeResponse(404, {"error": {"code": "not_found"}})
        )
        client = MarginClient(credentials=creds, session=session)
        with pytest.raises(MarginNotFoundError):
            await client.ensure_known_ticker("BOGUS")

    asyncio.run(_run())


def test_cli_book_unknown_ticker(creds, monkeypatch, capsys):
    from cli import cmd_book

    session = MagicMock()
    session.request = MagicMock(
        side_effect=lambda method, url, headers=None: (
            _FakeResponse(200, {"enabled": True})
            if url.endswith("/enabled")
            else _FakeResponse(404, {"error": {"code": "not_found"}})
        )
    )
    session.close = AsyncMock()
    monkeypatch.setattr("cli.MarginClient", lambda credentials=None: _ClientCtx(creds, session))
    monkeypatch.setattr("cli.CredentialManager", lambda: creds)

    code = asyncio.run(cmd_book("BOGUS"))
    assert code == 1
    out = capsys.readouterr().out
    assert "unknown ticker" in out
    assert "404" in out


def test_cli_book_prints_levels(creds, monkeypatch, capsys):
    from cli import cmd_book

    def _request(method, url, headers=None):
        if url.endswith("/enabled"):
            return _FakeResponse(200, {"enabled": True})
        if url.endswith("/markets/KXWTIFUTURE"):
            return _FakeResponse(200, {"market": _sample_market()})
        if "/orderbook" in url:
            return _FakeResponse(
                200,
                {
                    "orderbook": {
                        "bids": [["0.76", "10.00"]],
                        "asks": [["0.77", "8.00"]],
                    }
                },
            )
        if "funding_rates/estimate" in url:
            return _FakeResponse(
                200,
                {
                    "market_ticker": "KXWTIFUTURE",
                    "funding_rate": 0.001,
                    "mark_price": "0.765",
                    "next_funding_time": "2026-12-15T19:30:00Z",
                    "computed_time": "2026-12-15T02:00:00Z",
                },
            )
        raise AssertionError(url)

    session = MagicMock()
    session.request = MagicMock(side_effect=_request)
    session.close = AsyncMock()
    monkeypatch.setattr("cli.MarginClient", lambda credentials=None: _ClientCtx(creds, session))
    monkeypatch.setattr("cli.CredentialManager", lambda: creds)

    code = asyncio.run(cmd_book("KXWTIFUTURE", depth=5))
    assert code == 0
    out = capsys.readouterr().out
    assert "KXWTIFUTURE order book" in out
    assert "funding_cap=" in out
    assert "0.76" in out
    assert "0.77" in out


def test_cli_account(creds, monkeypatch, capsys):
    from cli import cmd_account

    def _request(method, url, headers=None):
        if url.endswith("/enabled"):
            return _FakeResponse(200, {"enabled": True})
        if "/balance" in url:
            return _FakeResponse(
                200,
                {
                    "settled_funds": "500.00",
                    "subaccount_balances": [
                        {
                            "subaccount": 0,
                            "subaccount_type": "cross",
                            "position_value": "0.00",
                            "account_equity": "500.00",
                            "maintenance_margin": "0.00",
                            "initial_margin": "0.00",
                            "resting_orders_margin": "0.00",
                            "available_balance": "500.00",
                        }
                    ],
                },
            )
        if url.endswith("/positions"):
            return _FakeResponse(200, {"positions": []})
        if url.endswith("/risk"):
            return _FakeResponse(
                200,
                {
                    "account_leverage": None,
                    "total_position_notional": "0.00",
                    "total_maintenance_margin": "0.00",
                    "positions": [],
                },
            )
        if url.endswith("/risk_parameters"):
            return _FakeResponse(
                200,
                {
                    "liquidation_margin_ratio_threshold": 1,
                    "queue_entry_margin_ratio_threshold": 0.91,
                    "initial_margin_multiplier": {"KXWTIFUTURE": 1.3},
                },
            )
        raise AssertionError(url)

    session = MagicMock()
    session.request = MagicMock(side_effect=_request)
    session.close = AsyncMock()
    monkeypatch.setattr("cli.MarginClient", lambda credentials=None: _ClientCtx(creds, session))
    monkeypatch.setattr("cli.CredentialManager", lambda: creds)

    code = asyncio.run(cmd_account())
    assert code == 0
    out = capsys.readouterr().out
    assert "settled_funds=500" in out
    assert "subaccounts:" in out
