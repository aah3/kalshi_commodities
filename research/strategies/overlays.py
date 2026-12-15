"""Risk overlays applied on top of strategy intents (Friday flatten, etc.)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from recording.session import is_energy_session_open, to_et
from research.strategies.base import StrategyContext
from research.types import StrategyIntent

_ZERO = Decimal("0")


def minutes_to_friday_close(ts_ms: int) -> float | None:
    """Minutes until Friday 17:00 ET; None if not Friday before close."""
    dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
    et = to_et(dt)
    if et.weekday() != 4:
        return None
    close = et.replace(hour=17, minute=0, second=0, microsecond=0)
    delta = (close - et).total_seconds() / 60.0
    return delta


def apply_friday_flatten(
    intent: StrategyIntent | None,
    ctx: StrategyContext,
    *,
    flatten_minutes_before_close: float = 30.0,
    enabled: bool = True,
) -> StrategyIntent | None:
    """
    Force flat before Friday 5pm ET session close (strategy doc §4.1 / §1.4).

    Also forces flat when the energy session is closed (weekend gap).
    """
    if not enabled:
        return intent

    if not ctx.session_open:
        if ctx.position != _ZERO or (intent and intent.target_position != _ZERO):
            return StrategyIntent(
                target_position=_ZERO,
                reason="session_closed_flatten",
                reduce_only=True,
            )
        return intent

    mins = minutes_to_friday_close(ctx.ts_ms)
    if mins is not None and 0 <= mins <= flatten_minutes_before_close:
        return StrategyIntent(
            target_position=_ZERO,
            reason=f"friday_flatten ({mins:.1f}m to close)",
            reduce_only=True,
        )
    return intent


def session_open_at_ms(ts_ms: int) -> bool:
    dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
    return is_energy_session_open(dt)
