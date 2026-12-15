"""Margin WebSocket unit tests (mocked socket, no network)."""

from __future__ import annotations

import asyncio
import base64
import json
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from credentials.credential_manager import CredentialManager
from margin.ws import MARGIN_WS_SIGN_PATH, MarginWebSocket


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


def test_ws_sign_path():
    assert MARGIN_WS_SIGN_PATH == "/trade-api/ws/v2/margin"


def test_ws_applies_snapshot_and_delta(creds):
    events: list[str] = []

    async def on_book(book, reason):
        events.append(f"{reason}:{book.ticker}:{book.best_bid}:{book.best_ask}")

    ws_client = MarginWebSocket(["KXWTIFUTURE"], creds, on_book=on_book)

    class _FakeWS:
        pass

    async def _run():
        fake = _FakeWS()
        await ws_client._handle_message(
            fake,
            json.dumps(
                {
                    "type": "orderbook_snapshot",
                    "sid": 1,
                    "seq": 1,
                    "msg": {
                        "market_ticker": "KXWTIFUTURE",
                        "bid": [["0.70", "10.00"]],
                        "ask": [["0.71", "5.00"]],
                    },
                    "sending_ts_ms": 1000,
                }
            ),
        )
        await ws_client._handle_message(
            fake,
            json.dumps(
                {
                    "type": "orderbook_delta",
                    "sid": 1,
                    "seq": 2,
                    "msg": {
                        "market_ticker": "KXWTIFUTURE",
                        "side": "bid",
                        "price": "0.70",
                        "delta": "2.00",
                        "ts_ms": 1001,
                    },
                }
            ),
        )
        book = ws_client.books["KXWTIFUTURE"]
        assert book.bids[Decimal("0.70")] == Decimal("12.00")
        assert book.best_ask == Decimal("0.71")
        assert events[0].startswith("snapshot:")
        assert events[1].startswith("delta:")

    asyncio.run(_run())


def test_ws_sequence_gap_requests_snapshot(creds):
    ws_client = MarginWebSocket(["KXWTIFUTURE"], creds)
    ws_client._orderbook_sid = 7
    sent: list[str] = []

    class _FakeWS:
        async def send(self, data):
            sent.append(data)

    async def _run():
        fake = _FakeWS()
        await ws_client._handle_message(
            fake,
            json.dumps(
                {
                    "type": "orderbook_snapshot",
                    "sid": 7,
                    "seq": 1,
                    "msg": {"market_ticker": "KXWTIFUTURE", "bid": [], "ask": []},
                }
            ),
        )
        await ws_client._handle_message(
            fake,
            json.dumps(
                {
                    "type": "orderbook_delta",
                    "sid": 7,
                    "seq": 5,  # gap
                    "msg": {
                        "market_ticker": "KXWTIFUTURE",
                        "side": "ask",
                        "price": "1.00",
                        "delta": "1.00",
                    },
                }
            ),
        )
        assert sent, "expected get_snapshot command"
        payload = json.loads(sent[0])
        assert payload["cmd"] == "update_subscription"
        assert payload["params"]["action"] == "get_snapshot"

    asyncio.run(_run())


def test_ws_subscribe_message_shape(creds):
    ws_client = MarginWebSocket(
        ["KXWTIFUTURE", "KXHHGASFUTURE"],
        creds,
        channels=("orderbook_delta", "ticker"),
    )
    sent: list[str] = []

    class _FakeWS:
        async def send(self, data):
            sent.append(data)

    asyncio.run(ws_client._subscribe(_FakeWS()))
    msg = json.loads(sent[0])
    assert msg["cmd"] == "subscribe"
    assert msg["params"]["channels"] == ["orderbook_delta", "ticker"]
    assert msg["params"]["market_tickers"] == ["KXWTIFUTURE", "KXHHGASFUTURE"]
