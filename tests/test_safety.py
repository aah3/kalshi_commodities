"""Phase 4 safety gates — mocked, no network."""

from __future__ import annotations

from decimal import Decimal
import pytest

from margin.safety import (
    SafetyError,
    check_order_caps,
    evaluate_send_gates,
    open_notional_from_orders,
    position_abs_for_ticker,
)


def test_default_is_dry_run():
    d = evaluate_send_gates(send=False)
    assert d.allow_send is False
    assert d.mode == "dry-run"


def test_demo_send_allowed_without_confirm(monkeypatch):
    import margin.safety as safety_mod

    # Patch the config object bound inside margin.safety (survives config reloads).
    monkeypatch.setattr(safety_mod.config, "IS_PRODUCTION", False)
    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: False)
    d = evaluate_send_gates(send=True, confirm_prod=False)
    assert d.allow_send is True
    assert d.mode == "demo-send"


def test_prod_send_requires_confirm_and_env(monkeypatch):
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod.config, "IS_PRODUCTION", True)
    monkeypatch.setattr(safety_mod.config, "ALLOW_PROD_ORDERS", False)
    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: False)

    with pytest.raises(SafetyError, match="confirm-prod"):
        evaluate_send_gates(send=True, confirm_prod=False)

    with pytest.raises(SafetyError, match="KALSHI_ALLOW_PROD_ORDERS"):
        evaluate_send_gates(send=True, confirm_prod=True)

    monkeypatch.setattr(safety_mod.config, "ALLOW_PROD_ORDERS", True)
    d = evaluate_send_gates(send=True, confirm_prod=True)
    assert d.mode == "prod-send"


def test_kill_switch_blocks_new_orders_allows_cancel(monkeypatch):
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod.config, "IS_PRODUCTION", False)
    monkeypatch.setattr(safety_mod, "kill_switch_active", lambda: True)

    with pytest.raises(SafetyError, match="kill-switch"):
        evaluate_send_gates(send=True)
    d = evaluate_send_gates(send=True, allow_when_kill_switch=True)
    assert d.allow_send is True


def test_order_caps_refuse_oversize(monkeypatch):
    import margin.safety as safety_mod

    monkeypatch.setattr(safety_mod.config, "MAX_NOTIONAL_PER_ORDER_USD", 1.0)
    monkeypatch.setattr(safety_mod.config, "MAX_TOTAL_OPEN_NOTIONAL_USD", 3.0)
    monkeypatch.setattr(safety_mod.config, "MAX_POSITION_ABS_CONTRACTS", 3.0)

    with pytest.raises(SafetyError, match="MAX_NOTIONAL_PER_ORDER"):
        check_order_caps(contracts="2", price="0.77")  # 1.54 > 1.00

    check_order_caps(contracts="1", price="0.77")  # ok

    with pytest.raises(SafetyError, match="MAX_TOTAL_OPEN_NOTIONAL"):
        check_order_caps(
            contracts="1",
            price="0.77",
            open_notional="2.50",
        )

    with pytest.raises(SafetyError, match="MAX_POSITION_ABS"):
        check_order_caps(
            contracts="1",
            price="0.50",
            position_abs="3",
        )


def test_open_notional_and_position_helpers():
    orders = [
        {"remaining_count": "2", "price": "0.50"},
        {"remaining_count": "0", "price": "9.99"},
        {"remaining_count": "1", "price": "0.25"},
    ]
    assert open_notional_from_orders(orders) == Decimal("1.25")

    class P:
        def __init__(self, ticker, position):
            self.market_ticker = ticker
            self.position = position

    assert position_abs_for_ticker([P("KXWTIFUTURE", "-2")], "KXWTIFUTURE") == Decimal("2")
    assert position_abs_for_ticker([{"market_ticker": "X", "position": "1"}], "Y") == Decimal("0")
