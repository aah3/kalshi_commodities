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
    reversion = parser.parse_args(
        [
            "run",
            "--strategy",
            "brent_wti_spread",
            "--mode",
            "paper",
            "--base-notional",
            "10",
            "--hedge-ratio",
            "1.0",
            "--take-profit-pct",
            "3",
            "--stop-loss-pct",
            "5",
        ]
    )
    assert reversion.momentum is False
    assert reversion.take_profit_pct == "3"
    assert reversion.stop_loss_pct == "5"
    follow = parser.parse_args(
        [
            "run",
            "--strategy",
            "brent_wti_spread",
            "--mode",
            "paper",
            "--momentum",
            "--take-profit",
            "1.5",
            "--stop-loss",
            "2",
            "--take-profit-pct",
            "3",
            "--stop-loss-pct",
            "5",
        ]
    )
    assert follow.momentum is True
    assert follow.take_profit == "1.5"
    assert follow.stop_loss == "2"


# --- minute bars, one spread, percent exits ---------------------------------

BAR_MS = 60_000
TS0 = 1_700_000_040_000  # exact 1-minute boundary
_BRENT = "KXBRENTFUTURE"
_WTI = "KXWTIFUTURE"


def _spread_ctx(
    strat: BrentWtiSpreadStrategy,
    mb: Decimal,
    mw: Decimal,
    ts: int,
    *,
    positions: dict[str, Decimal] | None = None,
    halt: dict | None = None,
    session_open: bool = True,
) -> PortfolioStrategyContext:
    pos = positions if positions is not None else {_BRENT: Decimal("0"), _WTI: Decimal("0")}
    return PortfolioStrategyContext(
        cash=Decimal("1000"),
        equity=Decimal("1000"),
        positions=pos,
        marks={_BRENT: mb, _WTI: mw},
        best_bids={},
        best_asks={},
        session_open=session_open,
        ts_ms=ts,
        tickers=strat.tickers,
        funding_rates={},
        halt_sources=halt or {},
        mid_brent=mb,
        mid_wti=mw,
    )


def _book(strat: BrentWtiSpreadStrategy, mb: str, mw: str, ts: int, **kw):
    ev = MarketEvent("ws_book", ts, _BRENT, {})
    return strat.on_portfolio_event(ev, _spread_ctx(strat, Decimal(mb), Decimal(mw), ts, **kw))


def _feed_spread(
    strat: BrentWtiSpreadStrategy,
    points: list[tuple[str, str]],
    *,
    start: int = TS0,
    step: int = BAR_MS,
    positions: dict[str, Decimal] | None = None,
) -> tuple[list, int]:
    out = []
    ts = start
    for i, (mb, mw) in enumerate(points):
        ts = start + i * step
        out.append(_book(strat, mb, mw, ts, positions=positions))
    return out, ts


def _spike_path() -> list[tuple[str, str]]:
    # Nine calm minutes then one rich Brent print. On minute bars, z = 3.
    return [("0.78", "0.77")] * 9 + [("0.90", "0.77")]


def _strategy(**kwargs) -> BrentWtiSpreadStrategy:
    raw = dict(friday_flatten=False, base_notional_usd=Decimal("10"), lookback=20, z_enter=Decimal("2"))
    raw.update(kwargs)
    return BrentWtiSpreadStrategy(BrentWtiSpreadConfig(**raw))


def _open_book(strat: BrentWtiSpreadStrategy) -> dict[str, Decimal]:
    return {_BRENT: strat._qty_brent or Decimal("0"), _WTI: strat._qty_wti or Decimal("0")}


def test_z_uses_minute_bars_not_raw_ticks():
    points = _spike_path()
    ticks = _strategy()
    tick_intents, _ = _feed_spread(ticks, points, step=1_000)
    assert ticks._side == 0
    assert tick_intents[-1] is None
    assert len(ticks._history) == 1

    bars = _strategy()
    intents, entered_ts = _feed_spread(bars, points, step=BAR_MS)
    assert len(bars._history) == 10
    assert bars._side == -1
    assert intents[-1] is not None
    assert intents[-1].targets[_BRENT] < 0
    assert intents[-1].targets[_WTI] > 0
    # One tick later, inside the same second, must not also flatten.
    wiggle = _book(bars, "0.9001", "0.77", entered_ts + 200, positions=_open_book(bars))
    assert bars._side == -1
    assert wiggle is None or "spread_exit" not in wiggle.reason
    assert bars._zscore() is not None and abs(bars._zscore()) > Decimal("0.5")


def test_no_exit_when_z_inside_band():
    """|z| < 0.5 does not flatten while spread PnL is inside the take-profit and stop."""
    strat = _strategy(take_profit=Decimal("1000"), stop_loss=Decimal("1000"))
    _feed_spread(strat, _spike_path())
    assert strat._side == -1
    level = float(strat._entry_spread)
    strat._history.clear()
    for _ in range(12):
        strat._history.append(level)
    strat._bar_bucket = TS0
    quiet_ts = TS0 + 12 * BAR_MS
    intent = _book(strat, "0.90", "0.77", quiet_ts, positions=_open_book(strat))
    z = strat._zscore()
    assert z is not None and abs(z) < Decimal("0.5")
    assert strat._unrealized_spread_pnl == Decimal("0")
    assert strat._side == -1
    assert intent is None
    assert "spread_exit" not in (intent.reason if intent else "")


def test_exit_on_take_profit_and_stop_loss():
    tp = _strategy()
    _feed_spread(tp, _spike_path())
    assert tp._side == -1
    assert tp._tp_source == "pct"
    assert tp._sl_source == "pct"
    assert tp._tp_pct == Decimal("3")
    assert tp._sl_pct == Decimal("5")
    assert tp._spread_notional is not None
    assert tp._active_take_profit == (Decimal("3") / Decimal("100")) * tp._spread_notional
    assert tp._active_stop_loss == (Decimal("5") / Decimal("100")) * tp._spread_notional
    entry_b = tp._entry_mark_brent
    assert entry_b is not None and tp._qty_brent is not None
    # Short Brent profits when Brent's mark falls.
    rich_drop = entry_b - (tp._active_take_profit / abs(tp._qty_brent)) - Decimal("0.01")
    hit = _book(tp, str(rich_drop), "0.77", TS0 + 10 * BAR_MS, positions=_open_book(tp))
    assert hit is not None
    assert hit.targets[_BRENT] == 0
    assert hit.targets[_WTI] == 0
    assert "take_profit" in hit.reason
    assert "spread_exit" not in hit.reason
    assert tp._side == 0

    sl = _strategy()
    _feed_spread(sl, _spike_path())
    assert sl._side == -1 and sl._entry_mark_brent is not None and sl._qty_brent is not None
    rich_up = sl._entry_mark_brent + (sl._active_stop_loss / abs(sl._qty_brent)) + Decimal("0.01")
    stopped = _book(sl, str(rich_up), "0.77", TS0 + 10 * BAR_MS, positions=_open_book(sl))
    assert stopped is not None
    assert "stop_loss" in stopped.reason
    assert stopped.targets[_BRENT] == 0
    assert sl._side == 0


def test_no_second_entry_while_position_open():
    strat = _strategy(take_profit=Decimal("1000"), stop_loss=Decimal("1000"))
    _feed_spread(strat, _spike_path())
    assert strat._side == -1
    # Same minute, replace the spike with a cheap print so z flips through -2.
    # Wide dollar exits keep this inside the band.
    cheap_ts = TS0 + 9 * BAR_MS + 500
    intent = _book(strat, "0.67", "0.77", cheap_ts, positions=_open_book(strat))
    z = strat._zscore()
    assert z is not None and z <= Decimal("-2")
    assert strat._side == -1
    assert intent is None

    # Book already open, strategy flat: do not open another spread.
    blocked = _strategy()
    for _ in range(9):
        blocked._history.append(1.0)
    blocked._bar_bucket = TS0 - BAR_MS
    opened = {_BRENT: Decimal("-11"), _WTI: Decimal("12")}
    again = _book(blocked, "0.90", "0.77", TS0, positions=opened)
    assert again is None
    assert blocked._side == 0


def test_no_reentry_on_the_same_minute_bar():
    strat = _strategy()
    _feed_spread(strat, _spike_path())
    assert strat._side == -1 and strat._entry_mark_brent is not None and strat._qty_brent is not None
    entry_bucket = TS0 + 9 * BAR_MS
    drop = strat._entry_mark_brent - (strat._active_take_profit / abs(strat._qty_brent)) - Decimal("0.01")
    flat = _book(strat, str(drop), "0.77", entry_bucket + 1_000, positions=_open_book(strat))
    assert flat is not None and "take_profit" in flat.reason
    assert strat._side == 0
    # Price snaps back to the entry extreme in that same minute. Do not re-enter.
    replay = _book(strat, "0.90", "0.77", entry_bucket + 2_000)
    assert replay is None
    assert strat._side == 0
    assert abs(strat._zscore()) >= Decimal("2")
    # The next minute is a new bar and may enter.
    nxt = _book(strat, "0.90", "0.77", entry_bucket + BAR_MS)
    assert nxt is not None
    assert strat._side == -1
    assert nxt.targets[_BRENT] < 0
    assert nxt.targets[_WTI] > 0


def test_momentum_side_is_opposite_of_reversion():
    fade = _strategy(mode="mean_reversion")
    follow = _strategy(mode="momentum")
    fade_intents, _ = _feed_spread(fade, _spike_path())
    follow_intents, _ = _feed_spread(follow, _spike_path())
    assert fade_intents[-1] is not None and follow_intents[-1] is not None
    assert fade._side == -1
    assert follow._side == 1
    assert fade_intents[-1].targets[_BRENT] < 0
    assert fade_intents[-1].targets[_WTI] > 0
    assert follow_intents[-1].targets[_BRENT] > 0
    assert follow_intents[-1].targets[_WTI] < 0
    assert "mean_reversion" in fade_intents[-1].reason
    assert "momentum" in follow_intents[-1].reason
    built = build_strategy("brent_wti_spread", momentum=True, take_profit_pct="3", stop_loss_pct="5")
    assert built.config.mode == "momentum"
    assert built.config.take_profit_pct == Decimal("3")
    assert built.config.stop_loss_pct == Decimal("5")


def test_dollar_exit_wins_over_percent():
    strat = _strategy(
        take_profit=Decimal("1.25"),
        stop_loss=Decimal("2.5"),
        take_profit_pct=Decimal("3"),
        stop_loss_pct=Decimal("5"),
    )
    _feed_spread(strat, _spike_path())
    assert strat._side == -1
    assert strat._active_take_profit == Decimal("1.25")
    assert strat._active_stop_loss == Decimal("2.5")
    assert strat._tp_source == "dollar"
    assert strat._sl_source == "dollar"
    assert strat._tp_pct is None
    assert strat._dollar_overrides_percent is True


def test_friday_flatten_clears_spread_side():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    ts = int(datetime(2026, 12, 11, 16, 45, tzinfo=ZoneInfo("America/New_York")).timestamp() * 1000)
    strat = BrentWtiSpreadStrategy(BrentWtiSpreadConfig(friday_flatten=True))
    strat._side = -1
    strat._entry_z = Decimal("2.5")
    strat._qty_brent = Decimal("-11")
    strat._qty_wti = Decimal("12")
    intent = _book(
        strat,
        "0.90",
        "0.77",
        ts,
        positions={_BRENT: Decimal("-11"), _WTI: Decimal("12")},
    )
    assert intent is not None
    assert "friday_flatten" in intent.reason
    assert all(v == 0 for v in intent.targets.values())
    assert strat._side == 0
    assert strat._entry_z is None


def test_halt_flattens_spread():
    strat = _strategy()
    strat._side = 1
    strat._entry_z = Decimal("2")
    intent = _book(strat, "0.80", "0.77", TS0, halt={_BRENT: ["maintenance"]})
    assert intent is not None
    assert "halt_sources" in intent.reason
    assert strat._side == 0


def test_spread_pct_flags_must_be_positive():
    with pytest.raises(ValueError, match="take_profit"):
        BrentWtiSpreadConfig(take_profit=Decimal("0"))
    with pytest.raises(ValueError, match="stop_loss_pct"):
        BrentWtiSpreadConfig(stop_loss_pct=Decimal("0"))


def test_backtest_cli_accepts_spread_percent_exits():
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
            compare_baselines=False,
            take_profit_pct="3",
            stop_loss_pct="5",
            momentum=True,
        )
    )
    assert code == 0


def _assert_open_leg_prices(text: str) -> None:
    brent_cost = text.index(f"{_BRENT} cost_basis=0.905")
    brent_last = text.index(f"{_BRENT} last_price=0.88")
    wti_cost = text.index(f"{_WTI} cost_basis=0.765")
    wti_last = text.index(f"{_WTI} last_price=0.77")
    side_at = text.index("side=short_brent_long_wti")
    entry_at = text.index("entry_spread=")
    assert side_at < brent_cost < brent_last < wti_cost < wti_last < entry_at


def test_paper_runner_persists_spread_hold(tmp_path, capsys):
    """Status shows the open spread: side, leg prices, entry z, z, entry spread, pnl, tp/sl."""
    import json
    from types import SimpleNamespace

    from research.paper_runner import PaperStrategyRunner
    from research.portfolio import PortfolioAccount
    from research.run_commands import cmd_status

    runner = PaperStrategyRunner(
        strategy_name="brent_wti_spread",
        credentials=object(),  # type: ignore[arg-type]
        starting_cash="1000",
        strategy_kwargs={"lookback": 5, "take_profit_pct": "3", "stop_loss_pct": "5"},
        state_dir=str(tmp_path),
    )
    strat = runner.strategy
    for px in (1.0, 1.0, 1.0, 1.0, 13.0):
        strat._history.append(px)
    strat._side = -1
    strat._entry_z = Decimal("3")
    strat._entry_spread = Decimal("13")
    strat._unrealized_spread_pnl = Decimal("0.12")
    strat._spread_notional = Decimal("19.14")
    strat._qty_brent = Decimal("-11")
    strat._qty_wti = Decimal("12")
    strat._entry_mark_brent = Decimal("0.90")
    strat._entry_mark_wti = Decimal("0.77")
    strat._active_take_profit = Decimal("0.5742")
    strat._active_stop_loss = Decimal("0.957")
    strat._tp_source = "pct"
    strat._sl_source = "pct"
    strat._tp_pct = Decimal("3")
    strat._sl_pct = Decimal("5")
    strat._bar_bucket = TS0
    strat._blocked_bucket = TS0
    saved = runner._capture_strategy_state()
    strat._side = 0
    strat._entry_z = None
    strat._entry_spread = None
    strat._unrealized_spread_pnl = None
    strat._qty_brent = None
    strat._qty_wti = None
    strat._entry_mark_brent = None
    strat._entry_mark_wti = None
    strat._active_take_profit = None
    strat._active_stop_loss = None
    strat._tp_pct = None
    strat._sl_pct = None
    strat._bar_bucket = None
    strat._blocked_bucket = None
    strat._history.clear()
    runner._restore_strategy_state(saved)
    assert runner.strategy._side == -1
    assert runner.strategy._entry_z == Decimal("3")
    assert runner.strategy._entry_spread == Decimal("13")
    assert runner.strategy._unrealized_spread_pnl == Decimal("0.12")
    assert runner.strategy._qty_brent == Decimal("-11")
    assert runner.strategy._qty_wti == Decimal("12")
    assert runner.strategy._entry_mark_brent == Decimal("0.90")
    assert runner.strategy._active_take_profit == Decimal("0.5742")
    assert runner.strategy._tp_pct == Decimal("3")
    assert runner.strategy._sl_pct == Decimal("5")
    assert runner.strategy._blocked_bucket == TS0
    assert list(runner.strategy._history) == [1.0, 1.0, 1.0, 1.0, 13.0]

    port = PortfolioAccount(starting_cash=Decimal("1000"), tickers=(_BRENT, _WTI))
    port.legs[_BRENT].position = Decimal("-11")
    port.legs[_BRENT].entry_price = Decimal("0.905")
    port.legs[_BRENT].mark = Decimal("0.88")
    port.legs[_WTI].position = Decimal("12")
    port.legs[_WTI].entry_price = Decimal("0.765")
    port.legs[_WTI].mark = Decimal("0.77")
    runner._multi_engine = SimpleNamespace(portfolio=port)
    runner._persist()

    state_file = json.loads((tmp_path / "state.json").read_text())
    assert state_file["spread"]["side"] == "short_brent_long_wti"
    assert state_file["spread"]["entry_spread"] == "13"
    assert state_file["spread"]["z_entry"] == "3"
    assert state_file["spread"]["unrealized_spread_pnl"] == "0.12"
    assert state_file["spread"]["take_profit"] == "0.5742"
    assert state_file["spread"]["take_profit_pct"] == "3"
    assert state_file["spread"]["legs"][_BRENT]["cost_basis"] == "0.905"
    assert state_file["spread"]["legs"][_BRENT]["last_price"] == "0.88"
    assert state_file["spread"]["legs"][_WTI]["cost_basis"] == "0.765"
    assert state_file["spread"]["legs"][_WTI]["last_price"] == "0.77"
    assert state_file["strategy_state"]["entry_z"] == "3"
    assert state_file["strategy_state"]["current_z"] == format(strat._zscore(), "f")
    status_file = json.loads((tmp_path / "status.json").read_text())
    assert status_file["spread"]["legs"] == state_file["spread"]["legs"]

    assert cmd_status(state_dir=str(tmp_path)) == 0
    heartbeat = capsys.readouterr().out
    _assert_open_leg_prices(heartbeat)

    (tmp_path / "status.json").unlink()
    assert cmd_status(state_dir=str(tmp_path)) == 0
    opened = capsys.readouterr().out
    assert "strategy=brent_wti_spread" in opened
    assert "side=short_brent_long_wti" in opened
    _assert_open_leg_prices(opened)
    assert "entry_spread=13" in opened
    assert "z_entry=3" in opened
    assert f"z={state_file['spread']['z']}" in opened
    assert "unrealized_spread_pnl=0.12" in opened
    assert "take_profit=0.5742 pct=3" in opened
    assert "stop_loss=0.957 pct=5" in opened

    port.legs[_BRENT].position = Decimal("0")
    port.legs[_BRENT].entry_price = None
    port.legs[_WTI].position = Decimal("0")
    port.legs[_WTI].entry_price = None
    strat._clear_position_state()
    runner._persist()
    assert cmd_status(state_dir=str(tmp_path)) == 0
    flat = capsys.readouterr().out
    assert "side=flat" in flat
    assert f"{_BRENT} cost_basis=\n" in flat
    assert f"{_BRENT} last_price=0.88" in flat
    assert f"{_WTI} cost_basis=\n" in flat
    assert f"{_WTI} last_price=0.77" in flat
    assert "entry_spread=\n" in flat
    assert "z_entry=\n" in flat
    assert "unrealized_spread_pnl=\n" in flat
    assert "take_profit=\n" in flat
    assert "stop_loss=\n" in flat
    assert "pct=" not in flat
    assert f"z={format(strat._zscore(), 'f')}" in flat


def test_status_prints_each_spread_leg_from_saved_state(tmp_path, capsys):
    """Cost basis is the fill. Last price is the mark. Blank when that value was not saved."""
    from research.run_commands import cmd_status
    from research.runner_state import LegSnapshot, RunnerState, save_runner_state, spread_status_view

    def leg(ticker: str, pos: str, entry: str | None, mark: str | None) -> LegSnapshot:
        return LegSnapshot(
            ticker=ticker,
            cash=Decimal("500"),
            position=Decimal(pos),
            entry_price=Decimal(entry) if entry is not None else None,
            mark=Decimal(mark) if mark is not None else None,
            realized_pnl=Decimal("0"),
            fees=Decimal("0"),
            funding_paid=Decimal("0"),
            funding_received=Decimal("0"),
        )

    state = RunnerState(
        strategy="brent_wti_spread",
        mode="paper",
        tickers=(_BRENT, _WTI),
        starting_cash=Decimal("1000"),
        legs={
            _BRENT: leg(_BRENT, "11", None, "0.94"),
            _WTI: leg(_WTI, "-12", "0.76", None),
        },
        strategy_state={
            "entry_spread": "18",
            "entry_z": "2.2",
            "current_z": "1.4",
            "unrealized_spread_pnl": "0.33",
            "active_take_profit": "0.50",
            "active_stop_loss": "0.80",
            "tp_pct": "3",
            "sl_pct": "5",
        },
    )
    view = spread_status_view(state)
    assert view is not None
    assert view["side"] == "long_brent_short_wti"
    assert view["entry_spread"] == "18"
    assert view["unrealized_spread_pnl"] == "0.33"
    assert view["legs"][_BRENT] == {"cost_basis": None, "last_price": "0.94"}
    assert view["legs"][_WTI] == {"cost_basis": "0.76", "last_price": None}
    assert list(view["legs"]) == [_BRENT, _WTI]

    save_runner_state(state, tmp_path)
    (tmp_path / "state.json").unlink()
    assert cmd_status(state_dir=str(tmp_path)) == 0
    opened = capsys.readouterr().out
    assert "strategy=brent_wti_spread" in opened
    assert "side=long_brent_short_wti" in opened
    assert f"{_BRENT} cost_basis=\n" in opened
    assert f"{_BRENT} last_price=0.94" in opened
    assert f"{_WTI} cost_basis=0.76" in opened
    assert f"{_WTI} last_price=\n" in opened
    assert "entry_spread=18" in opened
    assert "z_entry=2.2" in opened
    assert "z=1.4" in opened
    assert "unrealized_spread_pnl=0.33" in opened
    assert "take_profit=0.50 pct=3" in opened
    assert "stop_loss=0.80 pct=5" in opened
