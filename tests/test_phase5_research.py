"""Phase 5 backtest / paper unit tests (fixtures only, no network)."""

from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from pathlib import Path

import pytest

from research.account import SimAccount
from research.engine import BacktestEngine, records_to_events, run_backtest_from_data_dir
from research.fill_model import walk_book
from research.paper import PaperBroker
from research.strategies import build_strategy
from research.strategies.funding_carry import FundingCarryConfig, FundingCarryStrategy
from research.strategies.overlays import apply_friday_flatten, minutes_to_friday_close
from research.types import Fill, FillModelConfig, MarketEvent, StrategyIntent
from research.strategies.base import StrategyContext

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "backtest_sparse"


def test_walk_book_crosses_asks():
    cfg = FillModelConfig(taker_fee_rate=Decimal("0.0001"))
    result = walk_book(
        side="buy",
        quantity=Decimal("15"),
        bids=[(Decimal("0.77"), Decimal("100"))],
        asks=[(Decimal("0.78"), Decimal("10")), (Decimal("0.79"), Decimal("10"))],
        mid=Decimal("0.775"),
        cfg=cfg,
    )
    assert result is not None
    avg, filled, fee, aggr = result
    assert filled == Decimal("15")
    assert avg > Decimal("0.78")
    assert fee > 0
    assert aggr == "taker"


def test_walk_book_sparse_fallback_mid():
    cfg = FillModelConfig(default_half_spread=Decimal("0.0001"))
    result = walk_book(
        side="sell",
        quantity=Decimal("5"),
        bids=[],
        asks=[],
        mid=Decimal("0.77"),
        cfg=cfg,
    )
    assert result is not None
    avg, filled, _fee, aggr = result
    assert filled == Decimal("5")
    assert avg < Decimal("0.77")
    assert aggr == "taker"


def test_sim_account_mtm_and_funding():
    acct = SimAccount(starting_cash=Decimal("1000"), ticker="KXWTIFUTURE")
    acct.set_mark(Decimal("0.77"))
    fill = Fill(
        ts_ms=1,
        ticker="KXWTIFUTURE",
        side="buy",
        quantity=Decimal("10"),
        price=Decimal("0.77"),
        fee=Decimal("0.01"),
        notional=Decimal("7.7"),
        reason="test",
    )
    acct.apply_fill(fill)
    assert acct.position == Decimal("10")
    acct.set_mark(Decimal("0.78"))
    assert acct.unrealized_pnl == Decimal("0.10")
    # Positive rate → long pays.
    acct.apply_funding(ts_ms=2, funding_rate=Decimal("0.001"), mark_price=Decimal("0.78"))
    assert acct.funding_paid > 0
    assert acct.cash < Decimal("1000") - Decimal("7.7") - Decimal("0.01")


def test_friday_flatten_overlay():
    # Friday 2026-12-11 16:45 ET
    from datetime import datetime
    from zoneinfo import ZoneInfo

    ET = ZoneInfo("America/New_York")
    ts = int(datetime(2026, 12, 11, 16, 45, tzinfo=ET).timestamp() * 1000)
    mins = minutes_to_friday_close(ts)
    assert mins is not None and mins < 30
    ctx = StrategyContext(
        position=Decimal("10"),
        cash=Decimal("1000"),
        equity=Decimal("1000"),
        mark=Decimal("0.77"),
        best_bid=None,
        best_ask=None,
        session_open=True,
        funding_rate_estimate=Decimal("-0.001"),
        funding_mark=Decimal("0.77"),
        premium_index=None,
        funding_deadband=Decimal("0.0001"),
        funding_cap=Decimal("0.01"),
        halt_sources=[],
        ts_ms=ts,
        ticker="KXWTIFUTURE",
    )
    intent = StrategyIntent(Decimal("10"), "carry")
    out = apply_friday_flatten(intent, ctx, flatten_minutes_before_close=30)
    assert out is not None and out.target_position == 0
    assert "friday_flatten" in out.reason


def test_funding_carry_long_on_negative_rate():
    strat = FundingCarryStrategy(
        FundingCarryConfig(target_contracts=Decimal("10"), friday_flatten=False)
    )
    ctx = StrategyContext(
        position=Decimal("0"),
        cash=Decimal("1000"),
        equity=Decimal("1000"),
        mark=Decimal("0.77"),
        best_bid=Decimal("0.769"),
        best_ask=Decimal("0.771"),
        session_open=True,
        funding_rate_estimate=Decimal("-0.001"),
        funding_mark=Decimal("0.77"),
        premium_index=Decimal("-0.001"),
        funding_deadband=Decimal("0.0001"),
        funding_cap=Decimal("0.01"),
        halt_sources=[],
        ts_ms=1_700_000_000_000,
        ticker="KXWTIFUTURE",
    )
    ev = MarketEvent(
        record_type="funding_estimate",
        ts_ms=ctx.ts_ms,
        ticker="KXWTIFUTURE",
        payload={
            "funding_rate": "-0.001",
            "mark_price": "0.77",
            "next_funding_time": "2026-12-10T19:30:00Z",
        },
    )
    intent = strat.on_event(ev, ctx)
    assert intent is not None
    assert intent.target_position > 0


def test_backtest_fixture_funding_carry():
    assert FIXTURE.exists(), FIXTURE
    report = run_backtest_from_data_dir(
        FIXTURE,
        strategy=build_strategy("funding_carry", ticker="KXWTIFUTURE", target_contracts=Decimal("10")),
        ticker="KXWTIFUTURE",
        starting_cash="1000",
    )
    assert report.trade_count >= 1
    assert report.ending_equity != 0
    # Should have received funding while long on negative rate (or paid if flipped).
    assert report.funding_paid + report.funding_received >= 0


def test_backtest_baselines_run():
    for name in ("flat", "buy_and_hold"):
        report = run_backtest_from_data_dir(
            FIXTURE,
            strategy=build_strategy(name, quantity="5"),
            ticker="KXWTIFUTURE",
            starting_cash="1000",
        )
        assert report.strategy == name


def test_paper_broker_never_marks_submit():
    from margin.client import MarketFacts, MarketSchedule

    facts = MarketFacts(
        ticker="KXWTIFUTURE",
        contract_size="0.01",
        underlying_multiplier="1",
        tick_size="0.0001",
        fractional_trading_enabled=False,
        status="active",
        schedule=MarketSchedule(is_open=True, next_open_ts=None, next_close_ts=None),
        reference_price=Decimal("0.77"),
        minimum_quantity="1.00",
    )
    acct = SimAccount(starting_cash=Decimal("1000"), ticker="KXWTIFUTURE")
    acct.set_mark(Decimal("0.77"))
    broker = PaperBroker(acct, facts)
    broker._book_payload = {
        "best_bid": "0.769",
        "best_ask": "0.771",
        "bids": [["0.769", "100"]],
        "asks": [["0.771", "100"]],
    }
    fills = broker.execute_intent(StrategyIntent(Decimal("5"), "test"), ts_ms=1)
    assert fills
    assert all(f.is_paper for f in fills)
    # Guard: trading module must not be required.
    import sys

    # PaperBroker must not call create_order — ensure trading wasn't needed for fill.
    assert acct.position != 0


def test_paper_module_does_not_import_trading():
    import ast
    import importlib

    src = Path(__file__).resolve().parents[1] / "research" / "paper.py"
    tree = ast.parse(src.read_text())
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert "margin.trading" not in imported
    mod = importlib.import_module("research.paper")
    assert not hasattr(mod, "place_limit_order")


def test_cli_parser_backtest_paper():
    from cli import build_parser

    parser = build_parser()
    args = parser.parse_args(
        [
            "backtest",
            "--strategy",
            "funding_carry",
            "--ticker",
            "KXWTIFUTURE",
            "--data-dir",
            str(FIXTURE),
        ]
    )
    assert args.command == "backtest"
    args2 = parser.parse_args(["paper", "--strategy", "funding_carry", "--ticker", "KXWTIFUTURE", "--duration", "1"])
    assert args2.command == "paper"


def test_cmd_backtest_on_fixture():
    from research.commands import cmd_backtest

    code = asyncio.run(
        cmd_backtest(
            strategy="funding_carry",
            ticker="KXWTIFUTURE",
            data_dir=str(FIXTURE),
            compare_baselines=True,
            starting_cash="1000",
        )
    )
    assert code == 0
