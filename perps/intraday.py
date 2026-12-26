"""Rules of strategies 4 and 6: gas around the storage report, oil's last half hour.

Frozen in docs/perps/rules/strategy-4-gas-storage.md and strategy-6-oil-intraday.md.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from perps import carry, databento
from perps.reopen import eastern

MOURNING = pd.Timestamp("2025-01-09")
PATIENCE = pd.Timedelta(minutes=5)
WEDNESDAY, THURSDAY = 2, 3
MONDAY, TUESDAY, FRIDAY = 0, 1, 4


def report_weeks(days: pd.DatetimeIndex, first: int, last: int) -> np.ndarray:
    """False in a week with a federal holiday between two weekdays, when EIA may move a report."""
    found = USFederalHolidayCalendar().holidays(days.min() - pd.Timedelta(days=7), days.max() + pd.Timedelta(days=7))
    found = found[(found.dayofweek >= first) & (found.dayofweek <= last)]
    return ~days.to_period("W").isin(found.to_period("W"))


class Quotes:
    """Best bid and offer by contract, and the contract each day trades."""

    def __init__(self, rows: pd.DataFrame, spans: pd.DataFrame, last_day: pd.Series):
        rows = rows.dropna(subset=["bid", "ask"])
        rows = rows[(rows["bid"] > 0) & (rows["ask"] >= rows["bid"])]
        self.by_id = {i: g.set_index("time") for i, g in rows.groupby("id")}
        self.spans, self.last_day = spans, last_day

    @classmethod
    def load(cls, name: str, root: str, end: pd.Timestamp) -> Quotes:
        """Nothing after ``end`` is ever in memory."""
        rows = pd.read_parquet(databento.CLEAN / f"{name}_minutes.parquet", filters=[("time", "<", end)])
        symbology = json.loads((databento.CLEAN / "symbology.json").read_text())
        return cls(rows, *carry.contract_calendar(symbology, root))

    def contract(self, day: pd.Timestamp) -> int:
        """Instrument id of the first contract with ten trading days left."""
        near, _ = carry.pair(day, self.last_day)
        s = self.spans
        return int(s[(s["contract"] == near) & (s["from"] <= day) & (day < s["until"])]["id"].iloc[0])

    def at(self, instrument: int, time: pd.Timestamp) -> tuple[pd.Timestamp, float] | None:
        """First quote from ``time`` on: when, and its middle."""
        rows = self.by_id.get(instrument)
        if rows is None:
            return None
        i = rows.index.searchsorted(time)
        if i == len(rows) or rows.index[i] >= time + PATIENCE:
            return None
        return rows.index[i], (rows["bid"].iloc[i] + rows["ask"].iloc[i]) / 2


def _trade(quotes: Quotes, day, instrument, side, start, until) -> dict | None:
    a, b = quotes.at(instrument, eastern(day, *start)), quotes.at(instrument, eastern(day, *until))
    if a is None or b is None or not side:
        return None
    return {"day": day, "opened": a[0], "closed": b[0], "entry": a[1], "exit": b[1], "side": float(side)}


def _table(rows: list) -> pd.DataFrame:
    return pd.DataFrame([r for r in rows if r], columns=["day", "opened", "closed", "entry", "exit", "side"])


def gas_trades(quotes: Quotes, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Short from 9:00 to 11:00 AM on Thursdays with a normal 10:30 report."""
    days = days[(days.dayofweek == THURSDAY) & (days != MOURNING)]
    days = days[report_weeks(days, TUESDAY, FRIDAY)]
    return _table([_trade(quotes, d, quotes.contract(d), -1, (9, 0), (11, 0)) for d in days])


def oil_trades(quotes: Quotes, days: pd.DatetimeIndex, report: bool) -> pd.DataFrame:
    """The last half hour, 3:30 to 4:00 PM, on the side the earlier half hour took.

    ``days`` are trading days, so the one before is where the overnight part starts.
    """
    before = dict(zip(days[1:], days[:-1], strict=True))
    use = days[1:]
    use = use[report_weeks(use, MONDAY, WEDNESDAY) & ((use.dayofweek == WEDNESDAY) == report)]
    rows = []
    for day in use:
        held = quotes.contract(day)
        start = eastern(day, 10, 30) if report else eastern(before[day], 16)
        first, last = quotes.at(held, start), quotes.at(held, eastern(day, *((11, 0) if report else (10, 0))))
        if first and last:
            rows.append(_trade(quotes, day, held, np.sign(last[1] - first[1]), (15, 30), (16, 0)))
    return _table(rows)
