"""Kill-switch drill. Simulates the halt; does not write the live sentinel."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from margin.safety import SafetyError, evaluate_send_gates, kill_switch_active


def run_kill_switch_drill() -> dict[str, Any]:
    current = kill_switch_active()
    new_exposure_blocked = False
    flatten_allowed = False
    new_reason = None
    flatten_reason = None
    with patch("margin.safety.kill_switch_active", return_value=True):
        try:
            evaluate_send_gates(send=True, confirm_prod=True)
        except SafetyError as exc:
            new_exposure_blocked = "kill-switch" in str(exc).lower()
            new_reason = str(exc)
        try:
            decision = evaluate_send_gates(
                send=True,
                confirm_prod=True,
                allow_when_kill_switch=True,
            )
            flatten_allowed = True
            flatten_reason = decision.mode
        except SafetyError as exc:
            flatten_reason = str(exc)
            flatten_allowed = "kill-switch" not in str(exc).lower()
    passed = new_exposure_blocked and flatten_allowed
    return {
        "passed": passed,
        "current_kill_switch_active": current,
        "simulated_trip": True,
        "new_exposure_blocked": new_exposure_blocked,
        "flatten_or_cancel_allowed": flatten_allowed,
        "new_exposure_reason": new_reason,
        "flatten_reason": flatten_reason,
        "wrote_live_sentinel": False,
        "live_orders": False,
    }
