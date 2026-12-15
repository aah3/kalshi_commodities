"""Phase 4 order lifecycle — fully mocked HTTP, never hits network."""

from __future__ import annotations

import asyncio
import base64
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from credentials.credential_manager import CredentialManager
from margin.client import MarketFacts, MarketSchedule
from margin.orders import DryRunOrder
from margin.safety import SafetyError
from margin.trading import (
    cancel_all_for_ticker,
    cancel_one,
    find_order_by_client_order_id,
    place_limit_order,
    reconcile,
)


def _rsa_b64() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048, backend=default_backend())
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return base64.b64encode(pem).decode()


@pytest.fixture
def creds(monkeypatch) -> CredentialManager:
    monkeypatch.setenv("KALSHI_ENV", "demo")
    monkeypatch.setenv("KALSHI_DEMO_API_KEY_ID", "test-key")
    monkeypatch.setenv("KALSHI_DEMO_PRIVATE_KEY_B64", _rsa_b64())
    monkeypatch.delenv("KALSHI_ALLOW_PROD_ORDERS", raising=False)
    return CredentialManager(env="demo")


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


def _client() -> MagicMock:
    c = MagicMock()
    c.list_orders = AsyncMock(return_value=([], None))
    c.get_positions = AsyncMock(return_value=[])
    c.create_order = AsyncMock(
        return_value={
            "order_id": "ord-1",
            "fill_count": "0.00",
            "remaining_count": "1.00",
            "client_order_id": "cid-1",
        }
    )
    c.cancel_order = AsyncMock(
        return_value={"order_id": "ord-1", "reduced_by": "1.00", "client_order_id": "cid-1"}
    )
    c.list_fills = AsyncMock(return_value=([], None))
    c.get_balance = AsyncMock()
    return c


def test_place_default_dry_run_never_posts(monkeypatch):
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: False)
    client = _client()

    async def _run():
        return await place_limit_order(
            client,
            _wti(),
            side="buy",
            quantity="1",
            price="0.50",
            send=False,
            client_order_id="cid-dry",
        )

    result = asyncio.run(_run())
    assert result.sent is False
    assert result.decision.mode == "dry-run"
    assert result.dry_run.payload["client_order_id"] == "cid-dry"
    client.create_order.assert_not_called()
    client.list_orders.assert_not_called()


def test_place_send_posts_once(monkeypatch):
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: False)
    monkeypatch.setattr(safety_mod.config, "IS_PRODUCTION", False)
    monkeypatch.setattr(safety_mod.config, "MAX_NOTIONAL_PER_ORDER_USD", 1.0)
    monkeypatch.setattr(safety_mod.config, "MAX_TOTAL_OPEN_NOTIONAL_USD", 3.0)
    monkeypatch.setattr(safety_mod.config, "MAX_POSITION_ABS_CONTRACTS", 3.0)

    client = _client()

    async def _run():
        return await place_limit_order(
            client,
            _wti(),
            side="buy",
            quantity="1",
            price="0.50",
            send=True,
            client_order_id="cid-live",
        )

    result = asyncio.run(_run())
    assert result.sent is True
    assert result.response["order_id"] == "ord-1"
    client.create_order.assert_awaited_once()
    payload = client.create_order.await_args.args[0]
    assert payload["client_order_id"] == "cid-live"
    assert payload["side"] == "bid"
    assert payload["count"] == "1.00"


def test_place_timeout_looks_up_no_retry(monkeypatch):
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: False)
    monkeypatch.setattr(safety_mod.config, "IS_PRODUCTION", False)
    monkeypatch.setattr(safety_mod.config, "MAX_NOTIONAL_PER_ORDER_USD", 1.0)
    monkeypatch.setattr(safety_mod.config, "MAX_TOTAL_OPEN_NOTIONAL_USD", 3.0)
    monkeypatch.setattr(safety_mod.config, "MAX_POSITION_ABS_CONTRACTS", 3.0)

    client = _client()
    client.create_order = AsyncMock(side_effect=asyncio.TimeoutError("slow"))
    client.list_orders = AsyncMock(
        return_value=(
            [
                {
                    "order_id": "found",
                    "client_order_id": "cid-to",
                    "remaining_count": "1.00",
                    "price": "0.50",
                }
            ],
            None,
        )
    )

    async def _run():
        return await place_limit_order(
            client,
            _wti(),
            side="buy",
            quantity="1",
            price="0.50",
            send=True,
            client_order_id="cid-to",
        )

    result = asyncio.run(_run())
    assert result.sent is True
    assert result.looked_up["order_id"] == "found"
    assert result.error and "timeout" in result.error
    assert client.create_order.await_count == 1


def test_place_caps_refuse_before_post(monkeypatch):
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: False)
    monkeypatch.setattr(safety_mod.config, "IS_PRODUCTION", False)
    monkeypatch.setattr(safety_mod.config, "MAX_NOTIONAL_PER_ORDER_USD", 0.40)

    client = _client()

    async def _run():
        await place_limit_order(
            client,
            _wti(),
            side="buy",
            quantity="1",
            price="0.50",
            send=True,
        )

    with pytest.raises(SafetyError, match="MAX_NOTIONAL"):
        asyncio.run(_run())
    client.create_order.assert_not_called()


def test_cancel_dry_run_and_send(monkeypatch):
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: False)
    monkeypatch.setattr(safety_mod.config, "IS_PRODUCTION", False)
    client = _client()

    dry = asyncio.run(cancel_one(client, "ord-1", send=False))
    assert isinstance(dry, DryRunOrder)
    client.cancel_order.assert_not_called()

    resp = asyncio.run(cancel_one(client, "ord-1", send=True))
    assert resp["reduced_by"] == "1.00"
    client.cancel_order.assert_awaited_once_with("ord-1", subaccount=None)


def test_cancel_all_allowed_under_kill_switch(monkeypatch):
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: True)
    monkeypatch.setattr(safety_mod.config, "IS_PRODUCTION", False)
    client = _client()
    client.list_orders = AsyncMock(
        return_value=(
            [{"order_id": "a", "remaining_count": "1", "price": "0.5", "client_order_id": "c"}],
            None,
        )
    )
    results = asyncio.run(cancel_all_for_ticker(client, "KXWTIFUTURE", send=True))
    assert len(results) == 1
    client.cancel_order.assert_awaited()


def test_find_order_by_client_order_id():
    client = _client()
    client.list_orders = AsyncMock(
        side_effect=[
            ([{"order_id": "1", "client_order_id": "other"}], "next"),
            ([{"order_id": "2", "client_order_id": "want"}], None),
        ]
    )
    found = asyncio.run(find_order_by_client_order_id(client, "want", ticker="KXWTIFUTURE"))
    assert found["order_id"] == "2"


def test_reconcile_aggregates():
    client = _client()
    client.list_orders = AsyncMock(
        return_value=(
            [{"order_id": "o", "remaining_count": "2", "price": "0.40"}],
            None,
        )
    )
    client.list_fills = AsyncMock(return_value=([{"fill_id": "f1"}], None))

    class Pos:
        market_ticker = "KXWTIFUTURE"
        position = Decimal("1")

    client.get_positions = AsyncMock(return_value=[Pos()])

    class Sub:
        available_balance = Decimal("9.00")

    class Bal:
        settled_funds = Decimal("9.00")
        subaccounts = [Sub()]

    client.get_balance = AsyncMock(return_value=Bal())

    report = asyncio.run(reconcile(client, ticker="KXWTIFUTURE"))
    assert report.open_notional == Decimal("0.80")
    assert report.position_abs == Decimal("1")
    assert report.available_balance == Decimal("9.00")
    assert len(report.fills) == 1


def test_client_order_methods_use_write_bucket(creds):
    """create/cancel go through WRITE rate-limit bucket; no real HTTP."""
    from execution.rate_limiter import BucketType
    from margin.client import MarginClient

    acquired: list[BucketType] = []

    class FakeLimiter:
        async def acquire(self, bucket):
            acquired.append(bucket)

        async def on_429(self, bucket):
            pass

        def reset_backoff(self, bucket):
            pass

    responses = {
        ("POST", "orders"): (
            201,
            {
                "order_id": "x",
                "fill_count": "0",
                "remaining_count": "1",
                "client_order_id": "c",
            },
        ),
        ("DELETE", "orders/oid"): (200, {"order_id": "oid", "reduced_by": "1"}),
        ("GET", "orders/oid"): (200, {"order": {"order_id": "oid"}}),
        ("GET", "orders"): (200, {"orders": [{"order_id": "oid"}], "cursor": None}),
        ("GET", "fills"): (200, {"fills": [{"ticker": "KXWTIFUTURE"}], "cursor": None}),
        ("GET", "markets"): (200, {"markets": [{"ticker": "KXWTIFUTURE1"}], "cursor": None}),
    }

    class FakeResp:
        def __init__(self, status, body):
            self.status = status
            self.headers = {}
            self._body = body

        async def text(self):
            import json

            return json.dumps(self._body)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class FakeSession:
        def request(self, method, url, **kwargs):
            path = url.split("/margin/")[-1].split("?")[0]
            key = (method, path)
            status, body = responses[key]
            return FakeResp(status, body)

        async def close(self):
            pass

    async def _run():
        async with MarginClient(credentials=creds, rate_limiter=FakeLimiter()) as client:
            client._session = FakeSession()
            client._owns_session = False
            await client.create_order(
                {"client_order_id": "c", "side": "bid", "count": "1", "price": "0.5"}
            )
            await client.cancel_order("oid")
            await client.get_order("oid")
            await client.list_orders(ticker="KXWTIFUTURE")
            fills, _ = await client.list_fills(ticker="KXWTIFUTURE")
            assert fills
            markets, _ = await client.list_markets()
            assert markets[0]["ticker"] == "KXWTIFUTURE1"

    asyncio.run(_run())
    assert BucketType.WRITE in acquired
    assert acquired.count(BucketType.WRITE) == 2  # create + cancel


def test_cli_place_dry_run_mocked(monkeypatch, capsys):
    """CLI place without --send never calls create_order."""
    from margin.order_cli import dispatch_order_command
    import argparse
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: False)

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get_enabled(self):
            return True

        async def ensure_known_ticker(self, ticker):
            return _wti()

        create_order = AsyncMock()

    monkeypatch.setattr(
        "margin.order_cli.CredentialManager",
        lambda: MagicMock(),
    )
    monkeypatch.setattr("margin.order_cli.MarginClient", lambda **kw: FakeClient())

    args = argparse.Namespace(
        command="place",
        ticker="KXWTIFUTURE",
        side="buy",
        quantity="1",
        price="0.50",
        send=False,
        confirm_prod=False,
        client_order_id="cli-cid",
        post_only=True,
    )
    code = asyncio.run(dispatch_order_command(args))
    assert code == 0
    out = capsys.readouterr().out
    assert "DRY-RUN" in out or "dry-run" in out.lower() or "mode=dry-run" in out
    FakeClient.create_order.assert_not_called()
