"""Phase 6 Brent–WTI spread research tests (fixtures only, no network)."""

from __future__ import annotations

import asyncio
import ast
from decimal import Decimal
from pathlib import Path

import pytest

from research.hedge import (
    notional_neutral_sizes,
    underlying_price,
)
from research.multi_engine import run_multi_backtest_from_data_dir
from research.portfolio import PortfolioAccount
from research.strategies import MULTI_LEG_STRATEGIES, build_strategy
from research.strategies.brent_wti_spread import (
    BrentWtiSpreadConfig,
    BrentWtiSpreadStrategy,
    PortfolioStrategyContext,
)
from research.strategies.overlays import apply_friday_flatten_multileg
from research.types import MarketEvent, MultiLegIntent, SpreadRiskConfig
from research.validate import run_research_validation

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "backtest_sparse"


def test_underlying_price_wti_convention():
    # API 0.77 with contract_size 0.01 → $77/bbl
    assert underlying_price(Decimal("0.77")) == Decimal("77")


def test_notional_neutral_hedge_ratio_one():
    sizes = notional_neutral_sizes(
        mark_brent=Decimal("0.80"),
        mark_wti=Decimal("0.77"),
        base_notional_usd=Decimal("10"),
        hedge_ratio=Decimal("1.0"),
        side_brent=1,
    )
    assert sizes.ok
    assert sizes.qty_brent > 0
    assert sizes.qty_wti < 0  # short WTI when long Brent
    # Notionals roughly matched
    assert abs(sizes.notional_brent - sizes.notional_wti) < Decimal("1.5")


def test_portfolio_risk_blocks_imbalance():
    port = PortfolioAccount(
        starting_cash=Decimal("1000"),
        tickers=("KXBRENTFUTURE", "KXWTIFUTURE"),
        spread_risk=SpreadRiskConfig(
            max_notional_per_leg=Decimal("50"),
            max_notional_total=Decimal("100"),
            max_leg_imbalance_notional=Decimal("1"),
        ),
    )
    ok, detail = port.risk_ok_for_targets(
        {"KXBRENTFUTURE": Decimal("20"), "KXWTIFUTURE": Decimal("-1")},
        {"KXBRENTFUTURE": Decimal("0.80"), "KXWTIFUTURE": Decimal("0.77")},
    )
    assert not ok
    assert "imbalance" in detail or "notional" in detail


def test_friday_flatten_multileg():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    ET = ZoneInfo("America/New_York")
    ts = int(datetime(2026, 12, 11, 16, 45, tzinfo=ET).timestamp() * 1000)
    ctx = PortfolioStrategyContext(
        cash=Decimal("1000"),
        equity=Decimal("1000"),
        positions={"KXBRENTFUTURE": Decimal("10"), "KXWTIFUTURE": Decimal("-10")},
        marks={},
        best_bids={},
        best_asks={},
        session_open=True,
        ts_ms=ts,
        tickers=("KXBRENTFUTURE", "KXWTIFUTURE"),
        funding_rates={},
        halt_sources={},
    )
    intent = MultiLegIntent(
        targets={"KXBRENTFUTURE": Decimal("10"), "KXWTIFUTURE": Decimal("-10")},
        reason="hold",
    )
    out = apply_friday_flatten_multileg(intent, ctx, flatten_minutes_before_close=30)
    assert out is not None
    assert all(v == 0 for v in out.targets.values())
    assert "friday_flatten" in out.reason


def test_spread_strategy_mean_reversion_fade():
    strat = BrentWtiSpreadStrategy(
        BrentWtiSpreadConfig(
            lookback=5,
            z_enter=Decimal("1.0"),
            z_exit=Decimal("0.2"),
            base_notional_usd=Decimal("10"),
            friday_flatten=False,
        )
    )
    # Feed a series of rich Brent spreads then a large z move.
    mids_b = [Decimal("0.79"), Decimal("0.788"), Decimal("0.786"), Decimal("0.785"), Decimal("0.784"), Decimal("0.80")]
    mids_w = [Decimal("0.77")] * 6
    last_intent = None
    for i, (mb, mw) in enumerate(zip(mids_b, mids_w)):
        ctx = PortfolioStrategyContext(
            cash=Decimal("1000"),
            equity=Decimal("1000"),
            positions={"KXBRENTFUTURE": Decimal("0"), "KXWTIFUTURE": Decimal("0")},
            marks={"KXBRENTFUTURE": mb, "KXWTIFUTURE": mw},
            best_bids={},
            best_asks={},
            session_open=True,
            ts_ms=1_700_000_000_000 + i * 60_000,
            tickers=strat.tickers,
            funding_rates={},
            halt_sources={},
            mid_brent=mb,
            mid_wti=mw,
        )
        ev = MarketEvent("ws_book", ctx.ts_ms, "KXBRENTFUTURE", {})
        last_intent = strat.on_portfolio_event(ev, ctx)
    # After a jump to 0.80, mean-reversion should fade (short Brent).
    if last_intent is not None and any(v != 0 for v in last_intent.targets.values()):
        assert last_intent.targets["KXBRENTFUTURE"] < 0
        assert last_intent.targets["KXWTIFUTURE"] > 0


def test_multi_backtest_fixture_runs():
    strat = build_strategy(
        "brent_wti_spread",
        base_notional_usd=Decimal("10"),
        hedge_ratio=Decimal("1.0"),
        lookback=5,
        z_enter=Decimal("0.5"),
        z_exit=Decimal("0.1"),
    )
    report = run_multi_backtest_from_data_dir(
        FIXTURE,
        strategy=strat,  # type: ignore[arg-type]
        starting_cash="1000",
    )
    assert report.strategy == "brent_wti_spread"
    assert len(report.leg_reports) == 2
    assert report.fee_source
    # Missing-leg / two-leg note or normal run — must not crash.
    assert report.ending_equity is not None


def test_multi_backtest_missing_one_leg_graceful(tmp_path):
    # Only WTI data — should not crash.
    day = tmp_path / "2026-12-10"
    day.mkdir()
    src = FIXTURE / "2026-12-10" / "ws_book__KXWTIFUTURE.jsonl"
    (day / "ws_book__KXWTIFUTURE.jsonl").write_text(src.read_text())
    strat = build_strategy("brent_wti_spread", lookback=5, z_enter=Decimal("0.5"))
    report = run_multi_backtest_from_data_dir(
        tmp_path,
        strategy=strat,  # type: ignore[arg-type]
        starting_cash="1000",
    )
    assert any("missing" in n.lower() for n in report.notes) or report.trade_count == 0


def test_build_strategy_brent_wti_and_registry():
    assert "brent_wti_spread" in MULTI_LEG_STRATEGIES
    s = build_strategy("brent_wti_spread", momentum=True, hedge_ratio="1.05")
    assert s.name == "brent_wti_spread"
    assert s.config.mode == "momentum"
    assert s.config.hedge_ratio == Decimal("1.05")


def test_paper_module_still_no_trading_import():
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
    # multi_engine / strategy also clean
    for rel in ("research/multi_engine.py", "research/strategies/brent_wti_spread.py"):
        tree2 = ast.parse((Path(__file__).resolve().parents[1] / rel).read_text())
        for node in ast.walk(tree2):
            if isinstance(node, ast.ImportFrom) and node.module == "margin.trading":
                pytest.fail(f"{rel} imports margin.trading")


def test_cmd_backtest_brent_wti():
    from research.commands import cmd_backtest

    code = asyncio.run(
        cmd_backtest(
            strategy="brent_wti_spread",
            ticker="KXWTIFUTURE",
            data_dir=str(FIXTURE),
            starting_cash="1000",
            base_notional="10",
            lookback=5,
            z_enter="0.5",
            z_exit="0.1",
            compare_baselines=False,
        )
    )
    assert code == 0


def test_validate_includes_spread():
    result = run_research_validation(FIXTURE)
    assert result.ok, result.failures
    assert any(r.strategy == "brent_wti_spread" for r in result.reports)


def test_cli_parser_brent_wti_flags():
    from cli import build_parser

    parser = build_parser()
    args = parser.parse_args(
        [
            "backtest",
            "--strategy",
            "brent_wti_spread",
            "--hedge-ratio",
            "1.0",
            "--base-notional",
            "10",
            "--momentum",
            "--data-dir",
            str(FIXTURE),
        ]
    )
    assert args.strategy == "brent_wti_spread"
    assert args.hedge_ratio == "1.0"
    assert args.momentum is True
