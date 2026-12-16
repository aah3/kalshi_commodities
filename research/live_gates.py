"""
Extra gates for ``cli.py run --mode live``.

Live is disabled unless every gate is present. ``--send`` on the one-shot
place CLI is not this runner and is not sufficient here.

This module does **not** import ``margin.trading``.
"""

from __future__ import annotations

import config
from margin.safety import SafetyDecision, SafetyError, evaluate_send_gates


class LiveGateError(RuntimeError):
    """Raised when live mode is requested without every required gate."""


def missing_live_gates(*, mode: str, confirm_prod: bool) -> list[str]:
    missing: list[str] = []
    if mode != "live":
        missing.append("--mode live")
    if not confirm_prod:
        missing.append("--confirm-prod")
    if not config.ALLOW_PROD_ORDERS:
        missing.append("KALSHI_ALLOW_PROD_ORDERS=1")
    return missing


def require_live_runner_gates(*, mode: str, confirm_prod: bool) -> SafetyDecision:
    """
    Refuse live sends unless mode=live, --confirm-prod, and the env allow flag.

    Then apply Phase 4 ``evaluate_send_gates`` (kill-switch, production confirm).
    Notional caps are enforced later inside ``place_limit_order``.
    """
    missing = missing_live_gates(mode=mode, confirm_prod=confirm_prod)
    if missing:
        raise LiveGateError(
            "live mode is disabled by default. Refused; missing: "
            + ", ".join(missing)
            + ". Passing --send on `place` is not enough for `run --mode live`."
        )
    try:
        return evaluate_send_gates(send=True, confirm_prod=True)
    except SafetyError:
        raise
