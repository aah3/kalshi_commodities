"""Energy margin session calendar (America/New_York)."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

# Product fact: Sunday 6:00 p.m. ET through Friday 5:00 p.m. ET.
_SESSION_OPEN_WEEKDAY = 6  # Sunday
_SESSION_OPEN_HOUR = 18
_SESSION_CLOSE_WEEKDAY = 4  # Friday
_SESSION_CLOSE_HOUR = 17


def to_et(when: datetime | None = None) -> datetime:
    dt = when or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ET)


def is_energy_session_open(when: datetime | None = None) -> bool:
    """
    True when the energy complex is in the weekly trading session.

    Open: Sunday 18:00:00 ET inclusive.
    Closed: Friday 17:00:00 ET inclusive (market-closed, not an error).
    Saturday always closed; Sunday before 18:00 closed.
    """
    et = to_et(when)
    wd = et.weekday()
    tod = (et.hour, et.minute, et.second, et.microsecond)

    if wd == _SESSION_CLOSE_WEEKDAY:
        # Friday: open strictly before 17:00:00.
        return tod < (_SESSION_CLOSE_HOUR, 0, 0, 0)
    if wd == 5:
        return False
    if wd == _SESSION_OPEN_WEEKDAY:
        return tod >= (_SESSION_OPEN_HOUR, 0, 0, 0)
    # Monday–Thursday
    return True


def session_status(when: datetime | None = None) -> dict[str, object]:
    et = to_et(when)
    return {
        "is_open": is_energy_session_open(et),
        "et": et.isoformat(),
        "weekday": et.strftime("%A"),
        "rule": "Sun 18:00 ET – Fri 17:00 ET",
    }
