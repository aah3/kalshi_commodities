"""Single-commodity z-score strategy. Fixtures only — no network."""

from __future__ import annotations

import ast
import asyncio
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

import config
from research.engine import run_backtest_from_data_dir
from research.paper import LiveOrderForbidden
from research.strategies import build_strategy
from research.strategies.base import StrategyContext
from research.strategies.commodity_zscore import (
    ALLOWED_TICKERS,
    CommodityZScoreConfig,
    CommodityZScoreStrategy,
)
from research.types import MarketEvent
from research.validate import run_research_validation

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "backtest_sparse"
ET = ZoneInfo("America/New_York")
TS0 = 1_700_000_000_000  # Tuesday — not a Friday flatten window


def _ctx(mark: str, ts: int, *, ticker: str = "KXWTIFUTURE", halt: list | None = None, position: str = "0") -> StrategyContext:
    return StrategyContext(
        position=Decimal(position),
        cash=Decimal("1000"),
        equity=Decimal("1000"),
        mark=Decimal(mark),
        best_bid=None,
        best_ask=None,
        session_open=True,
        funding_rate_estimate=None,
        funding_mark=None,
        premium_index=None,
        funding_deadband=None,
        funding_cap=None,
        halt_sources=list(halt or []),
        ts_ms=ts,
        ticker=ticker,
    )


def _feed(strat: CommodityZScoreStrategy, prices: list[str], **ctx_kw) -> list:
    out = []
    for i, price in enumerate(prices):
        ev = MarketEvent(
            record_type="book",
            ts_ms=TS0 + i,
            ticker=strat.config.ticker,
            payload={},
        )
        out.append(strat.on_event(ev, _ctx(price, TS0 + i, ticker=strat.config.ticker, **ctx_kw)))
    return out


def _strategy(**kwargs) -> CommodityZScoreStrategy:
    cfg = CommodityZScoreConfig(
        lookback=20,
        z_enter=Decimal("1.5"),
        z_exit=Decimal("0.5"),
        friday_flatten=False,
        target_contracts=Decimal("10"),
        **kwargs,
    )
    return CommodityZScoreStrategy(cfg)


def test_unknown_ticker_rejected_without_network():
    with pytest.raises(ValueError, match="unknown ticker"):
        CommodityZScoreConfig(ticker="NOT_A_FUTURE")
    with pytest.raises(ValueError, match="unknown ticker"):
        build_strategy("commodity_zscore", ticker="BOGUS")


def test_each_energy_ticker_accepted():
    assert set(ALLOWED_TICKERS) == {
        "KXWTIFUTURE",
        "KXBRENTFUTURE",
        "KXHHGASFUTURE",
        "KXRBOBFUTURE",
        "KXDIESELFUTURE",
    }
    for ticker in ALLOWED_TICKERS:
        strat = build_strategy("commodity_zscore", ticker=ticker.lower())
        assert strat.config.ticker == ticker


def test_mean_reversion_fades_spike_momentum_follows():
    prices = ["1"] * 10 + ["2"]
    fade = _strategy(mode="mean_reversion")
    intents = _feed(fade, prices)
    last = intents[-1]
    assert last is not None
    assert last.target_position == Decimal("-10")
    assert "mean_reversion" in last.reason

    follow = _strategy(mode="momentum")
    intents = _feed(follow, prices)
    last = intents[-1]
    assert last is not None
    assert last.target_position == Decimal("10")
    assert "momentum" in last.reason


def test_signal_flip_and_signal_exit():
    fade = _strategy()
    _feed(fade, ["1"] * 10 + ["2"])
    assert fade._side == -1
    # One print jumps z through the opposite extreme without a quiet exit.
    flip = _feed(fade, ["0"])
    assert flip[0] is not None
    assert flip[0].target_position == Decimal("10")
    assert "signal_flip" in flip[0].reason

    quiet = _strategy()
    _feed(quiet, ["1"] * 10 + ["2"])
    assert quiet._side == -1
    # Age the spike out of the window so |z| falls inside z_exit.
    exits = _feed(quiet, ["1"] * 20)
    assert any(i is not None and i.target_position == 0 and "signal_exit" in i.reason for i in exits)
    assert quiet._side == 0


def test_take_profit_and_stop_loss_in_api_dollars():
    long = _strategy(mode="momentum", take_profit=Decimal("0.01"), stop_loss=Decimal("0.05"))
    _feed(long, ["1"] * 10 + ["2"])
    assert long._entry_price == Decimal("2")
    tp = _feed(long, ["2.02"])
    assert tp[0] is not None
    assert tp[0].target_position == 0
    assert "take_profit" in tp[0].reason
    assert long._block_reentry is True
    assert long._side == 0
    # Still extreme — do not immediately re-enter.
    blocked = _feed(long, ["2.02"])
    assert blocked[0] is None

    short = _strategy(mode="mean_reversion", stop_loss=Decimal("0.05"))
    _feed(short, ["1"] * 10 + ["2"])
    assert short._side == -1
    sl = _feed(short, ["2.10"])
    assert sl[0] is not None
    assert "stop_loss" in sl[0].reason
    assert sl[0].target_position == 0


def test_omitted_tp_sl_holds_through_small_move():
    hold = _strategy(mode="momentum")
    assert hold.config.take_profit is None
    assert hold.config.stop_loss is None
    _feed(hold, ["1"] * 10 + ["2"])
    nxt = _feed(hold, ["2.02"])
    assert nxt[0] is None
    assert hold._side == 1


def test_friday_flatten_clears_side():
    ts = int(datetime(2026, 12, 11, 16, 45, tzinfo=ET).timestamp() * 1000)
    strat = CommodityZScoreStrategy(
        CommodityZScoreConfig(
            mode="momentum",
            lookback=20,
            z_enter=Decimal("1.5"),
            friday_flatten=True,
            target_contracts=Decimal("10"),
        )
    )
    strat._side = 1
    strat._entry_price = Decimal("0.80")
    ev = MarketEvent(record_type="book", ts_ms=ts, ticker="KXWTIFUTURE", payload={})
    intent = strat.on_event(ev, _ctx("0.80", ts, position="10"))
    assert intent is not None
    assert intent.target_position == 0
    assert "friday_flatten" in intent.reason
    assert strat._side == 0
    assert strat._entry_price is None


def test_halt_flattens():
    strat = _strategy(mode="momentum")
    strat._side = 1
    strat._entry_price = Decimal("1")
    ev = MarketEvent(record_type="book", ts_ms=TS0, ticker="KXWTIFUTURE", payload={})
    intent = strat.on_event(ev, _ctx("1", TS0, halt=["maintenance"]))
    assert intent is not None
    assert intent.target_position == 0
    assert "halt_sources" in intent.reason
    assert strat._side == 0


def test_tp_sl_must_be_positive():
    with pytest.raises(ValueError, match="take_profit"):
        CommodityZScoreConfig(take_profit=Decimal("0"))
    with pytest.raises(ValueError, match="stop_loss"):
        CommodityZScoreConfig(stop_loss=Decimal("-1"))


def test_strategy_source_never_imports_trading():
    src = (ROOT / "research" / "strategies" / "commodity_zscore.py").read_text()
    tree = ast.parse(src)
    for node in ast.walk(tree):
        mods: list[str] = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods = [node.module]
        for name in mods:
            assert name != "margin.trading" and not name.startswith("margin.trading.")
    assert "place_order" not in src
    assert "create_order" not in src
    sys.modules.pop("margin.trading", None)
    import research.strategies.commodity_zscore as mod

    assert "margin.trading" not in sys.modules
    assert mod.CommodityZScoreStrategy.name == "commodity_zscore"
    live = (ROOT / "research" / "live_runner.py").read_text()
    assert "commodity_zscore" not in live


def test_backtest_and_validate_on_fixture():
    strat = build_strategy(
        "commodity_zscore",
        ticker="KXWTIFUTURE",
        lookback=5,
        z_enter=Decimal("0.5"),
        z_exit=Decimal("0.1"),
        take_profit=Decimal("0.05"),
        stop_loss=Decimal("0.05"),
    )
    report = run_backtest_from_data_dir(FIXTURE, strategy=strat, ticker="KXWTIFUTURE")
    assert report.strategy == "commodity_zscore"
    assert report.ticker == "KXWTIFUTURE"

    mom = build_strategy(
        "commodity_zscore",
        ticker="KXBRENTFUTURE",
        momentum=True,
        lookback=5,
        z_enter="0.5",
        take_profit="0.01",
        stop_loss="0.005",
    )
    assert mom.config.mode == "momentum"
    assert mom.config.take_profit == Decimal("0.01")
    brent = run_backtest_from_data_dir(FIXTURE, strategy=mom, ticker="KXBRENTFUTURE")
    assert brent.ticker == "KXBRENTFUTURE"

    result = run_research_validation(FIXTURE, ticker="KXWTIFUTURE")
    assert result.ok, result.failures
    joined = "\n".join(result.checks)
    assert "commodity_zscore:" in joined
    assert "commodity_zscore_momentum:" in joined


def test_run_live_refused_and_state_dir_is_per_ticker():
    from research.run_commands import cmd_run, default_state_dir

    path = default_state_dir(None, strategy="commodity_zscore", ticker="kxbrentfuture")
    assert path == Path(config.DATA_DIR) / "runner" / "commodity_zscore" / "KXBRENTFUTURE"
    assert default_state_dir("/tmp/explicit", strategy="commodity_zscore") == Path("/tmp/explicit")
    assert default_state_dir(None, strategy="funding_carry") == Path(config.DATA_DIR) / "runner"

    sys.modules.pop("research.live_runner", None)
    code = asyncio.run(
        cmd_run(
            strategy="commodity_zscore",
            mode="live",
            ticker="KXBRENTFUTURE",
            confirm_prod=True,
            take_profit="0.01",
            stop_loss="0.005",
            momentum=True,
        )
    )
    assert code == 2
    assert "research.live_runner" not in sys.modules


def test_cli_accepts_tp_sl_and_run_choice():
    from cli import build_parser

    parser = build_parser()
    paper = parser.parse_args(
        [
            "paper",
            "--strategy",
            "commodity_zscore",
            "--ticker",
            "KXBRENTFUTURE",
            "--momentum",
            "--take-profit",
            "0.01",
            "--stop-loss",
            "0.005",
        ]
    )
    assert paper.take_profit == "0.01"
    assert paper.stop_loss == "0.005"
    assert paper.momentum is True
    run = parser.parse_args(
        [
            "run",
            "--strategy",
            "commodity_zscore",
            "--mode",
            "paper",
            "--ticker",
            "KXBRENTFUTURE",
            "--take-profit",
            "0.01",
            "--stop-loss",
            "0.005",
        ]
    )
    assert run.strategy == "commodity_zscore"
    with pytest.raises(SystemExit):
        parser.parse_args(["run", "--strategy", "not_a_strategy", "--mode", "paper"])


def test_paper_runner_persists_entry_and_blocks_live_send():
    from research.paper_runner import PaperStrategyRunner

    runner = PaperStrategyRunner(
        strategy_name="commodity_zscore",
        credentials=object(),  # type: ignore[arg-type]
        ticker="KXBRENTFUTURE",
        strategy_kwargs={"take_profit": "0.01", "stop_loss": "0.005", "momentum": True},
        state_dir="/tmp/commodity-zscore-test",
    )
    assert runner.strategy.config.mode == "momentum"
    assert runner.tickers == ("KXBRENTFUTURE",)
    runner.strategy._side = 1
    runner.strategy._entry_price = Decimal("0.77")
    runner.strategy._block_reentry = True
    runner.strategy._history.append(0.77)
    saved = runner._capture_strategy_state()
    runner.strategy._side = 0
    runner.strategy._entry_price = None
    runner.strategy._block_reentry = False
    runner.strategy._history.clear()
    runner._restore_strategy_state(saved)
    assert runner.strategy._side == 1
    assert runner.strategy._entry_price == Decimal("0.77")
    assert runner.strategy._block_reentry is True
    assert list(runner.strategy._history) == [0.77]
    with pytest.raises(LiveOrderForbidden):
        runner.place_order()
    with pytest.raises(ValueError, match="funding_carry"):
        PaperStrategyRunner(strategy_name="buy_and_hold", credentials=object())  # type: ignore[arg-type]
