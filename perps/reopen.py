"""Strategy 5's rule: follow the weekend move on Binance when Kalshi reopens on Sunday."""

from __future__ import annotations

import pandas as pd

from perps import config

SOURCES = {"KXWTIFUTURE": "CLUSDT", "KXBRENTFUTURE": "BZUSDT"}
HOLIDAY_FRIDAYS = {"2026-04-03"}  # Good Friday: oil's last close was Thursday
MINUTE = pd.Timedelta(minutes=1)
HOLD = 60 * MINUTE
LAST_ENTRY = 29 * MINUTE  # after the first allowed minute


def eastern(day: pd.Timestamp, hour: int, minute: int = 0) -> pd.Timestamp:
    local = pd.Timestamp(day.year, day.month, day.day, hour, minute, tz=config.EASTERN)
    return local.tz_convert("UTC")


def sundays(first: str, last: str) -> pd.DatetimeIndex:
    return pd.date_range(first, last, freq="W-SUN")


def weekend_moves(prices: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Move from oil's Friday close to 6 PM ET on Sunday, from candles closed by then."""
    close = prices.set_index("end")["close"]
    rows = []
    for day in days:
        friday = day - pd.Timedelta(days=2)
        if str(friday.date()) in HOLIDAY_FRIDAYS:
            friday -= pd.Timedelta(days=1)
        before, after = eastern(friday, 17), eastern(day, 18)
        rows.append({"sunday": day, "decided": after + MINUTE,
                     "friday_price": close.get(before), "sunday_price": close.get(after)})
    out = pd.DataFrame(rows)
    out["move"] = out["sunday_price"].astype(float) / out["friday_price"].astype(float) - 1
    if out["move"].isna().any():
        raise ValueError("no Binance price at a close or a reopen")
    return out


def first_quote(bars: pd.DataFrame, earliest: pd.Timestamp, latest: pd.Timestamp) -> pd.Timestamp | None:
    """Start of the first candle in the window whose opening quote can be traded."""
    usable = bars["bid_open"].notna() & bars["ask_open"].notna()
    starts = bars.loc[usable & bars["start"].between(earliest, latest), "start"]
    return starts.iloc[0] if len(starts) else None


def targets(ticker: str, bars: pd.DataFrame, moves: pd.DataFrame, side: pd.Series) -> pd.DataFrame:
    """Full size on ``side`` at the first usable quote, flat 60 minutes later."""
    rows = {}
    for decided, sign in zip(moves["decided"], side, strict=True):
        entry = first_quote(bars, decided, decided + LAST_ENTRY)
        if entry is not None and sign:
            rows |= {entry: float(sign), entry + HOLD: 0.0}
    return pd.DataFrame({ticker: rows}, dtype=float).sort_index()
