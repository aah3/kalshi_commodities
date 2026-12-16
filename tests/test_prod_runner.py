"""Production runner: paper cannot send; live gates; session; resume. No network."""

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
from research.account import SimAccount
from research.live_gates import LiveGateError, require_live_runner_gates
from research.paper import LiveOrderForbidden
from research.runner_policy import paper_intent_permitted, session_action
from research.runner_state import LegSnapshot, RunnerState, load_runner_state, load_status, save_runner_state

ET = ZoneInfo("America/New_York")


def _ms(y, m, d, hh, mm) -> int:
    return int(datetime(y, m, d, hh, mm, tzinfo=ET).timestamp() * 1000)


def test_paper_runner_source_does_not_import_trading():
    root = Path(__file__).resolve().parents[1]
    for rel in ("research/paper_runner.py", "research/paper.py", "research/run_commands.py", "research/live_gates.py"):
        tree = ast.parse((root / rel).read_text())
        for node in ast.walk(tree):
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module]
            for name in mods:
                assert name != "margin.trading" and not name.startswith("margin.trading."), rel
    # Importing the paper runner must not load the trading module.
    sys.modules.pop("margin.trading", None)
    import research.paper_runner as paper_runner

    assert "margin.trading" not in sys.modules
    assert hasattr(paper_runner, "PaperStrategyRunner")


def test_paper_runner_place_order_forbidden():
    from research.paper_runner import PaperStrategyRunner

    runner = PaperStrategyRunner(strategy_name="funding_carry", credentials=object())  # type: ignore[arg-type]
    with pytest.raises(LiveOrderForbidden):
        runner.place_order(side="buy")
    with pytest.raises(LiveOrderForbidden):
        runner.send({})


def test_live_refuses_without_each_gate(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_PROD_ORDERS", False)
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    with pytest.raises(LiveGateError, match="confirm-prod"):
        require_live_runner_gates(mode="live", confirm_prod=False)
    with pytest.raises(LiveGateError, match="KALSHI_ALLOW_PROD_ORDERS"):
        require_live_runner_gates(mode="live", confirm_prod=True)
    with pytest.raises(LiveGateError, match="mode live"):
        require_live_runner_gates(mode="paper", confirm_prod=True)

    monkeypatch.setattr(config, "ALLOW_PROD_ORDERS", True)
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: True)
    with pytest.raises(Exception, match="kill-switch"):
        require_live_runner_gates(mode="live", confirm_prod=True)


def test_live_allows_only_when_all_gates_present(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_PROD_ORDERS", True)
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: False)
    decision = require_live_runner_gates(mode="live", confirm_prod=True)
    assert decision.allow_send
    assert decision.mode == "prod-send"


def test_cmd_run_live_refuses_before_credentials():
    from research.run_commands import cmd_run

    code = asyncio.run(cmd_run(strategy="funding_carry", mode="live", confirm_prod=False))
    assert code == 2
    code_env = asyncio.run(cmd_run(strategy="brent_wti_spread", mode="live", confirm_prod=True))
    assert code_env == 2


def test_session_flatten_and_weekend_idle():
    # Wednesday midday — trade.
    assert session_action(_ms(2026, 12, 9, 12, 0)) == "trade"
    # Friday 16:45 ET — flatten window.
    assert session_action(_ms(2026, 12, 11, 16, 45)) == "flatten"
    # Friday 16:00 ET — still trade (outside 30m).
    assert session_action(_ms(2026, 12, 11, 16, 0)) == "trade"
    # Saturday — idle.
    assert session_action(_ms(2026, 12, 12, 12, 0)) == "idle"
    # Sunday before 18:00 — idle.
    assert session_action(_ms(2026, 12, 13, 17, 0)) == "idle"
    # Sunday 18:30 — trade.
    assert session_action(_ms(2026, 12, 13, 18, 30)) == "trade"


def test_kill_switch_blocks_new_paper_exposure_allows_flatten():
    positions = {"KXWTIFUTURE": Decimal("2")}
    ok, _ = paper_intent_permitted(
        kill_switch=True,
        positions=positions,
        targets={"KXWTIFUTURE": Decimal("5")},
    )
    assert not ok
    ok_flat, detail = paper_intent_permitted(
        kill_switch=True,
        positions=positions,
        targets={"KXWTIFUTURE": Decimal("0")},
    )
    assert ok_flat
    assert "reduce" in detail or "flatten" in detail
    ok_open, _ = paper_intent_permitted(
        kill_switch=False,
        positions={"KXWTIFUTURE": Decimal("0")},
        targets={"KXWTIFUTURE": Decimal("1")},
    )
    assert ok_open


def test_restart_resumes_paper_position(tmp_path):
    acct = SimAccount(starting_cash=Decimal("1000"), ticker="KXWTIFUTURE")
    acct.cash = Decimal("880.5")
    acct.position = Decimal("4")
    acct.entry_price = Decimal("0.77")
    acct.fees_paid = Decimal("0.02")
    acct.set_mark(Decimal("0.78"))
    state = RunnerState(
        strategy="funding_carry",
        mode="paper",
        tickers=("KXWTIFUTURE",),
        starting_cash=Decimal("1000"),
        legs={"KXWTIFUTURE": LegSnapshot.from_account(acct)},
        last_event_ts_ms=1_700_000_000_000,
        session_action="trade",
    )
    save_runner_state(state, tmp_path)
    loaded = load_runner_state(tmp_path)
    assert loaded is not None
    restored = SimAccount(starting_cash=Decimal("1"), ticker="KXWTIFUTURE")
    loaded.legs["KXWTIFUTURE"].apply(restored)
    assert restored.position == Decimal("4")
    assert restored.cash == Decimal("880.5")
    assert restored.entry_price == Decimal("0.77")
    assert restored.mark == Decimal("0.78")
    assert restored.fees_paid == Decimal("0.02")
    status = load_status(tmp_path)
    assert status is not None
    assert status["mode"] == "paper"
    # Spread signal side resumes with the book so a restart does not look flat.
    from research.strategies.brent_wti_spread import BrentWtiSpreadStrategy

    spread = BrentWtiSpreadStrategy()
    spread._side = -1
    spread._history.append(1.5)
    state.strategy_state = {"side": spread._side, "history": list(spread._history)}
    save_runner_state(state, tmp_path)
    again = load_runner_state(tmp_path)
    assert again is not None and again.strategy_state["side"] == -1
    assert status["strategy"] == "funding_carry"
    assert status["positions"]["KXWTIFUTURE"] == "4"
    assert "commodity" not in status
    assert status["last_event_ts_ms"] == 1_700_000_000_000


def test_cli_run_defaults_to_paper_and_status_parses():
    from cli import build_parser
    from research.run_commands import cmd_status

    parser = build_parser()
    args = parser.parse_args(["run", "--strategy", "funding_carry"])
    assert args.mode == "paper"
    assert args.confirm_prod is False
    args_live = parser.parse_args(
        ["run", "--strategy", "brent_wti_spread", "--mode", "live", "--confirm-prod", "--cancel-on-exit"]
    )
    assert args_live.mode == "live"
    assert args_live.confirm_prod is True
    code = cmd_status(state_dir="/tmp/does-not-exist-runner-status")
    assert code == 1
