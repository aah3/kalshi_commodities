"""Session and kill-switch policy for the production runner (no order sends)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from research.strategies.overlays import minutes_to_friday_close, session_open_at_ms
from recording.session import is_energy_session_open

_ZERO = Decimal("0")

SessionAction = Literal["trade", "flatten", "idle"]


def session_action(
    ts_ms: int | None = None,
    *,
    flatten_minutes_before_close: float = 30.0,
) -> SessionAction:
    """
    Sunday 18:00 ET – Friday 17:00 ET: trade.
    Friday within ``flatten_minutes_before_close`` of 17:00 ET: flatten.
    Otherwise (weekend, Friday after close, Sunday before 18:00): idle.
    """
    if ts_ms is None:
        now = datetime.now(timezone.utc)
        ts_ms = int(now.timestamp() * 1000)
        open_now = is_energy_session_open(now)
    else:
        open_now = session_open_at_ms(ts_ms)

    if not open_now:
        return "idle"
    mins = minutes_to_friday_close(ts_ms)
    if mins is not None and 0 <= mins <= flatten_minutes_before_close:
        return "flatten"
    return "trade"


def increases_exposure(current: Decimal, target: Decimal) -> bool:
    """True when target opens, flips, or grows absolute position."""
    if target == current:
        return False
    if current == _ZERO:
        return target != _ZERO
    if (current > 0 and target < 0) or (current < 0 and target > 0):
        return True
    return abs(target) > abs(current)


def paper_intent_permitted(
    *,
    kill_switch: bool,
    positions: dict[str, Decimal],
    targets: dict[str, Decimal],
) -> tuple[bool, str]:
    """
    Kill-switch blocks new paper exposure. Flatten / reduce stays allowed.
    """
    if not kill_switch:
        return True, "ok"
    for ticker, target in targets.items():
        current = positions.get(ticker, _ZERO)
        if increases_exposure(current, target):
            return False, f"kill-switch blocks new exposure on {ticker} ({current} → {target})"
    return True, "kill-switch: reduce/flatten only"
