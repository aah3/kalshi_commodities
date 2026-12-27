"""Hedged funding on energy: short the perp, hold the two futures months its index blends.

The frozen rule is docs/perps/rules/strategy-energy-hedge.md.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import carry, config, hedged, load
from perps.backtest import FILL_COLUMNS, PAYMENT_COLUMNS, Result

TARGET_DAYS = 30
COLLATERAL = 0.5  # of the short, on Kalshi; the same again sits with the futures broker
SHORT_DAYS = pd.DatetimeIndex(["2026-11-26", "2026-11-27", "2026-12-24", "2026-12-25"])  # settle early or not at all


@dataclass(frozen=True)
class Terms:
    size: float  # units in one futures contract
    fee: float  # dollars a contract a side: exchange, regulator and broker
    spread: float  # assumed bid-ask gap, in price
    last_days: dict[int, str]  # last trading day, by contract number in perps.carry


TERMS = {
    "KXWTIFUTURE": Terms(100, 0.87, 0.02, {196: "2026-10-20", 197: "2026-11-20", 198: "2026-12-21",
                                         199: "2027-01-20", 200: "2027-02-22"}),
    "KXBRENTFUTURE": Terms(1000, 2.37, 0.03, {197: "2026-10-30", 198: "2026-11-30", 199: "2026-12-30",
                                            200: "2027-01-29", 201: "2027-02-26"}),
    "KXHHGASFUTURE": Terms(1000, 0.97, 0.002, {196: "2026-10-28", 197: "2026-11-25", 198: "2026-12-29",
                                             199: "2027-01-27", 200: "2027-02-24"}),
}


def blend(day: pd.Timestamp, last_days: pd.Series) -> dict[int, float]:
    """Share of each contract in the one-month index on ``day``.

    A contract is dropped two trading days before its last one. The small contracts stop
    trading a day before the full-size ones, and quotes on a last day are not usable.
    """
    target = day + pd.Timedelta(days=TARGET_DAYS)
    far = last_days[last_days >= target].index[0]
    before = last_days[last_days < target]
    if before.empty or np.busday_count(day.date(), before.iloc[-1].date()) <= 2:
        return {int(far): 1.0}
    near = before.index[-1]
    w = (last_days[far] - target) / (last_days[far] - last_days[near])
    return {int(near): float(w), int(far): float(1 - w)}


@dataclass
class Data:
    ticker: str
    quotes: pd.DataFrame  # by 14:30 ET time: perp bid and ask, per unit
    futures: pd.DataFrame  # mid of each contract at the same times
    half: pd.DataFrame  # half the futures bid-ask gap, in price
    weights: pd.DataFrame  # index shares
    funding: pd.DataFrame
    contract: float = 1.0  # units in one Kalshi contract

    @property
    def mid(self) -> pd.Series:
        return self.quotes.mean(axis=1)

    @property
    def slide(self) -> pd.Series:
        """What a short gains a calendar day as the index moves along the curve, in bp."""
        last = pd.to_datetime(pd.Series(TERMS[self.ticker].last_days))
        out = {}
        for time, w in self.weights.iterrows():
            held = w[w > 0].index
            near = held[0]
            far = held[1] if len(held) > 1 else near + 1
            if len(held) == 1:  # a whole contract: the next day starts selling it for the one after
                far = near + 1
            a, b = self.futures.at[time, near], self.futures.at[time, far]
            out[time] = (a - b) / (last[far] - last[near]).days / (self.futures.loc[time] * w).sum() * 1e4
        return pd.Series(out)


def at_half_past(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    clock = days + pd.Timedelta(hours=14, minutes=30)
    return pd.DatetimeIndex(clock).tz_localize(config.EASTERN).tz_convert("UTC")


def load_data(ticker: str, futures_quotes: pd.DataFrame | None = None) -> Data:
    """Perp quotes at 14:30 ET beside settlements, or beside futures quotes of the same minute.

    futures_quotes: time, contract, bid, ask at 14:30 ET.
    """
    terms, folder = TERMS[ticker], load.CLEAN / "databento"
    spans, _ = carry.contract_calendar(json.loads((folder / "symbology.json").read_text()), carry.ROOTS[ticker])
    settle = carry.by_contract(pd.read_parquet(folder / "settlements.parquet"), spans, "price")
    bars = load.kalshi_bars(ticker, 1).set_index("start")[["bid_open", "ask_open"]]
    first = bars.index[0].tz_convert(config.EASTERN).tz_localize(None).normalize()
    settle = settle.loc[(settle.index > first) & ~settle.index.isin(SHORT_DAYS), list(terms.last_days)]
    settle.index = at_half_past(settle.index)
    contract = float(pd.read_parquet(load.CLEAN / "instruments.parquet").set_index("ticker").at[ticker, "contract_size"])
    quotes = (bars / contract).reindex(settle.index).dropna()
    futures = settle.loc[quotes.index]
    half = pd.DataFrame(terms.spread / 2, index=futures.index, columns=futures.columns)
    if futures_quotes is not None:
        wide = futures_quotes.pivot(index="time", columns="contract", values=["bid", "ask"])
        bid, ask = (wide[s].reindex(index=quotes.index, columns=settle.columns) for s in ("bid", "ask"))
        futures, half = (bid + ask) / 2, (ask - bid) / 2
    last = pd.to_datetime(pd.Series(terms.last_days))
    rows = [blend(t.tz_convert(config.EASTERN).tz_localize(None).normalize(), last) for t in quotes.index]
    weights = pd.DataFrame(rows, index=quotes.index).reindex(columns=settle.columns).fillna(0.0)
    if futures.where(weights > 0, 0.0).isna().any().any():
        raise ValueError(f"{ticker}: a held contract has no price")
    return Data(ticker, quotes, futures, half, weights, load.kalshi_funding(ticker), contract)


def futures_cost_bp(ticker: str, price: float) -> float:
    """One side, fee and half the assumed spread."""
    t = TERMS[ticker]
    return (t.fee / t.size + t.spread / 2) / price * 1e4


def hurdle_bp(ticker: str, price: float) -> float:
    """In and out of both legs."""
    return (2 * config.TAKER_FEE_BP["energy"] + load.assumed_spread_bp(ticker) + 2 * futures_cost_bp(ticker, price))


def expected_bp(d: Data) -> pd.Series:
    """Rule B's signal: slide plus funding a day, averaged over the 14 days up to each time."""
    times = d.quotes.index
    times = times[times >= d.funding["time"].iloc[0] + hedged.LOOKBACK]
    slide = d.slide
    average = pd.Series({t: slide[(slide.index > t - hedged.LOOKBACK) & (slide.index <= t)].mean() for t in times},
                        dtype=float)
    return average + hedged.average_daily_funding(d.funding, times)


def always(price: pd.Series) -> pd.Series:
    """Rule A: in from the first day, sizes set again after each 10% move."""
    out, since = pd.Series(np.nan, index=price.index), price.iloc[0]
    out.iloc[0] = 1.0
    for time, now in price.iloc[1:].items():
        if abs(now / since - 1) >= hedged.RESET_MOVE:
            out[time], since = 1.0, now
    return out


def simulate(d: Data, actions: pd.Series, side: int = -1, cost: float = 1.0, capital: float = 10_000.0,
             whole: bool = False) -> Result:
    """Follow ``actions``: 1 = set both legs to the whole account, 0 = close, NaN = only follow the index.

    side is the perp's. Everything is closed on the last day. whole: only whole futures
    contracts, with the perp cut to match, so just the mix of months is rough.
    """
    terms, fee_bp = TERMS[d.ticker], config.TAKER_FEE_BP["energy"]
    times = d.quotes.index[d.quotes.index >= actions.index[0]]
    cash, perp, held = capital, 0.0, pd.Series(0.0, index=d.futures.columns)
    fills, payments, curve, price_moves = [], [], [capital], 0.0
    before = None
    paid_at = d.funding.set_index("time")
    for i, time in enumerate(times):
        mid, prices, half = d.mid[time], d.futures.loc[time], d.half.loc[time]
        if before is not None:
            for when, f in paid_at.loc[(paid_at.index > before) & (paid_at.index <= time)].iterrows():
                each = float(np.floor(abs(f["rate"]) * f["mark"] / load.KALSHI_TICK + 1e-9) * load.KALSHI_TICK)
                paid = perp / d.contract * np.sign(f["rate"]) * each
                if paid:
                    cash -= paid
                    payments.append((when, d.ticker, paid))
            moved = perp * (mid - d.mid[before]) + (held * (prices - d.futures.loc[before])).where(held != 0, 0.0).sum()
            price_moves += moved
            cash += moved
        act = actions.get(time, np.nan)
        want = perp
        if i == len(times) - 1 or act == 0:
            want = 0.0
        elif act == 1:
            want = side * cash / mid
            if whole:
                want = side * terms.size * np.floor(cash / mid / terms.size)
        want_futures = -want * d.weights.loc[time]
        if whole:
            near = d.weights.columns[d.weights.loc[time] > 0][0]
            want_futures = (want_futures / terms.size).round() * terms.size
            rest = -want - want_futures.drop(near).sum()
            want_futures[near] = rest
        if want != perp:
            size, spread = abs(want - perp), (d.quotes.at[time, "ask_open"] - d.quotes.at[time, "bid_open"]) / 2
            fee, gap = size * mid * fee_bp / 1e4 * cost, size * spread * cost
            cash -= fee + gap
            fills.append((time, d.ticker, want - perp, mid, mid + np.sign(want - perp) * spread, fee, gap, 0.0, "target"))
        for name in held.index[(want_futures - held).abs() > 1e-12]:
            size, sign = abs(want_futures[name] - held[name]), np.sign(want_futures[name] - held[name])
            fee, gap = size * terms.fee / terms.size * cost, size * half[name] * cost
            cash -= fee + gap
            fills.append((time, f"{carry.ROOTS[d.ticker]}{name}", sign * size, prices[name],
                          prices[name] + sign * half[name], fee, gap, 0.0, "target"))
        perp, held, before = want, want_futures, time
        curve.append(cash)
    index = pd.DatetimeIndex([times[0] - pd.Timedelta(minutes=1), *times], name="time")
    return Result(pd.Series(curve, index=index), pd.DataFrame(fills, columns=FILL_COLUMNS),
                  pd.DataFrame(payments, columns=PAYMENT_COLUMNS), price_moves, 0, [d.ticker, *map(str, held.index)])
