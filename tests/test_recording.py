"""Unit tests for market-data recording (mocked HTTP/WS, no network)."""

from __future__ import annotations

import asyncio
import base64
import json
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from credentials.credential_manager import CredentialManager
from margin.client import MarginClient
from margin.market_data import (
    get_historical_funding_rates,
    get_premium_index,
    get_trades,
    probe_endpoint_auth,
)
from recording.reader import RecordReader, iter_records
from recording.schema import (
    SCHEMA_VERSION,
    et_date_str,
    loads_api_json,
    make_record,
    stringify_numbers,
)
from recording.session import is_energy_session_open, session_status
from recording.storage import JsonlStore, format_bytes


ET = ZoneInfo("America/New_York")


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


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    d = tmp_path / "data"
    d.mkdir()
    return d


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


def test_loads_api_json_preserves_numbers_as_strings():
    raw = '{"funding_rate": -0.001, "mark_price": "0.77", "n": 3}'
    data = loads_api_json(raw)
    assert data["funding_rate"] == "-0.001"
    assert data["mark_price"] == "0.77"
    assert data["n"] == "3"


def test_stringify_numbers_nested():
    out = stringify_numbers({"a": 1.5, "b": True, "c": [2, {"d": None}]})
    assert out == {"a": "1.5", "b": True, "c": ["2", {"d": None}]}


def test_make_record_schema():
    rec = make_record("trade", {"price": 0.77}, ticker="KXWTIFUTURE", source_ts_ms=123)
    assert rec["schema_version"] == SCHEMA_VERSION
    assert rec["record_type"] == "trade"
    assert rec["ticker"] == "KXWTIFUTURE"
    assert rec["source_ts_ms"] == 123
    assert isinstance(rec["ts_ms"], int)
    assert "T" in rec["ts_utc"]
    assert rec["payload"]["price"] == "0.77"


def test_jsonl_store_daily_rotation_and_reader(data_dir: Path):
    store = JsonlStore(data_dir)
    r1 = make_record("ws_ticker", {"bid": "1"}, ticker="KXWTIFUTURE", source_ts_ms=200)
    r2 = make_record("trade", {"trade_id": "a"}, ticker="KXWTIFUTURE", source_ts_ms=100)
    r3 = make_record("risk_parameters", {"x": 1})
    p1 = store.append(r1)
    p2 = store.append(r2)
    p3 = store.append(r3)
    store.close()

    day = et_date_str()
    assert p1.parent.name == day
    assert p1.name == "ws_ticker__KXWTIFUTURE.jsonl"
    assert p2.name == "trade__KXWTIFUTURE.jsonl"
    assert p3.name == "risk_parameters.jsonl"
    assert p1.exists() and p2.exists() and p3.exists()

    ordered = list(iter_records(data_dir, tickers=["KXWTIFUTURE"]))
    assert [r["record_type"] for r in ordered] == ["trade", "ws_ticker"]
    assert ordered[0]["source_ts_ms"] == 100

    all_recs = list(RecordReader(data_dir).iter_records())
    assert len(all_recs) == 3


def test_format_bytes():
    assert format_bytes(512) == "512 B"
    assert "KiB" in format_bytes(2048)


def test_session_open_closed_boundaries():
    # Sunday 17:59 ET closed; 18:00 open.
    sun_before = datetime(2026, 12, 13, 17, 59, 59, tzinfo=ET)
    sun_open = datetime(2026, 12, 13, 18, 0, 0, tzinfo=ET)
    assert is_energy_session_open(sun_before) is False
    assert is_energy_session_open(sun_open) is True

    # Friday 16:59 open; 17:00 closed.
    fri_open = datetime(2026, 12, 11, 16, 59, 59, tzinfo=ET)
    fri_close = datetime(2026, 12, 11, 17, 0, 0, tzinfo=ET)
    assert is_energy_session_open(fri_open) is True
    assert is_energy_session_open(fri_close) is False

    # Saturday closed; Wednesday open.
    sat = datetime(2026, 12, 12, 12, 0, 0, tzinfo=ET)
    wed = datetime(2026, 12, 9, 12, 0, 0, tzinfo=ET)
    assert is_energy_session_open(sat) is False
    assert is_energy_session_open(wed) is True
    assert "is_open" in session_status(wed)


def test_request_json_numbers_as_strings(creds):
    payload = {"funding_rate": -0.0001, "mark_price": "0.77"}
    session = MagicMock()
    session.request = MagicMock(return_value=_FakeResponse(200, payload))

    async def _run():
        client = MarginClient(credentials=creds, session=session)
        data = await client.request_json(
            "GET",
            "funding_rates/estimate",
            params={"ticker": "KXWTIFUTURE"},
            numbers_as_strings=True,
        )
        assert data["funding_rate"] == "-0.0001"
        assert data["mark_price"] == "0.77"

    asyncio.run(_run())


def test_get_historical_funding_and_trades(creds):
    calls: list[str] = []

    def _respond(method, url, headers=None):
        calls.append(url)
        if "funding_rates/historical" in url:
            return _FakeResponse(
                200,
                {
                    "funding_rates": [
                        {
                            "funding_rate": -0.001,
                            "funding_time": "2026-12-14T19:30:00Z",
                            "mark_price": "0.77",
                            "market_ticker": "KXWTIFUTURE",
                        }
                    ]
                },
            )
        if "premium_index" in url:
            return _FakeResponse(
                200,
                {"points": [{"second_ts": "2026-12-15T10:00:00Z", "premium_index": "-0.001"}]},
            )
        if "/trades" in url:
            return _FakeResponse(
                200,
                {
                    "cursor": "abc",
                    "trades": [
                        {
                            "trade_id": "t1",
                            "ticker": "KXWTIFUTURE",
                            "price": "0.77",
                            "count": "1.00",
                            "taker_side": "bid",
                            "created_time": "2026-12-15T11:00:00Z",
                            "is_block_trade": False,
                        }
                    ],
                },
            )
        return _FakeResponse(404, {"error": "no"})

    session = MagicMock()
    session.request = MagicMock(side_effect=_respond)

    async def _run():
        client = MarginClient(credentials=creds, session=session)
        hist = await get_historical_funding_rates(client, "KXWTIFUTURE", start_ts=1, end_ts=2)
        assert hist["funding_rates"][0]["funding_rate"] == "-0.001"
        prem = await get_premium_index(client, "KXWTIFUTURE", start_ts=1, end_ts=2)
        assert prem["points"][0]["premium_index"] == "-0.001"
        page = await get_trades(client, "KXWTIFUTURE", limit=5)
        assert page.cursor == "abc"
        assert page.trades[0]["trade_id"] == "t1"

    asyncio.run(_run())
    assert any("funding_rates/historical" in u for u in calls)


def test_probe_fee_tiers_requires_auth(creds):
    session = MagicMock()
    session.request = MagicMock(
        return_value=_FakeResponse(401, {"error": {"code": "token_authentication_failure"}})
    )

    async def _run():
        client = MarginClient(credentials=creds, session=session)
        result = await probe_endpoint_auth(client, "fee_tiers")
        assert result.requires_auth is True
        assert result.status == 401

    asyncio.run(_run())


def test_backfill_historical_funding_writes_jsonl(creds, data_dir: Path):
    from recording.recorder import backfill_historical_funding

    session = MagicMock()
    session.request = MagicMock(
        return_value=_FakeResponse(
            200,
            {
                "funding_rates": [
                    {
                        "funding_rate": 0,
                        "funding_time": "2026-12-13T19:30:00Z",
                        "mark_price": "0.76",
                        "market_ticker": "KXWTIFUTURE",
                    }
                ]
            },
        )
    )
    store = JsonlStore(data_dir)

    async def _run():
        client = MarginClient(credentials=creds, session=session)
        n = await backfill_historical_funding(
            client,
            ["KXWTIFUTURE"],
            store,
            start_ts=1,
            end_ts=2,
        )
        assert n == 1

    asyncio.run(_run())
    store.close()
    recs = list(iter_records(data_dir, record_types=["funding_historical"]))
    assert len(recs) == 1
    assert recs[0]["ticker"] == "KXWTIFUTURE"
    assert recs[0]["payload"]["funding_rates"][0]["funding_rate"] == "0"


def test_recorder_ws_callbacks_persist(creds, data_dir: Path, monkeypatch):
    from recording.recorder import MarketRecorder

    # Avoid real sleeps / network: stub resolve + polls + ws.run.
    recorder = MarketRecorder(
        ["KXWTIFUTURE"],
        creds,
        data_dir=str(data_dir),
        duration_seconds=0.05,
        market_interval_s=60,
        trades_interval_s=60,
        funding_interval_s=60,
        premium_interval_s=60,
        risk_interval_s=60,
        disk_log_interval_s=60,
    )

    async def fake_resolve(client):
        return ["KXWTIFUTURE"]

    async def fake_probe(client):
        recorder._fee_tiers_ok = False

    async def fake_meta(phase, client):
        recorder.store.append(make_record("meta", {"phase": phase}))

    async def fake_ws():
        recorder.store.append(
            make_record(
                "ws_book",
                {
                    "reason": "snapshot",
                    "seq": 1,
                    "best_bid": "0.70",
                    "best_ask": "0.71",
                    "bids": [["0.70", "10"]],
                    "asks": [["0.71", "5"]],
                },
                ticker="KXWTIFUTURE",
                source_ts_ms=999,
            )
        )
        recorder.request_stop()

    async def idle_poll(client=None):
        await recorder._stop.wait()

    monkeypatch.setattr(recorder, "_resolve_tickers", fake_resolve)
    monkeypatch.setattr(recorder, "_probe_auth", fake_probe)
    monkeypatch.setattr(recorder, "_write_meta", fake_meta)
    monkeypatch.setattr(recorder, "_run_ws", fake_ws)
    monkeypatch.setattr(recorder, "_poll_trades", lambda client: idle_poll())
    monkeypatch.setattr(recorder, "_poll_markets", lambda client: idle_poll())
    monkeypatch.setattr(recorder, "_poll_funding", lambda client: idle_poll())
    monkeypatch.setattr(recorder, "_poll_premium", lambda client: idle_poll())
    monkeypatch.setattr(recorder, "_poll_risk_and_fees", lambda client: idle_poll())
    monkeypatch.setattr(recorder, "_session_and_disk_loop", idle_poll)
    monkeypatch.setattr(recorder, "_install_signal_handlers", lambda: None)

    # MarginClient context manager without network.
    class _FakeClientCtx:
        async def __aenter__(self):
            return MagicMock()

        async def __aexit__(self, *a):
            return None

    with patch("recording.recorder.MarginClient", return_value=_FakeClientCtx()):
        code = asyncio.run(recorder.run())
    assert code == 0
    books = list(iter_records(data_dir, record_types=["ws_book"]))
    assert books[0]["payload"]["best_bid"] == "0.70"
    assert books[0]["source_ts_ms"] == 999


def test_cli_parser_has_record_commands():
    from cli import build_parser

    parser = build_parser()
    args = parser.parse_args(["record", "--tickers", "KXWTIFUTURE", "--duration", "10"])
    assert args.command == "record"
    assert args.tickers == ["KXWTIFUTURE"]
    assert args.duration == 10.0

    args2 = parser.parse_args(["backfill-funding", "--days", "7"])
    assert args2.command == "backfill-funding"
    assert args2.days == 7
