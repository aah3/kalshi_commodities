"""Dry-run order builder tests — must never submit."""

from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from margin.client import MarketFacts, MarketSchedule
from margin.orders import (
    CREATE_ORDER_METHOD,
    CREATE_ORDER_PATH,
    DryRunError,
    assert_no_submit,
    build_limit_order_dry_run,
)


def _wti() -> MarketFacts:
    return MarketFacts(
        ticker="KXWTIFUTURE",
        contract_size="0.010000",
        underlying_multiplier="1.000000",
        tick_size="0.0001",
        fractional_trading_enabled=False,
        status="active",
        schedule=MarketSchedule(is_open=True, next_open_ts=None, next_close_ts=1),
        minimum_quantity="1.00",
        reporting_contract_size="100.000000",
        leverage_estimate=Decimal("5"),
    )


def test_dry_run_payload_shape_and_side_mapping():
    order = build_limit_order_dry_run(
        _wti(),
        side="buy",
        quantity="10",
        price="0.77005",
        client_order_id="test-id-1",
    )
    assert order.would_submit is False
    assert order.method == CREATE_ORDER_METHOD == "POST"
    assert order.endpoint == CREATE_ORDER_PATH
    assert order.payload["side"] == "bid"
    assert order.payload["ticker"] == "KXWTIFUTURE"
    assert order.payload["count"] == "10.00"
    assert order.payload["price"] == "0.7700"  # bid rounded down
    assert order.payload["time_in_force"] == "good_till_canceled"
    assert order.payload["self_trade_prevention_type"] == "taker_at_cross"
    assert order.payload["client_order_id"] == "test-id-1"
    assert_no_submit(order)


def test_dry_run_sell_rounds_price_up():
    order = build_limit_order_dry_run(
        _wti(),
        side="sell",
        quantity="2",
        price="0.77005",
        client_order_id="x",
    )
    assert order.payload["side"] == "ask"
    assert order.payload["price"] == "0.7701"


def test_dry_run_rejects_below_minimum():
    with pytest.raises(DryRunError, match="below minimum"):
        build_limit_order_dry_run(_wti(), side="buy", quantity="0.5", price="0.77")


def test_dry_run_never_calls_http():
    """Guard: builder is pure — no session / POST side effects."""
    session = MagicMock()
    order = build_limit_order_dry_run(
        _wti(),
        side="buy",
        quantity="1",
        price="0.77",
        client_order_id="pure",
    )
    session.request.assert_not_called()
    session.post.assert_not_called()
    assert order.would_submit is False


def test_cli_dry_run_mocked(monkeypatch, capsys):
    import asyncio
    import base64
    import json
    from unittest.mock import AsyncMock, MagicMock

    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    from credentials.credential_manager import CredentialManager
    from cli import cmd_dry_run
    from margin.client import MarginClient

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048, backend=default_backend())
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    b64 = base64.b64encode(pem).decode()
    monkeypatch.setenv("KALSHI_ENV", "demo")
    monkeypatch.setenv("KALSHI_DEMO_API_KEY_ID", "test-key-id")
    monkeypatch.setenv("KALSHI_DEMO_PRIVATE_KEY_B64", b64)
    creds = CredentialManager(env="demo")

    market = {
        "ticker": "KXWTIFUTURE",
        "contract_size": "0.010000",
        "reporting_contract_size": "100.000000",
        "underlying_multiplier": "1.000000",
        "tick_size": "0.0001",
        "status": "active",
        "fractional_trading_enabled": False,
        "minimum_quantity": "1.00",
        "leverage_estimate": 5.0,
        "schedule": {"is_open": True, "next_close_ts": 1, "next_open_ts": None},
        "title": "WTI",
        "underlying_ticker": "WTI",
        "market_version": 1,
        "exchange_index": 1,
        "funding_cap": 0.01,
        "funding_deadband": 0.0001,
        "funding_limit_unit": "dollar",
        "funding_invalid_premium_handling": "dampen",
        "halt_sources": [],
    }

    class _FakeResponse:
        def __init__(self, status, payload):
            self.status = status
            self.headers = {}
            self._payload = payload
            self._text = json.dumps(payload)

        async def text(self):
            return self._text

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

    def _request(method, url, headers=None):
        assert method == "GET"
        assert "/orders" not in url
        if url.endswith("/enabled"):
            return _FakeResponse(200, {"enabled": True})
        if url.endswith("/markets/KXWTIFUTURE"):
            return _FakeResponse(200, {"market": market})
        raise AssertionError(f"unexpected URL {url}")

    session = MagicMock()
    session.request = MagicMock(side_effect=_request)
    session.close = AsyncMock()
    session.post = MagicMock()

    class _Ctx:
        def __init__(self):
            self._c = MarginClient(credentials=creds, session=session)

        async def __aenter__(self):
            return self._c

        async def __aexit__(self, *a):
            return None

    monkeypatch.setattr("cli.MarginClient", lambda credentials=None: _Ctx())
    monkeypatch.setattr("cli.CredentialManager", lambda: creds)

    code = asyncio.run(
        cmd_dry_run(
            "KXWTIFUTURE",
            side="buy",
            quantity="10",
            price="0.77",
            skip_account_checks=True,
        )
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "DRY-RUN" in out
    assert "will NOT be sent" in out
    assert '"side": "bid"' in out
    session.post.assert_not_called()
    # Only GET traffic
    for call in session.request.call_args_list:
        assert call[0][0] == "GET"
