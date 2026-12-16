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
    # Wide explicit levels so the jump is a flip, not a vol take-profit.
    wide = dict(take_profit=Decimal("50"), stop_loss=Decimal("50"))
    fade = _strategy(**wide)
    _feed(fade, ["1"] * 10 + ["2"])
    assert fade._side == -1
    # One print jumps z through the opposite extreme without a quiet exit.
    flip = _feed(fade, ["0"])
    assert flip[0] is not None
    assert flip[0].target_position == Decimal("10")
    assert "signal_flip" in flip[0].reason

    quiet = _strategy(**wide)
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


def test_omitted_levels_use_realized_vol_and_explicit_flags_stay_unchanged(monkeypatch):
    from research.strategies.commodity_zscore import realized_vol_dollars

    logged: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        "research.strategies.commodity_zscore.logger.info",
        lambda msg, **fields: logged.append((msg, fields)),
    )

    # 10 ones then 2 → 10 changes: nine 0s and one +1. σ = 0.3 dollars.
    marks = [Decimal("1")] * 10 + [Decimal("2")]
    sigma = realized_vol_dollars(marks, 10)
    assert sigma == Decimal("0.3")

    hold = _strategy(mode="momentum")
    assert hold.config.take_profit is None
    assert hold.config.stop_loss is None
    _feed(hold, ["1"] * 10 + ["2"])
    assert hold._side == 1
    assert hold._tp_source == "vol"
    assert hold._sl_source == "vol"
    assert hold._active_take_profit == Decimal("0.60000000")
    assert hold._active_stop_loss == Decimal("0.30000000")
    assert logged and logged[-1][0] == "commodity_zscore exits"
    assert logged[-1][1]["take_profit_source"] == "vol"
    assert logged[-1][1]["stop_loss_source"] == "vol"
    assert logged[-1][1]["units"] == "dollars_per_api_contract"
    # 0.02 is inside 2σ, so the long stays on.
    nxt = _feed(hold, ["2.02"])
    assert nxt[0] is None
    assert hold._side == 1
    # Exactly 2σ of profit exits, and the level is not recomputed.
    hit = _feed(hold, ["2.60"])
    assert hit[0] is not None
    assert hit[0].target_position == 0
    assert "take_profit" in hit[0].reason
    assert "(vol)" in hit[0].reason

    flagged = _strategy(mode="momentum", take_profit=Decimal("0.01"), stop_loss=Decimal("0.005"))
    _feed(flagged, ["1"] * 10 + ["2"])
    assert flagged._active_take_profit == Decimal("0.01")
    assert flagged._active_stop_loss == Decimal("0.005")
    assert flagged._tp_source == "flag"
    assert flagged._sl_source == "flag"
    assert "(flag)" in _feed(flagged, ["2.02"])[0].reason

    mixed = _strategy(mode="momentum", take_profit=Decimal("0.01"))
    _feed(mixed, ["1"] * 10 + ["2"])
    assert mixed._active_take_profit == Decimal("0.01")
    assert mixed._tp_source == "flag"
    assert mixed._active_stop_loss == Decimal("0.30000000")
    assert mixed._sl_source == "vol"


def test_refuses_entry_without_enough_vol_history(monkeypatch):
    warnings: list[str] = []
    monkeypatch.setattr(
        "research.strategies.commodity_zscore.logger.warning",
        lambda msg, **fields: warnings.append(msg),
    )
    # Z-score is ready at 10 marks (9 changes) but vol_lookback is 10.
    early = _strategy(mode="momentum", vol_lookback=10)
    intents = _feed(early, ["1"] * 9 + ["2"])
    assert early._side == 0
    assert intents[-1] is None
    assert early._last_refusal is not None
    assert "not enough mark history" in early._last_refusal
    assert "Not inventing" in early._last_refusal
    assert warnings and "not enough mark history" in warnings[-1]
    # The next mark completes the window, so the same strategy may enter.
    entered = _feed(early, ["2.1"])
    assert early._side == 1
    assert entered[-1] is not None
    assert early._tp_source == "vol"
    assert len(warnings) == 1

    # Constant changes → σ = 0. Do not invent a level.
    flat_changes = _strategy(mode="momentum", vol_lookback=10)
    _feed(flat_changes, [str(i) for i in range(1, 12)])
    assert flat_changes._side == 0
    assert flat_changes._last_refusal is not None
    assert "realized vol is 0" in flat_changes._last_refusal

    # One explicit flag does not invent the omitted side before vol exists.
    one_flag = _strategy(mode="momentum", take_profit=Decimal("0.01"), vol_lookback=10)
    _feed(one_flag, ["1"] * 9 + ["2"])
    assert one_flag._side == 0
    assert one_flag._last_refusal is not None
    assert "not enough mark history" in one_flag._last_refusal

    # Both flags are used as-is, so a short history can still trade.
    explicit = _strategy(
        mode="momentum",
        take_profit=Decimal("0.01"),
        stop_loss=Decimal("0.005"),
        vol_lookback=50,
    )
    _feed(explicit, ["1"] * 9 + ["2"])
    assert explicit._side == 1
    assert explicit._tp_source == "flag"
    assert explicit._sl_source == "flag"
    assert explicit._active_take_profit == Decimal("0.01")


def test_vol_multipliers_scale_sigma():
    scaled = _strategy(
        mode="momentum",
        stop_vol_mult=Decimal("3"),
        take_profit_vol_mult=Decimal("4"),
        vol_lookback=10,
    )
    _feed(scaled, ["1"] * 10 + ["2"])
    assert scaled._active_stop_loss == Decimal("0.90000000")
    assert scaled._active_take_profit == Decimal("1.20000000")
    with pytest.raises(ValueError, match="vol_lookback"):
        CommodityZScoreConfig(vol_lookback=1)
    with pytest.raises(ValueError, match="stop_vol_mult"):
        CommodityZScoreConfig(stop_vol_mult=Decimal("0"))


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

    from research.commands import cmd_backtest

    code = asyncio.run(
        cmd_backtest(
            strategy="commodity_zscore",
            ticker="KXWTIFUTURE",
            data_dir=str(FIXTURE),
            compare_baselines=False,
            momentum=True,
            vol_lookback=5,
            stop_vol_mult="1",
            take_profit_vol_mult="2",
        )
    )
    assert code == 0
    explicit = asyncio.run(
        cmd_backtest(
            strategy="commodity_zscore",
            ticker="KXBRENTFUTURE",
            data_dir=str(FIXTURE),
            compare_baselines=False,
            momentum=True,
            take_profit="0.01",
            stop_loss="0.005",
        )
    )
    assert explicit == 0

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
    omitted = parser.parse_args(
        ["paper", "--strategy", "commodity_zscore", "--ticker", "KXBRENTFUTURE", "--momentum"]
    )
    assert omitted.take_profit is None
    assert omitted.stop_loss is None
    assert omitted.vol_lookback is None
    run_vol = parser.parse_args(
        [
            "run",
            "--strategy",
            "commodity_zscore",
            "--mode",
            "paper",
            "--ticker",
            "KXBRENTFUTURE",
            "--momentum",
            "--vol-lookback",
            "8",
            "--stop-vol-mult",
            "1",
            "--take-profit-vol-mult",
            "2",
        ]
    )
    assert run_vol.vol_lookback == 8
    assert run_vol.stop_vol_mult == "1"
    assert run_vol.take_profit_vol_mult == "2"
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
    runner.strategy._active_take_profit = Decimal("0.02")
    runner.strategy._active_stop_loss = Decimal("0.01")
    runner.strategy._tp_source = "vol"
    runner.strategy._sl_source = "flag"
    runner.strategy._entry_vol = Decimal("0.01")
    runner.strategy._history.append(0.77)
    saved = runner._capture_strategy_state()
    runner.strategy._side = 0
    runner.strategy._entry_price = None
    runner.strategy._block_reentry = False
    runner.strategy._active_take_profit = None
    runner.strategy._active_stop_loss = None
    runner.strategy._tp_source = None
    runner.strategy._sl_source = None
    runner.strategy._entry_vol = None
    runner.strategy._history.clear()
    runner._restore_strategy_state(saved)
    assert runner.strategy._side == 1
    assert runner.strategy._entry_price == Decimal("0.77")
    assert runner.strategy._block_reentry is True
    assert runner.strategy._active_take_profit == Decimal("0.02")
    assert runner.strategy._active_stop_loss == Decimal("0.01")
    assert runner.strategy._tp_source == "vol"
    assert runner.strategy._sl_source == "flag"
    assert runner.strategy._entry_vol == Decimal("0.01")
    assert list(runner.strategy._history) == [0.77]
    with pytest.raises(LiveOrderForbidden):
        runner.place_order()
    with pytest.raises(ValueError, match="funding_carry"):
        PaperStrategyRunner(strategy_name="buy_and_hold", credentials=object())  # type: ignore[arg-type]
