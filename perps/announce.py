"""Gold around Fed and inflation news. The rules are frozen in docs/perps/rules/strategy-announcements.md."""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import config

GOLD = "KXGOLDPERP"
RULES = {"F": "Before the Fed", "D": "Day of the news"}
CALENDAR = config.REPORT_DIR / "announcements.csv"
CLOSE = 16  # 4 PM ET, the gold fund's close
DAY_END = pd.Timedelta(hours=21)  # UTC label for a fund day, as in perps/trend.py
STEP = pd.Timedelta(minutes=5)


def eastern(day: pd.Timestamp, hour: int, minute: int = 0) -> pd.Timestamp:
    return pd.Timestamp(day.year, day.month, day.day, hour, minute, tz=config.EASTERN).tz_convert("UTC")


def calendar(status: str = "scheduled") -> pd.DataFrame:
    """Announcement days known in advance. Unscheduled and cancelled ones are listed but not traded."""
    table = pd.read_csv(CALENDAR, parse_dates=["date"])
    return table[table["status"] == status].sort_values("date").reset_index(drop=True)


def fed_window(day: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    """2 PM ET the day before to 1:55 PM on the day, five minutes before the statement."""
    return eastern(day - pd.Timedelta(days=1), 14), eastern(day, 13, 55)


def fed_targets(days) -> pd.DataFrame:
    rows = {t: w for day in days for t, w in zip(fed_window(day), (1.0, 0.0), strict=True)}
    return pd.DataFrame({GOLD: rows}, dtype=float).sort_index()


def close_to_close(fund: pd.DataFrame) -> pd.DataFrame:
    """Fund days that run from one 4 PM close to the next, so a trade at the close can be made."""
    days = fund[["date", "high", "low", "close"]].copy()
    days["open"] = days["close"].shift(1)
    days["before"] = days["date"].shift(1)
    days = days.iloc[1:].reset_index(drop=True)
    days["low"], days["high"] = days[["low", "open"]].min(axis=1), days[["high", "open"]].max(axis=1)
    days["end"] = days["date"].dt.tz_localize("UTC") + DAY_END
    days["start"] = days["end"] - pd.Timedelta(days=1)
    return days


def news_days(days: pd.DataFrame, events) -> np.ndarray:
    """Which fund days hold a release. One on a market holiday belongs to the next fund day."""
    spot = days["date"].searchsorted(pd.DatetimeIndex(events), side="left")
    spot = spot[(spot < len(days)) & (pd.DatetimeIndex(events) > days["before"].iloc[0])]
    out = np.zeros(len(days), dtype=bool)
    out[spot] = True
    return out


def day_targets(starts: pd.Series, held: np.ndarray) -> pd.DataFrame:
    """Long on the marked days, flat otherwise. An unchanged side means no order."""
    side = pd.Series(held.astype(float), index=pd.DatetimeIndex(starts))
    changed = side[side.ne(side.shift(fill_value=0.0))]
    return changed.to_frame(GOLD)
