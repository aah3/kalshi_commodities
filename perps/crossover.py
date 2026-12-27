"""Moving average crossover, with and without RSI. Rule: docs/perps/rules/strategy-crossover.md."""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import carry, load, trend
from perps.backtest import Market

FAST, SLOW = 20, 50  # trading days
RSI_DAYS = 14
MIDDLE, HIGH = 50, 70  # RSI levels; for shorts they are mirrored around 50
RULES = {"M": "Crossover alone", "C": "Crossover, RSI agrees", "L": "Crossover, RSI not stretched",
         "P": "Crossover, RSI pullback"}
ENERGY = list(carry.ROOTS)
METALS = ["KXGOLDPERP", "KXSILVERPERP", "KXPLATINUMPERP", "KXPALLADIUMPERP", "KXCOPPERPERP"]
GROUPS = {"all ten": [*ENERGY, *METALS], "energy": ENERGY, "metals": METALS}
# The copper fund often did not trade for days before this, and its closes were stale or wrong.
FIRST_DAY = {"KXCOPPERPERP": pd.Timestamp("2019-01-01", tz="UTC")}


def rsi(close: pd.Series, days: int = RSI_DAYS) -> pd.Series:
    """Wilder's RSI: the first average is a plain one, later ones are smoothed by 1/days."""
    change = close.diff().to_numpy()
    out = np.full(len(close), np.nan)
    if len(close) <= days:
        return pd.Series(out, close.index)
    gain, loss = np.clip(change, 0, None), np.clip(-change, 0, None)
    up, down = gain[1:days + 1].mean(), loss[1:days + 1].mean()
    for i in range(days, len(close)):
        if i > days:
            up, down = (up * (days - 1) + gain[i]) / days, (down * (days - 1) + loss[i]) / days
        out[i] = 100 * up / (up + down) if up + down else 50.0
    return pd.Series(out, close.index)


def crossed(close: pd.Series, fast: int = FAST, slow: int = SLOW) -> pd.Series:
    """1 after the fast average crossed above the slow one, -1 after below, 0 before the first crossing."""
    gap = close.rolling(fast).mean() - close.rolling(slow).mean()
    gap = gap.where(np.arange(len(close)) >= max(slow, trend.VOL_DAYS))  # a size must be known too
    side = np.sign(gap).replace(0, np.nan).ffill()
    known = side.dropna()
    started = known.ne(known.iloc[0]).cummax() if len(known) else known
    return known.where(started.astype(bool), 0.0).reindex(side.index, fill_value=0.0)


def may_enter(rule: str, side: pd.Series, strength: pd.Series) -> pd.Series:
    """Whether RSI lets a new position open that day. It never closes one."""
    mine = MIDDLE + side * (strength - MIDDLE)  # RSI seen from the side of the trade
    return {"M": pd.Series(True, side.index), "C": mine > MIDDLE, "L": mine < HIGH, "P": mine < MIDDLE}[rule]


def hold(side: pd.Series, enter: pd.Series) -> pd.Series:
    """Open on the first allowed day after a crossing and keep it until the next crossing."""
    leg = side.ne(side.shift()).cumsum()
    return side.where(enter.groupby(leg).cummax(), 0.0)


def position(close: pd.Series, rule: str, fast: int = FAST, slow: int = SLOW, late: int = 0) -> pd.Series:
    """Side after each close. ``late`` waits that many trading days after a crossing before entering."""
    side = crossed(close, fast, slow)
    enter = may_enter(rule, side, rsi(close))
    if late:
        enter &= side.groupby(side.ne(side.shift()).cumsum()).cumcount() >= late
    return hold(side, enter)


def targets(sides: dict[str, pd.Series], days: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Account shares, given only on days a side changes. Risk is split over the markets with enough history."""
    weights, ready = {}, {}
    for t, side in sides.items():
        vol = trend.yearly_vol(days[t].set_index("end")["close"], trend.VOL_DAYS)
        ready[t] = vol.notna()
        weights[t] = (side * trend.RISK / vol).where(side.ne(side.shift(fill_value=0.0)))
    table = pd.DataFrame(weights).sort_index()
    count = pd.DataFrame(ready).reindex(table.index).ffill().fillna(False).astype(bool).sum(axis=1)
    return table.div(count, axis=0).dropna(how="all")


class Prices:
    """Markets of one group with nothing from ``end`` on."""

    def __init__(self, markets: list[str], end: pd.Timestamp):
        self.curves = {t: carry.until(carry.curve(t), end) for t in markets if t in carry.ROOTS}
        self.days = {}
        for t in markets:
            d = self.curves[t].days if t in self.curves else trend.fund_days(t)
            keep = (d["end"] < end) & (d["end"] >= FIRST_DAY.get(t, d["end"].iloc[0]))
            self.days[t] = d[keep].reset_index(drop=True)

    def close(self, ticker: str) -> pd.Series:
        return self.days[ticker].set_index("end")["close"]

    def market(self, ticker: str, side: pd.Series, funding: str = "zero") -> Market:
        if ticker not in self.curves:
            return trend.market_for(ticker, self.days[ticker], funding)
        out = carry.market(ticker, self.curves[ticker], side)
        if funding == "stressed":
            out.funding = pd.DataFrame({"time": self.days[ticker]["end"], "rate": load.stress_rate(ticker), "against": True})
        return out
