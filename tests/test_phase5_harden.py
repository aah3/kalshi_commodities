"""Phase 5 hardening: fees, funding truncation, margin/HH, validate, paper guards."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path

import pytest

from research.account import SimAccount
from research.fees import (
    default_fee_schedule,
    load_fee_schedule_from_data_dir,
    parse_fee_tiers_payload,
    resolve_fee_schedule,
)
from research.fill_model import walk_book
from research.funding import accrue_funding, truncate_per_contract_payment
from research.margin_model import (
    estimate_initial_margin,
    liquidation_buffer_pct,
    load_risk_parameters_from_data_dir,
)
from research.paper import (
    LiveOrderForbidden,
    PaperBroker,
    assert_paper_module_safe,
    install_paper_send_guards,
)
from research.strategies import build_strategy
from research.types import FillModelConfig, RiskConfig, StrategyIntent
from research.validate import run_research_validation

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "backtest_sparse"


def test_fee_schedule_from_fixture_jsonl():
    sched = load_fee_schedule_from_data_dir(FIXTURE)
    assert sched is not None
    assert sched.source == "recorded_jsonl"
    assert sched.taker_fee_rate == Decimal("0.000080")
    assert sched.maker_fee_rate == Decimal("0.000040")


def test_fee_cli_override_wins():
    sched = resolve_fee_schedule(
        data_dir=FIXTURE,
        taker_override=Decimal("0.001"),
    )
    assert sched.source == "cli_override"
    assert sched.taker_fee_rate == Decimal("0.001")


def test_fee_default_when_no_data():
    sched = resolve_fee_schedule(data_dir="/nonexistent/path")
    assert sched.source == "scm_default"
    assert sched.taker_fee_rate == default_fee_schedule().taker_fee_rate


def test_parse_fee_tiers_nested():
    parsed = parse_fee_tiers_payload(
        {"tiers": [{"taker_fee_bps": "0.8", "maker_fee_bps": "0.4"}]}
    )
    assert parsed is not None
    assert parsed.taker_fee_rate == Decimal("0.00008")


def test_walk_book_returns_taker_aggressiveness():
    cfg = FillModelConfig(taker_fee_rate=Decimal("0.0001"), fee_source="scm_default")
    result = walk_book(
        side="buy",
        quantity=Decimal("10"),
        bids=[(Decimal("0.77"), Decimal("100"))],
        asks=[(Decimal("0.78"), Decimal("100"))],
        mid=Decimal("0.775"),
        cfg=cfg,
    )
    assert result is not None
    avg, filled, fee, aggr = result
    assert filled == Decimal("10")
    assert aggr == "taker"
    assert fee > 0


def test_walk_book_maker_override():
    cfg = FillModelConfig(use_maker=True, maker_fee_rate=Decimal("0.00004"))
    result = walk_book(
        side="buy",
        quantity=Decimal("5"),
        bids=[],
        asks=[(Decimal("0.78"), Decimal("5"))],
        mid=Decimal("0.77"),
        cfg=cfg,
    )
    assert result is not None
    _, _, _, aggr = result
    assert aggr == "maker"


def test_funding_truncation_and_sign():
    # rate×mark = 0.001 * 0.78 = 0.00078 → trunc to 0.0007
    trunc = truncate_per_contract_payment(Decimal("0.00078"))
    assert trunc == Decimal("0.0007")
    # Long + positive rate → pays
    acc = accrue_funding(
        position=Decimal("10"),
        funding_rate=Decimal("0.001"),
        mark_price=Decimal("0.78"),
    )
    assert acc.cash_delta < 0
    assert acc.truncated_per_contract == Decimal("0.0007")
    # Short + positive rate → receives
    acc2 = accrue_funding(
        position=Decimal("-10"),
        funding_rate=Decimal("0.001"),
        mark_price=Decimal("0.78"),
    )
    assert acc2.cash_delta > 0


def test_funding_mark_non_positive_safe():
    acc = accrue_funding(
        position=Decimal("10"),
        funding_rate=Decimal("0.001"),
        mark_price=Decimal("0"),
    )
    assert acc.cash_delta == 0
    assert acc.skipped_reason and "mark_non_positive" in acc.skipped_reason

    acc_neg = accrue_funding(
        position=Decimal("10"),
        funding_rate=Decimal("0.001"),
        mark_price=Decimal("-0.35"),
    )
    assert acc_neg.cash_delta == 0


def test_sim_account_funding_uses_truncation():
    acct = SimAccount(starting_cash=Decimal("1000"), ticker="KXWTIFUTURE")
    acct.set_mark(Decimal("0.78"))
    from research.types import Fill

    acct.apply_fill(
        Fill(
            ts_ms=1,
            ticker="KXWTIFUTURE",
            side="buy",
            quantity=Decimal("10"),
            price=Decimal("0.78"),
            fee=Decimal("0"),
            notional=Decimal("7.8"),
            reason="test",
        )
    )
    before = acct.cash
    acct.apply_funding(ts_ms=2, funding_rate=Decimal("0.001"), mark_price=Decimal("0.78"))
    # payment = -10 * 0.0007 = -0.007
    assert acct.cash == before - Decimal("0.007")
    assert acct.funding_paid == Decimal("0.007")


def test_hh_mark_zero_liq_buffer():
    pct, ok, detail = liquidation_buffer_pct(
        position=Decimal("10"),
        mark=Decimal("0"),
        liquidation_price=Decimal("-0.1"),
    )
    assert pct is None
    assert not ok
    assert "mark_zero" in detail


def test_hh_negative_mark_im_uses_abs():
    risk = RiskConfig(im_rate=Decimal("0.2"), initial_margin_multiplier=Decimal("1.3"))
    im, basis = estimate_initial_margin(
        contracts=Decimal("10"),
        mark=Decimal("-0.35"),
        risk=risk,
    )
    assert im > 0
    assert "notional" in basis


def test_risk_parameters_from_fixture():
    snap = load_risk_parameters_from_data_dir(FIXTURE, ticker="KXWTIFUTURE")
    assert snap is not None
    assert snap.source == "recorded_jsonl"
    assert snap.initial_margin_multiplier == Decimal("1.3")
    assert snap.queue_entry_margin_ratio_threshold == Decimal("0.91")


def test_validate_research_on_fixture():
    result = run_research_validation(FIXTURE, ticker="KXWTIFUTURE")
    assert result.ok, result.failures
    assert len(result.reports) >= 3
    names = {r.strategy for r in result.reports}
    assert "funding_carry" in names
    assert "flat" in names
    assert "buy_and_hold" in names
    # Engine should report fee/risk sources
    for r in result.reports:
        assert r.fee_source
        assert r.risk_source
        assert r.max_drawdown is not None


def test_paper_guards_forbid_place_and_send():
    assert_paper_module_safe()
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
    broker = PaperBroker(acct, facts)
    with pytest.raises(LiveOrderForbidden):
        broker.place_order(side="buy", quantity=1)
    with pytest.raises(LiveOrderForbidden):
        broker.send({})


def test_install_paper_send_guards_on_client():
    class FakeClient:
        def create_order(self, *a, **k):
            return "sent"

        def cancel_order(self, *a, **k):
            return "cancelled"

    client = FakeClient()
    install_paper_send_guards(client)
    with pytest.raises(LiveOrderForbidden):
        client.create_order({})
    with pytest.raises(LiveOrderForbidden):
        client.cancel_order("x")


def test_cmd_validate_research_cli():
    from research.commands import cmd_validate_research

    code = asyncio.run(
        cmd_validate_research(data_dir=str(FIXTURE), ticker="KXWTIFUTURE")
    )
    assert code == 0


def test_cli_parser_validate_research():
    from cli import build_parser

    parser = build_parser()
    args = parser.parse_args(
        ["validate-research", "--data-dir", str(FIXTURE), "--ticker", "KXWTIFUTURE"]
    )
    assert args.command == "validate-research"
