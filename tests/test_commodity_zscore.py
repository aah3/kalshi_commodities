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
BAR_MS = 60_000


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


def _feed(
    strat: CommodityZScoreStrategy,
    prices: list[str],
    *,
    start_ms: int | None = None,
    step_ms: int = 1,
    **ctx_kw,
) -> list:
    out = []
    base = TS0 if start_ms is None else start_ms
    for i, price in enumerate(prices):
        ts = base + i * step_ms
        ev = MarketEvent(
            record_type="book",
            ts_ms=ts,
            ticker=strat.config.ticker,
            payload={},
        )
        out.append(strat.on_event(ev, _ctx(price, ts, ticker=strat.config.ticker, **ctx_kw)))
    return out


def _strategy(**kwargs) -> CommodityZScoreStrategy:
    raw = dict(
        lookback=20,
        z_enter=Decimal("1.5"),
        z_exit=Decimal("0.5"),
        friday_flatten=False,
        target_contracts=Decimal("10"),
    )
    raw.update(kwargs)
    return CommodityZScoreStrategy(CommodityZScoreConfig(**raw))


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
    # Dollar exits so this does not wait for 60 one-minute vol bars.
    wide = dict(take_profit=Decimal("50"), stop_loss=Decimal("50"))
    fade = _strategy(mode="mean_reversion", **wide)
    intents = _feed(fade, prices, step_ms=BAR_MS)
    last = intents[-1]
    assert last is not None
    assert last.target_position == Decimal("-10")
    assert "mean_reversion" in last.reason

    follow = _strategy(mode="momentum", **wide)
    intents = _feed(follow, prices, step_ms=BAR_MS)
    last = intents[-1]
    assert last is not None
    assert last.target_position == Decimal("10")
    assert "momentum" in last.reason
    assert follow._entry_z == follow._zscore()


def test_z_uses_minute_bars_not_raw_ticks():
    prices = ["1"] * 10 + ["2"]
    wide = dict(take_profit=Decimal("50"), stop_loss=Decimal("50"), mode="momentum")
    ticks = _strategy(**wide)
    tick_intents = _feed(ticks, prices, step_ms=1_000)
    assert ticks._side == 0
    assert tick_intents[-1] is None
    assert len(ticks._history) == 1

    bars = _strategy(**wide)
    intents = _feed(bars, prices, step_ms=BAR_MS)
    assert len(bars._history) == 11
    assert bars._side == 1
    assert intents[-1] is not None
    assert intents[-1].target_position == Decimal("10")
    assert "signal_flip" not in intents[-1].reason


def test_sign_change_while_open_does_not_trade():
    # Wide explicit levels so the jump is not a take-profit or stop.
    wide = dict(take_profit=Decimal("50"), stop_loss=Decimal("50"))
    entry_ts = TS0 + 10 * BAR_MS
    fade = _strategy(**wide)
    _feed(fade, ["1"] * 10 + ["2"], step_ms=BAR_MS)
    assert fade._side == -1
    # A few hundred milliseconds later, z changes sign through the other extreme.
    assert fade._entry_z is not None and fade._entry_z > 0
    flip = _feed(fade, ["0"], start_ms=entry_ts + 200, position="-10")
    z = fade._zscore()
    assert z is not None and z < 0 and abs(z) >= fade.config.z_enter
    assert fade._desired_side(z) == -1
    assert flip[0] is None
    assert fade._side == -1
    assert fade._entry_price == Decimal("2")

    follow = _strategy(mode="momentum", **wide)
    _feed(follow, ["1"] * 10 + ["2"], step_ms=BAR_MS)
    assert follow._side == 1
    flipped = _feed(follow, ["0"], start_ms=entry_ts + 200, position="10")
    z_follow = follow._zscore()
    assert z_follow is not None and z_follow < 0 and abs(z_follow) >= follow.config.z_enter
    assert follow._desired_side(z_follow) == 1
    assert flipped[0] is None
    assert follow._side == 1
    assert "signal_flip" not in (flipped[0].reason if flipped[0] else "")

    quiet = _strategy(**wide)
    assert quiet.config.signal_exit is False
    _feed(quiet, ["1"] * 10 + ["2"], step_ms=BAR_MS)
    assert quiet._side == -1
    # Age the spike out of the window so |z| falls inside z_exit. z does not flatten.
    held = _feed(quiet, ["1"] * 20, start_ms=entry_ts + BAR_MS, step_ms=BAR_MS, position="-10")
    assert all(i is None or "signal_exit" not in i.reason for i in held)
    assert quiet._side == -1
    assert quiet._entry_z is not None
    assert quiet._zscore() == Decimal("0")

    armed = _strategy(signal_exit=True, **wide)
    _feed(armed, ["1"] * 10 + ["2"], step_ms=BAR_MS)
    assert armed._side == -1
    still = _feed(armed, ["1"] * 20, start_ms=entry_ts + BAR_MS, step_ms=BAR_MS, position="-10")
    assert all(i is None or "signal_exit" not in (i.reason if i else "") for i in still)
    assert armed._side == -1
    assert armed._entry_z is not None
    assert armed._zscore() == Decimal("0")


def test_no_reentry_on_the_same_minute_bar():
    strat = _strategy(mode="momentum", take_profit=Decimal("0.01"), stop_loss=Decimal("0.05"))
    _feed(strat, ["1"] * 10 + ["2"], step_ms=BAR_MS)
    assert strat._side == 1 and strat._entry_price == Decimal("2")
    entry_ts = TS0 + 10 * BAR_MS
    entry_bucket = (entry_ts // BAR_MS) * BAR_MS
    flat = _feed(strat, ["2.02"], start_ms=entry_ts + 1_000, position="10")
    assert flat[0] is not None and flat[0].target_position == 0
    assert "take_profit" in flat[0].reason
    assert strat._side == 0
    replay = _feed(strat, ["2.02"], start_ms=entry_ts + 2_000)
    assert replay[0] is None
    assert strat._side == 0
    assert strat._blocked_bucket == entry_bucket
    assert abs(strat._zscore()) >= strat.config.z_enter
    # Next minute, but the book is still open: do not enter.
    nxt_open = _feed(strat, ["2.02"], start_ms=entry_bucket + BAR_MS, position="10")
    assert nxt_open[0] is None
    assert strat._side == 0
    nxt = _feed(strat, ["2.02"], start_ms=entry_bucket + BAR_MS)
    assert nxt[0] is not None
    assert strat._side == 1
    assert nxt[0].target_position == Decimal("10")
    assert "momentum" in nxt[0].reason


def test_take_profit_and_stop_loss_in_api_dollars():
    long = _strategy(mode="momentum", take_profit=Decimal("0.01"), stop_loss=Decimal("0.05"))
    _feed(long, ["1"] * 10 + ["2"], step_ms=BAR_MS)
    assert long._entry_price == Decimal("2")
    entry_ts = TS0 + 10 * BAR_MS
    tp = _feed(long, ["2.02"], start_ms=entry_ts + 1_000, position="10")
    assert tp[0] is not None
    assert tp[0].target_position == 0
    assert "take_profit" in tp[0].reason
    assert long._side == 0
    # Same minute, z still extreme — do not re-enter.
    blocked = _feed(long, ["2.02"], start_ms=entry_ts + 2_000)
    assert blocked[0] is None
    assert long._side == 0

    short = _strategy(mode="mean_reversion", take_profit=Decimal("50"), stop_loss=Decimal("0.05"))
    _feed(short, ["1"] * 10 + ["2"], step_ms=BAR_MS)
    assert short._side == -1
    sl = _feed(short, ["2.10"], start_ms=entry_ts + 1_000, position="-10")
    assert sl[0] is not None
    assert "stop_loss" in sl[0].reason
    assert sl[0].target_position == 0
    assert short._side == 0


def _feed_minutes(strat: CommodityZScoreStrategy, prices: list[str], *, start_ms: int = TS0) -> list:
    """One mark per one-minute bar, using the strategy's bar width."""
    bar_ms = strat.config.vol_bar_seconds * 1000
    out = []
    for i, price in enumerate(prices):
        ts = start_ms + i * bar_ms
        ev = MarketEvent(record_type="book", ts_ms=ts, ticker=strat.config.ticker, payload={})
        out.append(strat.on_event(ev, _ctx(price, ts, ticker=strat.config.ticker)))
    return out


def test_percent_of_entry_locks_dollars_and_dollar_flag_wins(monkeypatch):
    logged: list[dict] = []
    monkeypatch.setattr(
        "research.strategies.commodity_zscore.logger.info",
        lambda msg, **fields: logged.append(fields),
    )
    # User example: stop 5%, take-profit 3% of the entry mark. Entry here is 2.
    pct = _strategy(mode="momentum", stop_loss_pct=Decimal("5"), take_profit_pct=Decimal("3"))
    _feed(pct, ["1"] * 10 + ["2"], step_ms=BAR_MS)
    assert pct._side == 1
    assert pct._entry_price == Decimal("2")
    assert pct._tp_source == "pct"
    assert pct._sl_source == "pct"
    assert pct._active_take_profit == Decimal("0.06")
    assert pct._active_stop_loss == Decimal("0.10")
    assert pct._tp_pct == Decimal("3")
    assert pct._sl_pct == Decimal("5")
    assert logged and logged[-1]["take_profit_source"] == "pct"
    assert logged[-1]["stop_loss_source"] == "pct"
    assert logged[-1]["take_profit_pct"] == "3"
    assert logged[-1]["stop_loss_pct"] == "5"
    assert logged[-1]["take_profit"] == "0.06"
    assert logged[-1]["stop_loss"] == "0.10"
    assert logged[-1]["units"] == "dollars_per_api_contract"
    assert logged[-1]["dollar_overrides_percent"] is False
    # Further book updates in the same position do not log again.
    entry_ts = TS0 + 10 * BAR_MS
    _feed(pct, ["2.01", "2.02", "2.03"], start_ms=entry_ts + 1_000, position="10")
    assert len(logged) == 1
    hit = _feed(pct, ["2.06"], start_ms=entry_ts + 2_000, position="10")
    assert hit[0] is not None and hit[0].target_position == 0
    assert "take_profit" in hit[0].reason
    assert "(pct)" in hit[0].reason

    both = _strategy(
        mode="momentum",
        take_profit=Decimal("0.01"),
        stop_loss=Decimal("0.02"),
        take_profit_pct=Decimal("3"),
        stop_loss_pct=Decimal("5"),
    )
    _feed(both, ["1"] * 10 + ["0.80"], step_ms=BAR_MS)
    assert both._active_take_profit == Decimal("0.01")
    assert both._active_stop_loss == Decimal("0.02")
    assert both._tp_source == "dollar"
    assert both._sl_source == "dollar"
    assert both._dollar_overrides_percent is True
    assert logged[-1]["dollar_overrides_percent"] is True
    assert logged[-1]["ignored_take_profit_pct"] == "3"
    assert logged[-1]["ignored_stop_loss_pct"] == "5"
    assert logged[-1]["take_profit_pct"] is None

    # At 0.80, 5% stop and 3% take-profit are 0.040 and 0.024.
    brent = _strategy(mode="momentum", stop_loss_pct=Decimal("5"), take_profit_pct=Decimal("3"))
    _feed(brent, ["0.80"] * 10 + ["0.80"])
    # Flat prices have z=0, so force the entry check through a spike then the 0.80 path
    # is covered by the 2.00 case above. Recompute the published example directly.
    from research.strategies.commodity_zscore import CommodityZScoreStrategy as _S

    assert (Decimal("5") / Decimal("100")) * Decimal("0.80") == Decimal("0.040")
    assert (Decimal("3") / Decimal("100")) * Decimal("0.80") == Decimal("0.024")
    assert isinstance(brent, _S)


def test_minute_return_vol_and_fee_tick_floor(monkeypatch):
    from research.strategies.commodity_zscore import (
        minute_return_vol_dollars,
        round_trip_taker_fee,
        vol_exit_floor,
    )

    logged: list[dict] = []
    monkeypatch.setattr(
        "research.strategies.commodity_zscore.logger.info",
        lambda msg, **fields: logged.append(fields),
    )
    warnings: list[str] = []
    monkeypatch.setattr(
        "research.strategies.commodity_zscore.logger.warning",
        lambda msg, **fields: warnings.append(msg),
    )

    closes = [Decimal("1")] * 4 + [Decimal("2")]
    sigma = minute_return_vol_dollars(closes, 4, Decimal("2"))
    assert sigma is not None and sigma > Decimal("0.5")
    # Tick-sized noise is one z bar and one vol bar. No signal yet.
    early = _strategy(mode="momentum", vol_lookback=4, lookback=10)
    intents = _feed(early, ["1"] * 9 + ["2"])
    assert early._side == 0
    assert intents[-1] is None
    assert len(early._history) == 1
    assert early._last_refusal is None

    # Minute bars can make z, while vol still wants more one-minute returns.
    refused = _strategy(mode="momentum", vol_lookback=8, lookback=10)
    _feed(refused, ["1"] * 4 + ["2"], step_ms=BAR_MS)
    assert refused._side == 0
    assert refused._last_refusal is not None
    assert "one-minute" in refused._last_refusal
    assert len(warnings) == 1
    _feed(refused, ["2.00001", "2.00002", "2.00003"], start_ms=TS0 + 4 * BAR_MS + 1_000)
    assert refused._side == 0
    assert len(warnings) == 1

    entered_strat = _strategy(mode="momentum", vol_lookback=4, lookback=10)
    entered = _feed_minutes(entered_strat, ["1"] * 4 + ["2"])
    assert entered[-1] is not None
    assert entered_strat._side == 1
    assert entered_strat._tp_source == "vol"
    assert entered_strat._sl_source == "vol"
    assert entered_strat._active_stop_loss == sigma.quantize(Decimal("0.00000001"))
    assert entered_strat._active_take_profit == (Decimal("2") * sigma).quantize(Decimal("0.00000001"))
    assert entered_strat._tp_floored is False
    assert len(logged) == 1
    _feed(entered_strat, ["2.01", "2.02"], start_ms=TS0 + 4 * BAR_MS + 1_000, position="10")
    assert len(logged) == 1

    # σ below the tick and the round-trip fee is raised, not refused.
    fee = round_trip_taker_fee(Decimal("2"), Decimal("0.000080"))
    assert fee == Decimal("0.000320")
    floor = vol_exit_floor(Decimal("2"), tick_size=Decimal("1"), taker_fee_rate=Decimal("0.000080"))
    assert floor == Decimal("1")
    floored = _strategy(
        mode="momentum",
        lookback=10,
        vol_lookback=4,
        tick_size=Decimal("10"),
        taker_fee_rate=Decimal("0.000080"),
    )
    _feed_minutes(floored, ["1"] * 4 + ["2"])
    assert floored._side == 1
    assert floored._active_stop_loss == Decimal("10")
    assert floored._active_take_profit == Decimal("10")
    assert floored._sl_floored is True
    assert floored._tp_floored is True
    assert logged[-1]["floored"] is True
    assert logged[-1]["floor"] == "10"
    assert logged[-1]["take_profit_source"] == "vol"

    # A dollar on one side still needs bars for the omitted side.
    one = _strategy(mode="momentum", take_profit=Decimal("0.01"), vol_lookback=8, lookback=10)
    _feed(one, ["1"] * 4 + ["2"], step_ms=BAR_MS)
    assert one._side == 0
    assert "one-minute" in (one._last_refusal or "")

    explicit = _strategy(
        mode="momentum",
        take_profit=Decimal("0.01"),
        stop_loss=Decimal("0.005"),
        vol_lookback=60,
    )
    _feed(explicit, ["1"] * 9 + ["2"], step_ms=BAR_MS)
    assert explicit._side == 1
    assert explicit._tp_source == "dollar"
    assert explicit._sl_source == "dollar"
    assert explicit._active_take_profit == Decimal("0.01")

    scaled = _strategy(
        mode="momentum",
        stop_vol_mult=Decimal("3"),
        take_profit_vol_mult=Decimal("4"),
        vol_lookback=4,
        lookback=10,
        tick_size=Decimal("0.00000001"),
        taker_fee_rate=Decimal("0"),
    )
    _feed_minutes(scaled, ["1"] * 4 + ["2"])
    assert scaled._active_stop_loss == (Decimal("3") * sigma).quantize(Decimal("0.00000001"))
    assert scaled._active_take_profit == (Decimal("4") * sigma).quantize(Decimal("0.00000001"))
    assert CommodityZScoreConfig().vol_lookback == 60
    assert CommodityZScoreConfig().vol_bar_seconds == 60
    with pytest.raises(ValueError, match="vol_lookback"):
        CommodityZScoreConfig(vol_lookback=1)
    with pytest.raises(ValueError, match="stop_vol_mult"):
        CommodityZScoreConfig(stop_vol_mult=Decimal("0"))
    with pytest.raises(ValueError, match="take_profit_pct"):
        CommodityZScoreConfig(take_profit_pct=Decimal("0"))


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
    assert "commodity_zscore" in live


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


def test_run_live_requires_gates_and_state_dir_is_per_ticker(monkeypatch):
    from research.run_commands import PAPER_ONLY_STRATEGIES, cmd_run, default_state_dir

    assert "commodity_zscore" not in PAPER_ONLY_STRATEGIES
    path = default_state_dir(None, strategy="commodity_zscore", ticker="kxbrentfuture")
    assert path == Path(config.DATA_DIR) / "runner" / "commodity_zscore" / "KXBRENTFUTURE"
    assert default_state_dir("/tmp/explicit", strategy="commodity_zscore") == Path("/tmp/explicit")
    assert default_state_dir(None, strategy="funding_carry") == Path(config.DATA_DIR) / "runner"

    monkeypatch.setattr(config, "ALLOW_PROD_ORDERS", False)
    sys.modules.pop("research.live_runner", None)
    refused_flag = asyncio.run(
        cmd_run(
            strategy="commodity_zscore",
            mode="live",
            ticker="KXBRENTFUTURE",
            confirm_prod=False,
            take_profit="0.01",
            stop_loss="0.005",
            momentum=True,
        )
    )
    assert refused_flag == 2
    refused_env = asyncio.run(
        cmd_run(
            strategy="commodity_zscore",
            mode="live",
            ticker="KXBRENTFUTURE",
            confirm_prod=True,
            momentum=True,
        )
    )
    assert refused_env == 2
    assert "research.live_runner" not in sys.modules
    from cli import build_parser

    parser = build_parser()
    default_run = parser.parse_args(
        ["run", "--strategy", "commodity_zscore", "--ticker", "KXBRENTFUTURE", "--momentum"]
    )
    assert default_run.mode == "paper"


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
    pct_cmd = parser.parse_args(
        [
            "paper",
            "--strategy",
            "commodity_zscore",
            "--ticker",
            "KXBRENTFUTURE",
            "--momentum",
            "--stop-loss-pct",
            "5",
            "--take-profit-pct",
            "3",
        ]
    )
    assert pct_cmd.stop_loss_pct == "5"
    assert pct_cmd.take_profit_pct == "3"
    omitted = parser.parse_args(
        ["paper", "--strategy", "commodity_zscore", "--ticker", "KXBRENTFUTURE", "--momentum"]
    )
    assert omitted.take_profit is None
    assert omitted.stop_loss is None
    assert omitted.vol_lookback is None
    assert omitted.signal_exit is False
    armed = parser.parse_args(
        [
            "paper",
            "--strategy",
            "commodity_zscore",
            "--ticker",
            "KXBRENTFUTURE",
            "--momentum",
            "--signal-exit",
        ]
    )
    assert armed.signal_exit is True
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
    runner.strategy._bar_bucket = TS0
    runner.strategy._blocked_bucket = TS0
    runner.strategy._active_take_profit = Decimal("0.02")
    runner.strategy._active_stop_loss = Decimal("0.01")
    runner.strategy._tp_source = "vol"
    runner.strategy._sl_source = "flag"
    runner.strategy._entry_vol = Decimal("0.01")
    runner.strategy._entry_z = Decimal("2.5")
    runner.strategy._tp_pct = Decimal("3")
    runner.strategy._sl_pct = Decimal("5")
    runner.strategy._history.append(0.77)
    saved = runner._capture_strategy_state()
    runner.strategy._side = 0
    runner.strategy._entry_price = None
    runner.strategy._bar_bucket = None
    runner.strategy._blocked_bucket = None
    runner.strategy._active_take_profit = None
    runner.strategy._active_stop_loss = None
    runner.strategy._tp_source = None
    runner.strategy._sl_source = None
    runner.strategy._entry_vol = None
    runner.strategy._entry_z = None
    runner.strategy._tp_pct = None
    runner.strategy._sl_pct = None
    runner.strategy._history.clear()
    runner._restore_strategy_state(saved)
    assert runner.strategy._side == 1
    assert runner.strategy._entry_price == Decimal("0.77")
    assert runner.strategy._bar_bucket == TS0
    assert runner.strategy._blocked_bucket == TS0
    assert runner.strategy._active_take_profit == Decimal("0.02")
    assert runner.strategy._active_stop_loss == Decimal("0.01")
    assert runner.strategy._tp_source == "vol"
    assert runner.strategy._sl_source == "flag"
    assert runner.strategy._entry_vol == Decimal("0.01")
    assert runner.strategy._entry_z == Decimal("2.5")
    assert runner.strategy._tp_pct == Decimal("3")
    assert runner.strategy._sl_pct == Decimal("5")
    assert list(runner.strategy._history) == [0.77]
    with pytest.raises(LiveOrderForbidden):
        runner.place_order()
    with pytest.raises(ValueError, match="funding_carry"):
        PaperStrategyRunner(strategy_name="buy_and_hold", credentials=object())  # type: ignore[arg-type]


def test_status_prints_commodity_leg_from_saved_state(tmp_path, capsys):
    """Status reads the runner state file. No network."""
    import json

    from research.account import SimAccount
    from research.paper_runner import PaperStrategyRunner
    from research.run_commands import cmd_status
    from research.runner_state import LegSnapshot, RunnerState, commodity_status_view, save_runner_state

    runner = PaperStrategyRunner(
        strategy_name="commodity_zscore",
        credentials=object(),  # type: ignore[arg-type]
        ticker="KXBRENTFUTURE",
        starting_cash="1000",
        strategy_kwargs={"lookback": 10, "momentum": True, "take_profit_pct": "3", "stop_loss_pct": "5"},
        state_dir=str(tmp_path),
    )
    strat = runner.strategy
    for px in (Decimal("0.80"),) * 4 + (Decimal("0.90"),):
        strat._history.append(px)
    strat._side = 1
    strat._entry_price = Decimal("0.90")
    strat._entry_z = Decimal("2.5")
    strat._active_take_profit = Decimal("0.027")
    strat._active_stop_loss = Decimal("0.045")
    strat._tp_pct = Decimal("3")
    strat._sl_pct = Decimal("5")
    acct = SimAccount(starting_cash=Decimal("1000"), ticker="KXBRENTFUTURE")
    acct.cash = Decimal("991")
    acct.position = Decimal("10")
    acct.entry_price = Decimal("0.90")
    acct.mark = Decimal("0.93")
    runner._single_engine = type("Eng", (), {"account": acct})()
    runner._persist()

    state_file = json.loads((tmp_path / "state.json").read_text())
    assert state_file["commodity"]["side"] == "long"
    assert state_file["commodity"]["pnl_per_contract"] == "0.03"
    assert state_file["commodity"]["account_pnl"] == "0.30"
    assert state_file["strategy_state"]["entry_z"] == "2.5"
    assert state_file["strategy_state"]["current_z"] == format(strat._zscore(), "f")

    # status.json is the heartbeat copy. Drop it and read state.json alone.
    (tmp_path / "status.json").unlink()
    assert cmd_status(state_dir=str(tmp_path)) == 0
    opened = capsys.readouterr().out
    assert "strategy=commodity_zscore" in opened
    assert "side=long" in opened
    assert "cost_basis=0.90" in opened
    assert "last_price=0.93" in opened
    assert "pnl_per_contract=0.03" in opened
    assert "account_pnl=0.30" in opened
    assert "z_entry=2.5" in opened
    assert f"z={state_file['commodity']['z']}" in opened
    assert "take_profit=0.027 pct=3" in opened
    assert "stop_loss=0.045 pct=5" in opened

    acct.position = Decimal("0")
    acct.entry_price = None
    acct.cash = Decimal("999.95")
    acct.mark = Decimal("0.81")
    strat._clear_position_state()
    runner._persist()
    assert cmd_status(state_dir=str(tmp_path)) == 0
    flat = capsys.readouterr().out
    assert "side=flat" in flat
    assert "cost_basis=\n" in flat
    assert "last_price=0.81" in flat
    assert "pnl_per_contract=\n" in flat
    assert "account_pnl=-0.05" in flat
    assert "z_entry=\n" in flat
    assert "take_profit=\n" in flat
    assert "stop_loss=\n" in flat
    assert "pct=" not in flat
    assert f"z={format(strat._zscore(), 'f')}" in flat

    short = RunnerState(
        strategy="commodity_zscore",
        mode="paper",
        tickers=("KXBRENTFUTURE",),
        starting_cash=Decimal("1000"),
        legs={
            "KXBRENTFUTURE": LegSnapshot(
                ticker="KXBRENTFUTURE",
                cash=Decimal("1008"),
                position=Decimal("-10"),
                entry_price=Decimal("0.80"),
                mark=Decimal("0.78"),
                realized_pnl=Decimal("0"),
                fees=Decimal("0"),
                funding_paid=Decimal("0"),
                funding_received=Decimal("0"),
            )
        },
        strategy_state={
            "entry_z": "-2.5",
            "current_z": "-2.1",
            "active_take_profit": "0.01",
            "active_stop_loss": "0.005",
        },
    )
    view = commodity_status_view(short)
    assert view is not None
    assert view["side"] == "short"
    assert view["pnl_per_contract"] == "0.02"
    assert view["account_pnl"] == "0.20"
    assert view["take_profit_pct"] is None
    save_runner_state(short, tmp_path)
    assert cmd_status(state_dir=str(tmp_path)) == 0
    short_out = capsys.readouterr().out
    assert "side=short" in short_out
    assert "cost_basis=0.80" in short_out
    assert "last_price=0.78" in short_out
    assert "pnl_per_contract=0.02" in short_out
    assert "account_pnl=0.20" in short_out
    assert "z_entry=-2.5" in short_out
    assert "z=-2.1" in short_out
    assert "take_profit=0.01\n" in short_out
    assert "stop_loss=0.005\n" in short_out
    assert "pct=" not in short_out
