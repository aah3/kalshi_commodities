"""Energy live gates. Existing Kalshi caps stay in force. Research still blocks size."""

from __future__ import annotations

from typing import Any

import config
from margin.safety import SafetyError, evaluate_send_gates, kill_switch_active
from research.live_gates import missing_live_gates

# Written Phase 2 and Phase 3 results. Do not flip these without a new study.
PHASE2_CLEARED = False
PHASE3_CALIBRATION_OK = False
PHASE3_PROCESS_STABLE = True


def research_allows_live() -> bool:
    return PHASE2_CLEARED and PHASE3_CALIBRATION_OK


def research_block_reasons() -> list[str]:
    reasons: list[str] = []
    if not PHASE2_CLEARED:
        reasons.append("phase2_stay_in_research")
    if not PHASE3_CALIBRATION_OK:
        reasons.append("phase3_calibration_weak")
    return reasons


def cap_limits() -> dict[str, str]:
    return {
        "max_notional_per_order_usd": str(config.MAX_NOTIONAL_PER_ORDER_USD),
        "max_total_open_notional_usd": str(config.MAX_TOTAL_OPEN_NOTIONAL_USD),
        "max_position_abs_contracts": str(config.MAX_POSITION_ABS_CONTRACTS),
    }


def evaluate_energy_live_gates(
    *,
    mode: str = "paper",
    confirm_prod: bool = False,
    send: bool = False,
) -> dict[str, Any]:
    """
    Decide whether an energy live send may proceed.

    Default is paper / dry-run. Live still needs --mode live, --confirm-prod,
    KALSHI_ALLOW_PROD_ORDERS=1, kill-switch clear, and a passed research gate.
    """
    requested_live = mode == "live" or send
    missing = missing_live_gates(mode=mode, confirm_prod=confirm_prod) if requested_live else []
    research = research_block_reasons()
    kill = kill_switch_active()
    send_mode = "dry-run"
    send_error = None
    if send:
        try:
            decision = evaluate_send_gates(send=True, confirm_prod=confirm_prod)
            send_mode = decision.mode
        except SafetyError as exc:
            send_error = str(exc)
    allow_live = (
        requested_live
        and mode == "live"
        and send
        and confirm_prod
        and not missing
        and not research
        and not kill
        and send_error is None
        and research_allows_live()
    )
    reasons: list[str] = []
    if not requested_live:
        reasons.append("default_dry_run")
    reasons.extend(research)
    if kill:
        reasons.append("kill_switch_active")
    if missing:
        reasons.extend(f"missing:{item}" for item in missing)
    if send_error:
        reasons.append(send_error)
    return {
        "allow_live": allow_live,
        "live_orders": False,
        "mode": "dry-run" if not allow_live else send_mode,
        "requested_mode": mode,
        "send": send,
        "confirm_prod": confirm_prod,
        "kill_switch_active": kill,
        "research_allows_live": research_allows_live(),
        "missing": missing,
        "reasons": reasons,
        "caps": cap_limits(),
        "phase3_process_stable": PHASE3_PROCESS_STABLE,
    }
