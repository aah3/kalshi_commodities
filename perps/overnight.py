"""Gold held overnight or in the day. The rules are frozen in docs/perps/rules/strategy-overnight.md.

Each trading day is two candles, night then day. Their clock times are made up so that both
have the same length: night 05:00 to 13:00 UTC, day 13:00 to 21:00 UTC. A night starts at the
close of the trading day before, so it can cover a weekend.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import config, load
from perps.backtest import Market, bars_from_prices

GOLD = "KXGOLDPERP"
RULES = {"N": "Overnight only", "B": "Long overnight, short in the day"}
SIDES = {"N": (1.0, 0.0), "B": (1.0, -1.0)}  # (night, day)
NIGHT, HALF = pd.Timedelta(hours=5), pd.Timedelta(hours=8)
OPEN_ET, CLOSE_ET = pd.Timedelta(hours=9.5), pd.Timedelta(hours=16)


def halves(fund: pd.DataFrame, bill: pd.DataFrame | None = None) -> pd.DataFrame:
    """Night and day growth for each trading date. ``bill`` takes interest off the night."""
    fund = fund.set_index("date")
    before = fund["close"].shift(1)
    out = pd.DataFrame({"night": fund["open"] / before, "day": fund["close"] / fund["open"],
                        "low": fund["low"] / fund["open"], "high": fund["high"] / fund["open"],
                        "days": fund.index.to_series().diff().dt.days})
    if bill is not None:
        rate = bill.set_index("date")["close"] / 100
        # The rate known the day before.
        known = rate.reindex(rate.index.union(fund.index)).ffill().shift(1).reindex(fund.index)
        out["night"] -= known.fillna(0) * out["days"] / 365
    return out.iloc[1:]


def candles(half: pd.DataFrame) -> pd.DataFrame:
    """Two candles a date, compounded from 1."""
    dates = half.index.tz_localize("UTC")
    opening = np.r_[1.0, (half["night"] * half["day"]).cumprod().to_numpy()[:-1]]
    middle = opening * half["night"].to_numpy()
    night = pd.DataFrame({"start": dates + NIGHT, "open": opening, "close": middle})
    night["low"], night["high"] = np.minimum(opening, middle), np.maximum(opening, middle)
    day = pd.DataFrame({"start": dates + NIGHT + HALF, "open": middle, "close": middle * half["day"].to_numpy(),
                        "low": middle * half["low"].to_numpy(), "high": middle * half["high"].to_numpy()})
    # A flat candle first: the backtest needs a price before it can size an order.
    flat = pd.DataFrame({"start": dates[:1] + NIGHT - HALF, "open": 1.0, "close": 1.0, "low": 1.0, "high": 1.0})
    out = pd.concat([flat, night, day]).sort_values("start", ignore_index=True)
    out.insert(1, "end", out["start"] + HALF)
    return out


def payments_against(half: pd.DataFrame, rate: float) -> pd.DataFrame:
    """Stress case: 10:00 AM ET falls in the day of a trading date and in the night otherwise."""
    times = []
    for date, days in zip(half.index.tz_localize("UTC"), half["days"].astype(int), strict=True):
        times += [date + NIGHT + pd.Timedelta(minutes=n) for n in range(1, days)]
        times.append(date + NIGHT + HALF + pd.Timedelta(minutes=30))
    return pd.DataFrame({"time": times, "rate": rate, "against": True})


def market(half: pd.DataFrame, stressed: bool = False) -> Market:
    paid = payments_against(half, load.stress_rate(GOLD)) if stressed else None
    return Market(bars_from_prices(candles(half), load.assumed_spread_bp(GOLD)),
                  config.TAKER_FEE_BP["metals"], load.maintenance(GOLD), paid)


def targets(rule: str, dates: pd.DatetimeIndex, flips: np.ndarray | None = None) -> pd.DataFrame:
    """The two orders of each date. ``flips`` turns whole dates round."""
    night, day = SIDES[rule]
    flips = np.ones(len(dates)) if flips is None else flips
    start = dates.tz_localize("UTC") + NIGHT
    table = pd.concat([pd.Series(night * flips, start), pd.Series(day * flips, start + HALF)]).sort_index()
    return table.to_frame(GOLD)


def gains_bp(rule: str, half: pd.DataFrame) -> pd.Series:
    """Price gain of each date before costs, in bp of the position."""
    night, day = SIDES[rule]
    return (night * (half["night"] - 1) + day * (half["day"] - 1)) * 1e4


def cost_bp(rule: str) -> float:
    """Trading cost of each date, in bp of the position: a side for every unit traded."""
    night, day = SIDES[rule]
    a_side = config.TAKER_FEE_BP["metals"] + load.assumed_spread_bp(GOLD) / 2
    return 2 * abs(night - day) * a_side


def clock_targets(rule: str, dates: pd.DatetimeIndex) -> pd.DataFrame:
    """The same orders at real times, for Kalshi's minutes. From the first close to the last open."""
    night, day = SIDES[rule]
    close = pd.Series(night, (dates[:-1] + CLOSE_ET).tz_localize(config.EASTERN))
    open_ = pd.Series(day, (dates[1:] + OPEN_ET).tz_localize(config.EASTERN))
    open_.iloc[-1] = 0.0
    table = pd.concat([close, open_]).sort_index()
    table.index = table.index.tz_convert("UTC")
    return table.to_frame(GOLD)
