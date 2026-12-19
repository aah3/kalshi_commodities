"""Live commodity_zscore runner: allow-list, restore, stop. Mocked — no network."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from types import SimpleNamespace

import pytest

import config
from research.live_gates import LiveGateError
from research.live_runner import LIVE_STRATEGIES, LiveStrategyRunner
from research.runner_state import load_runner_state


def _allow_live(monkeypatch) -> None:
    monkeypatch.setattr(config, "ALLOW_PROD_ORDERS", True)
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: False)
    monkeypatch.setattr("research.live_runner.kill_switch_active", lambda: False)


class _FakeClient:
    def __init__(self, qty: str = "0") -> None:
        self.qty = Decimal(qty)
        self.cancels = 0

    async def ensure_known_ticker(self, ticker: str):
        return SimpleNamespace(ticker=ticker)

    async def get_positions(self, ticker: str | None = None):
        return [SimpleNamespace(market_ticker=ticker, position=self.qty)]

    async def list_orders(self, **kwargs):
        return [], None


def _runner(monkeypatch, tmp_path, **kwargs) -> LiveStrategyRunner:
    _allow_live(monkeypatch)
    raw = dict(
        strategy_name="commodity_zscore",
        credentials=object(),
        confirm_prod=True,
        ticker="KXBRENTFUTURE",
        state_dir=str(tmp_path),
        strategy_kwargs={
            "momentum": True,
            "take_profit_pct": "3",
            "stop_loss_pct": "5",
            "target_contracts": "1",
        },
        flatten_retry_seconds=0.0,
    )
    raw.update(kwargs)
    return LiveStrategyRunner(**raw)  # type: ignore[arg-type]


def test_live_runner_allows_commodity_zscore(monkeypatch, tmp_path):
    runner = _runner(monkeypatch, tmp_path)
    assert runner.strategy_name == "commodity_zscore"
    assert runner.tickers == ("KXBRENTFUTURE",)
    assert runner.strategy.config.mode == "momentum"
    assert runner.flatten_on_exit is True
    assert "commodity_zscore" in LIVE_STRATEGIES
    with pytest.raises(ValueError, match="commodity_zscore"):
        _runner(monkeypatch, tmp_path, strategy_name="buy_and_hold")


def test_live_runner_still_requires_gates(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ALLOW_PROD_ORDERS", False)
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    with pytest.raises(LiveGateError, match="KALSHI_ALLOW_PROD_ORDERS"):
        LiveStrategyRunner(
            strategy_name="commodity_zscore",
            credentials=object(),  # type: ignore[arg-type]
            confirm_prod=True,
            ticker="KXBRENTFUTURE",
            state_dir=str(tmp_path),
        )


def test_live_restore_keeps_open_exits(monkeypatch, tmp_path):
    first = _runner(monkeypatch, tmp_path)
    first._positions["KXBRENTFUTURE"] = Decimal("1")
    first._mids["KXBRENTFUTURE"] = Decimal("0.90")
    strat = first.strategy
    strat._side = 1
    strat._entry_price = Decimal("0.90")
    strat._entry_z = Decimal("2.5")
    strat._active_take_profit = Decimal("0.027")
    strat._active_stop_loss = Decimal("0.045")
    strat._tp_source = "pct"
    strat._sl_source = "pct"
    strat._tp_pct = Decimal("3")
    strat._sl_pct = Decimal("5")
    strat._bar_bucket = 1_700_000_000_000
    strat._blocked_bucket = 1_700_000_000_000
    strat._history.append(0.80)
    strat._history.append(0.90)
    strat._minute_closes.append((1_700_000_000_000, Decimal("0.90")))
    first._persist()

    saved = load_runner_state(tmp_path)
    assert saved is not None
    assert saved.mode == "live"
    assert saved.strategy_state["side"] == 1
    assert saved.strategy_state["entry_price"] == "0.90"
    assert saved.strategy_state["entry_z"] == "2.5"
    assert saved.strategy_state["active_take_profit"] == "0.027"
    assert saved.strategy_state["active_stop_loss"] == "0.045"
    assert saved.strategy_state["bar_bucket"] == 1_700_000_000_000
    assert saved.strategy_state["history"] == [0.8, 0.9]

    second = _runner(monkeypatch, tmp_path)
    second._positions["KXBRENTFUTURE"] = Decimal("1")
    second._restore_from_disk()
    second._reconcile_strategy_with_positions()
    assert second.strategy._side == 1
    assert second.strategy._entry_price == Decimal("0.90")
    assert second.strategy._entry_z == Decimal("2.5")
    assert second.strategy._active_take_profit == Decimal("0.027")
    assert second.strategy._active_stop_loss == Decimal("0.045")
    assert second.strategy._tp_pct == Decimal("3")
    assert second.strategy._sl_pct == Decimal("5")
    assert second.strategy._bar_bucket == 1_700_000_000_000
    assert second.strategy._blocked_bucket == 1_700_000_000_000
    assert list(second.strategy._history) == [0.8, 0.9]
    assert list(second.strategy._minute_closes) == [(1_700_000_000_000, Decimal("0.90"))]

    # Restored TP still fires; z does not have to flip.
    from research.strategies.base import StrategyContext
    from research.types import MarketEvent

    ts = 1_700_000_000_000 + 1_000
    ctx = StrategyContext(
        position=Decimal("1"),
        cash=Decimal("0"),
        equity=Decimal("0"),
        mark=Decimal("0.927"),
        best_bid=None,
        best_ask=None,
        session_open=True,
        funding_rate_estimate=None,
        funding_mark=None,
        premium_index=None,
        funding_deadband=None,
        funding_cap=None,
        halt_sources=[],
        ts_ms=ts,
        ticker="KXBRENTFUTURE",
    )
    intent = second.strategy.on_event(
        MarketEvent(record_type="ws_book", ts_ms=ts, ticker="KXBRENTFUTURE", payload={}),
        ctx,
    )
    assert intent is not None
    assert intent.target_position == 0
    assert "take_profit" in intent.reason


def test_live_restore_clears_phantom_when_exchange_flat(monkeypatch, tmp_path):
    first = _runner(monkeypatch, tmp_path)
    first._positions["KXBRENTFUTURE"] = Decimal("1")
    first.strategy._side = 1
    first.strategy._entry_price = Decimal("0.90")
    first.strategy._active_take_profit = Decimal("0.027")
    first.strategy._active_stop_loss = Decimal("0.045")
    first._persist()

    second = _runner(monkeypatch, tmp_path)
    second._positions["KXBRENTFUTURE"] = Decimal("0")
    second._restore_from_disk()
    second._reconcile_strategy_with_positions()
    assert second.strategy._side == 0
    assert second.strategy._entry_price is None
    assert second.strategy._active_take_profit is None


def test_shutdown_flattens_unless_opted_out(monkeypatch, tmp_path):
    placed: list[dict] = []
    cancelled: list[str] = []

    async def fake_place(client, facts, **kwargs):
        placed.append(kwargs)
        client.qty = Decimal("0")
        return SimpleNamespace(sent=True, error=None)

    async def fake_cancel(client, ticker, **kwargs):
        cancelled.append(ticker)
        client.cancels += 1
        return []

    monkeypatch.setattr("research.live_runner.place_limit_order", fake_place)
    monkeypatch.setattr("research.live_runner.cancel_all_for_ticker", fake_cancel)

    runner = _runner(monkeypatch, tmp_path)
    client = _FakeClient("1")
    runner._positions["KXBRENTFUTURE"] = Decimal("1")
    runner._touch["KXBRENTFUTURE"] = (Decimal("0.80"), Decimal("0.81"))
    asyncio.run(runner._shutdown(client))  # type: ignore[arg-type]
    assert placed, "default shutdown must flatten an open live position"
    assert placed[0]["side"] == "sell"
    assert placed[0]["post_only"] is True
    assert placed[0]["price"] == Decimal("0.81")
    # Flatten cancels resting first so the close is not stacked on an entry.
    assert cancelled == ["KXBRENTFUTURE"]

    placed.clear()
    cancelled.clear()
    keep = _runner(monkeypatch, tmp_path, flatten_on_exit=False, cancel_on_exit=True)
    client2 = _FakeClient("1")
    keep._positions["KXBRENTFUTURE"] = Decimal("1")
    keep._touch["KXBRENTFUTURE"] = (Decimal("0.80"), Decimal("0.81"))
    asyncio.run(keep._shutdown(client2))  # type: ignore[arg-type]
    assert placed == []
    assert cancelled == ["KXBRENTFUTURE"]

    placed.clear()
    cancelled.clear()
    hold = _runner(monkeypatch, tmp_path, flatten_on_exit=False, cancel_on_exit=False)
    client3 = _FakeClient("1")
    hold._positions["KXBRENTFUTURE"] = Decimal("1")
    asyncio.run(hold._shutdown(client3))  # type: ignore[arg-type]
    assert placed == []
    assert cancelled == []


def test_unfilled_exit_retries_then_crosses_opposite_touch(monkeypatch, tmp_path):
    placed: list[dict] = []

    async def fake_place(client, facts, **kwargs):
        placed.append(dict(kwargs))
        return SimpleNamespace(sent=True, error=None)

    async def fake_cancel(client, ticker, **kwargs):
        return []

    monkeypatch.setattr("research.live_runner.place_limit_order", fake_place)
    monkeypatch.setattr("research.live_runner.cancel_all_for_ticker", fake_cancel)

    runner = _runner(monkeypatch, tmp_path)
    client = _FakeClient("1")
    runner._positions["KXBRENTFUTURE"] = Decimal("1")
    runner._touch["KXBRENTFUTURE"] = (Decimal("0.80"), Decimal("0.81"))
    runner._desired = {"KXBRENTFUTURE": Decimal("0")}

    asyncio.run(runner._work_desired(client))  # type: ignore[arg-type]
    assert len(placed) == 1
    assert placed[0]["post_only"] is True
    assert placed[0]["price"] == Decimal("0.81")
    assert placed[0]["side"] == "sell"

    runner._positions["KXBRENTFUTURE"] = Decimal("1")
    asyncio.run(runner._work_desired(client))  # type: ignore[arg-type]
    assert len(placed) == 2
    assert placed[1]["post_only"] is False
    assert placed[1]["price"] == Decimal("0.80")
    assert placed[1]["side"] == "sell"
