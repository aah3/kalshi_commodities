"""Unit tests for margin client with mocked HTTP (no network)."""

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
from margin.client import MarginClient, MarginNotFoundError, parse_market_facts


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


def _sample_market(ticker: str = "KXWTIFUTURE") -> dict[str, Any]:
    return {
        "ticker": ticker,
        "title": "WTI",
        "underlying_ticker": "WTI",
        "contract_size": "100.000000",
        "reporting_contract_size": "100.000000",
        "underlying_multiplier": "1.000000",
        "tick_size": "0.0100",
        "status": "active",
        "fractional_trading_enabled": True,
        "minimum_quantity": "0.01",
        "schedule": {
            "is_open": True,
            "next_close_ts": 1_700_000_000,
            "next_open_ts": None,
        },
        "market_version": 1,
        "exchange_index": 1,
        "funding_deadband": 0,
        "funding_cap": 1,
        "funding_limit_unit": "dollar",
        "funding_invalid_premium_handling": "dampen",
        "halt_sources": [],
    }


def test_parse_market_facts():
    facts = parse_market_facts(_sample_market())
    assert facts.ticker == "KXWTIFUTURE"
    assert facts.contract_size == "100.000000"
    assert facts.underlying_multiplier == "1.000000"
    assert facts.tick_size == "0.0100"
    assert facts.fractional_trading_enabled is True
    assert facts.status == "active"
    assert facts.schedule.is_open is True
    assert facts.schedule.next_close_ts == 1_700_000_000
    assert facts.schedule.next_open_ts is None


def test_parse_null_schedule_means_always_open():
    m = _sample_market()
    m["schedule"] = None
    facts = parse_market_facts(m)
    assert facts.schedule.is_open is True
    assert facts.schedule.next_open_ts is None
    assert facts.schedule.next_close_ts is None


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

    async def json(self, content_type=None):
        if isinstance(self._payload, str):
            return json.loads(self._payload)
        return self._payload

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


def test_get_enabled_true(creds):
    async def _run():
        session = MagicMock()
        session.request = MagicMock(return_value=_FakeResponse(200, {"enabled": True}))
        client = MarginClient(credentials=creds, session=session)
        assert await client.get_enabled() is True
        call_args = session.request.call_args
        assert call_args[0][0] == "GET"
        assert call_args[0][1].endswith("/margin/enabled")
        headers = call_args[1]["headers"]
        assert "KALSHI-ACCESS-KEY" in headers
        assert "KALSHI-ACCESS-SIGNATURE" in headers
        assert "KALSHI-ACCESS-TIMESTAMP" in headers

    asyncio.run(_run())


def test_get_market_ok(creds):
    async def _run():
        session = MagicMock()
        session.request = MagicMock(
            return_value=_FakeResponse(200, {"market": _sample_market("KXWTIFUTURE")})
        )
        client = MarginClient(credentials=creds, session=session)
        facts = await client.get_market("KXWTIFUTURE")
        assert facts.ticker == "KXWTIFUTURE"
        assert facts.contract_size == "100.000000"

    asyncio.run(_run())


def test_get_market_404_is_unknown_ticker(creds):
    async def _run():
        session = MagicMock()
        session.request = MagicMock(
            return_value=_FakeResponse(404, {"code": "not_found", "message": "not found"})
        )
        client = MarginClient(credentials=creds, session=session)
        with pytest.raises(MarginNotFoundError) as excinfo:
            await client.get_market("NOT_A_REAL_TICKER")
        assert excinfo.value.status == 404

    asyncio.run(_run())


def test_cli_markets_prints_five_rows(creds, monkeypatch, capsys):
    from cli import cmd_markets
    import config

    responses = {
        "enabled": _FakeResponse(200, {"enabled": True}),
    }
    for t in config.ENERGY_TICKERS:
        responses[f"markets/{t}"] = _FakeResponse(200, {"market": _sample_market(t)})

    def _request(method, url, headers=None):
        # .../trade-api/v2/margin/<resource>
        rel = url.rstrip("/").split("/margin/", 1)[-1]
        return responses[rel]

    session = MagicMock()
    session.request = MagicMock(side_effect=_request)
    session.close = AsyncMock()

    monkeypatch.setattr("cli.MarginClient", lambda credentials=None: _ClientCtx(creds, session))
    monkeypatch.setattr("cli.CredentialManager", lambda: creds)

    code = asyncio.run(cmd_markets())
    assert code == 0
    out = capsys.readouterr().out
    for t in config.ENERGY_TICKERS:
        assert t in out
    assert out.count("contract_size=") == len(config.ENERGY_TICKERS)


def test_cli_reports_margin_not_enabled(creds, monkeypatch, capsys):
    from cli import cmd_markets

    session = MagicMock()
    session.request = MagicMock(return_value=_FakeResponse(200, {"enabled": False}))
    session.close = AsyncMock()
    monkeypatch.setattr("cli.MarginClient", lambda credentials=None: _ClientCtx(creds, session))
    monkeypatch.setattr("cli.CredentialManager", lambda: creds)

    code = asyncio.run(cmd_markets())
    assert code == 1
    err = capsys.readouterr().err
    assert "not enabled" in err.lower()


def test_cli_unknown_ticker_404(creds, monkeypatch, capsys):
    from cli import cmd_markets

    def _request(method, url, headers=None):
        if url.endswith("/margin/enabled"):
            return _FakeResponse(200, {"enabled": True})
        return _FakeResponse(404, {"code": "not_found"})

    session = MagicMock()
    session.request = MagicMock(side_effect=_request)
    session.close = AsyncMock()
    monkeypatch.setattr("cli.MarginClient", lambda credentials=None: _ClientCtx(creds, session))
    monkeypatch.setattr("cli.CredentialManager", lambda: creds)

    code = asyncio.run(cmd_markets(["BOGUS"]))
    assert code == 1
    out = capsys.readouterr().out
    assert "unknown ticker (HTTP 404)" in out
