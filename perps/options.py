"""Selling straddles and iron condors at quoted prices. Rule: docs/perps/rules/strategy-vol-selling.md.

A ``chain`` is one market at one moment: a row per option with expiry, right (C or P), strike,
bid and ask. Prices are dollars per share of the ETF.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.special import ndtr

FEE = 0.68 / 100  # dollars a share, for each leg each way
WEEKS_OPEN = 4.35
DAYS_TO_EXPIRY, SHORTEST, LONGEST = 30, 16, 44
SOLD_DELTA, BOUGHT_DELTA = 0.20, 0.05
OUT_OF_LINE, PENALTY = 0.02, 0.001


def parse(symbols: pd.Series) -> pd.DataFrame:
    """OSI names, such as 'USO   200605C00026000'."""
    s = symbols.astype(str)
    return pd.DataFrame({"root": s.str[:6].str.strip(), "expiry": pd.to_datetime(s.str[6:12], format="%y%m%d"),
                         "right": s.str[12], "strike": s.str[13:].astype(float) / 1000}, index=symbols.index)


def expiry_for(day: pd.Timestamp, listed: np.ndarray, calendar: pd.DatetimeIndex) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """The expiry to sell and the day to close it. Older monthly options are dated the Saturday after."""
    best = None
    for e in sorted(pd.DatetimeIndex(listed)):
        left = (e - day).days
        spot = calendar.searchsorted(e, "right") - 1
        if SHORTEST <= left <= LONGEST and spot >= 0 and (e - calendar[spot]).days <= 1:
            miss = abs(left - DAYS_TO_EXPIRY)
            if best is None or miss <= best[0]:
                best = (miss, e, calendar[spot])
    return None if best is None else best[1:]


def table(chain: pd.DataFrame, expiry: pd.Timestamp) -> pd.DataFrame:
    """One row per strike, with the quotes of both sides."""
    rows = chain[chain["expiry"] == expiry]
    rows = rows.drop_duplicates(["strike", "right"], keep="last").set_index(["strike", "right"])
    return rows[["bid", "ask"]].unstack().sort_index()


def forward(t: pd.DataFrame) -> float:
    """From the strike where call and put cost most nearly the same."""
    if not {("bid", "C"), ("bid", "P"), ("ask", "C"), ("ask", "P")} <= set(t.columns):
        return np.nan
    good = t[(t["bid"] > 0).all(axis=1) & t["ask"].notna().all(axis=1)]
    if good.empty:
        return np.nan
    gap = (good[("bid", "C")] + good[("ask", "C")] - good[("bid", "P")] - good[("ask", "P")]) / 2
    k = gap.abs().idxmin()
    return float(k + gap[k])


def black(f: float, k: np.ndarray, sd: np.ndarray, call: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Price and delta with total volatility ``sd`` to expiry and no interest."""
    d1 = np.log(f / k) / sd + sd / 2
    price = f * ndtr(d1) - k * ndtr(d1 - sd)
    return np.where(call, price, price - f + k), np.where(call, ndtr(d1), ndtr(d1) - 1)


def implied(f, k, price, call) -> np.ndarray:
    """Total volatility to expiry that explains each price, by halving."""
    f, k, price, call = np.broadcast_arrays(f, k, price, call)
    low, high = np.full(k.shape, 1e-4), np.full(k.shape, 3.0)
    for _ in range(50):
        mid = (low + high) / 2
        dear = black(f, k, mid, call)[0] > price
        low, high = np.where(dear, low, mid), np.where(dear, mid, high)
    return (low + high) / 2


def deltas(f: float, k: np.ndarray, price: np.ndarray, call: np.ndarray) -> np.ndarray:
    return black(f, k, implied(f, k, price, call), call)[1]


@dataclass
class Sale:
    """One package. Legs are (right, strike, side); side is -1 sold, +1 bought."""

    market: str
    day: pd.Timestamp
    expiry: pd.Timestamp
    close: pd.Timestamp
    legs: list[tuple[str, float, int]]
    spot: float
    mid: float  # credit at mid prices, before costs
    credit: float  # after crossing the spread


def choose(kind: str, t: pd.DataFrame, f: float) -> list[tuple[str, float, int]] | None:
    if kind == "straddle":
        k = float(t.index[np.argmin(np.abs(t.index.to_numpy() - f))])
        return [("C", k, -1), ("P", k, -1)]
    legs = []
    for right in "CP":
        out = t.index > f if right == "C" else t.index < f
        side = t[out & (t[("bid", right)] > 0) & t[("ask", right)].notna()]
        if len(side) < 2:
            return None
        k = side.index.to_numpy(dtype=float)
        mid = ((side[("bid", right)] + side[("ask", right)]) / 2).to_numpy()
        d = np.abs(deltas(f, k, mid, np.full(len(k), right == "C")))
        sold = k[np.argmin(np.abs(d - SOLD_DELTA))]
        beyond = k > sold if right == "C" else k < sold
        if not beyond.any():
            return None
        wing = k[beyond][np.argmin(np.abs(d[beyond] - BOUGHT_DELTA))]
        legs += [(right, float(sold), -1), (right, float(wing), 1)]
    return legs


def sell(kind: str, market: str, day: pd.Timestamp, chain: pd.DataFrame, calendar: pd.DatetimeIndex) -> Sale | str:
    """The package sold on ``day``, or why there was none."""
    found = expiry_for(day, chain["expiry"].unique(), calendar)
    if found is None:
        return "no expiry"
    t = table(chain, found[0])
    f = forward(t)
    legs = choose(kind, t, f) if f == f else None
    if legs is None:
        return "no strikes"
    mid = credit = 0.0
    for right, k, side in legs:
        bid, ask = t.at[k, ("bid", right)], t.at[k, ("ask", right)]
        if not (bid > 0 and ask >= bid) or (side < 0 and bid < ask / 2):
            return "bad quote"
        mid -= side * (bid + ask) / 2
        credit -= side * (bid if side < 0 else ask)
    return Sale(market, day, *found, legs, f, mid, credit)


def worth(right: str, strike: float, spot: float) -> float:
    return max(spot - strike, 0.0) if right == "C" else max(strike - spot, 0.0)


def value(sale: Sale, t: pd.DataFrame, spot: float, closing: bool) -> tuple[float, float, int]:
    """Cost to buy the package back: at mid prices, after crossing the spread, and quotes replaced."""
    mid = paid = 0.0
    replaced = 0
    for right, k, side in sale.legs:
        real = worth(right, k, spot)
        has = k in t.index and ("bid", right) in t.columns
        bid = t.at[k, ("bid", right)] if has else np.nan
        ask = t.at[k, ("ask", right)] if has else np.nan
        bid = bid if bid > 0 else 0.0
        if closing and real == 0 and bid == 0:
            continue  # expires at zero
        if not ask > 0 or ask < bid or (closing and ask > real + OUT_OF_LINE * spot):
            replaced += 1
            bid, ask = max(real - PENALTY * spot, 0.0), real + PENALTY * spot
        mid -= side * (bid + ask) / 2
        paid -= side * (ask if side < 0 else bid)
    return mid, paid, replaced
