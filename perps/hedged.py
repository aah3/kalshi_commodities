"""Hedged funding: short the perp, hold a fund that owns the asset.

The frozen rule is docs/perps/rules/strategy-2-hedged-funding.md.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import config, load
from perps.backtest import Market, bars_from_prices

LOOKBACK = pd.Timedelta(days=14)
PAYBACK_DAYS = 30
RESET_MOVE = 0.10
DECIDE_AT = "14:30"


@dataclass(frozen=True)
class Terms:
    fund: str
    fund_spread_bp: float
    collateral: float  # cash on Kalshi, share of the short
    hurdle_bp: float  # in and out, both legs

    @property
    def weight(self) -> float:
        """Each leg as a share of the whole account."""
        return 1 / (1 + self.collateral)


TERMS = {
    "KXGOLDPERP": Terms(config.HEDGES["KXGOLDPERP"], 1.4, 0.50, 4.8),
    "KXBTCPERP": Terms(config.HEDGES["KXBTCPERP"], 4.0, 0.50, 30.1),
    "KXXRPPERP": Terms(config.HEDGES["KXXRPPERP"], 11.0, 0.75, 40.0),
}


def half_past_bars(minutes: pd.DataFrame) -> pd.DataFrame:
    """Hourly candles from half past to half past, to line up with US fund candles."""
    half = pd.Timedelta(minutes=30)
    slot = (minutes["start"] - half).dt.floor("h") + half
    first = minutes["start"].eq(slot)
    frame = minutes.assign(slot=slot, bid_open=minutes["bid_open"].where(first),
                           ask_open=minutes["ask_open"].where(first))
    # An opening quote counts only if it is from the candle's first minute.
    out = frame.groupby("slot").agg(
        bid_open=("bid_open", "first"), ask_open=("ask_open", "first"),
        bid_close=("bid_close", "last"), ask_close=("ask_close", "last"),
        close=("close", "last"), low=("low", "min"), high=("high", "max"),
    ).reset_index(names="start")
    out.insert(1, "end", out["start"] + pd.Timedelta(hours=1))
    return out


def decision_times(perp: pd.DataFrame, fund: pd.DataFrame, funding: pd.DataFrame) -> pd.DatetimeIndex:
    """14:30 ET on days when both legs have a quote and 14 days of funding exist."""
    quoted = perp.loc[perp["bid_open"].notna() & perp["ask_open"].notna(), "start"]
    times = pd.DatetimeIndex(fund.loc[fund["start"].isin(quoted), "start"])
    times = times[times.tz_convert(config.EASTERN).strftime("%H:%M") == DECIDE_AT]
    return times[times >= funding["time"].iloc[0] + LOOKBACK]


def average_daily_funding(funding: pd.DataFrame, times: pd.DatetimeIndex) -> pd.Series:
    """Mean funding a day, in bp, over the 14 days up to and including each time."""
    paid_at = pd.DatetimeIndex(funding["time"])
    total = np.r_[0.0, funding["rate"].cumsum()]
    last = paid_at.searchsorted(times, "right")
    first = paid_at.searchsorted(times - LOOKBACK, "right")
    return pd.Series((total[last] - total[first]) / LOOKBACK.days * 1e4, index=times)


def decide(average: pd.Series, price: pd.Series, hurdle_bp: float) -> pd.Series:
    """1 = set both legs to their starting shares, 0 = close, NaN = leave alone."""
    out = pd.Series(np.nan, index=average.index)
    held_from = None
    for time, funding_bp in average.items():
        if held_from is None:
            if funding_bp * PAYBACK_DAYS >= hurdle_bp:
                out[time], held_from = 1.0, price[time]
        elif funding_bp < 0:
            out[time], held_from = 0.0, None
        elif abs(price[time] / held_from - 1) >= RESET_MOVE:
            out[time], held_from = 1.0, price[time]
    return out


def held(actions: pd.Series) -> pd.Series:
    """Whether the trade is on after each decision."""
    return actions.ffill().fillna(0.0) > 0


@dataclass
class Setup:
    ticker: str
    terms: Terms
    markets: dict[str, Market]
    average: pd.Series
    price: pd.Series  # perp mid last seen at each decision


def setup(ticker: str, terms: Terms | None = None, since: pd.Timestamp | None = None) -> Setup:
    """``since`` is the first decision allowed; earlier funding then only feeds the 14-day average."""
    terms = terms or TERMS[ticker]
    perp = half_past_bars(load.kalshi_bars(ticker, 1))
    fund = pd.read_parquet(load.CLEAN / "hedges" / f"{terms.fund}.parquet")
    funding = load.kalshi_funding(ticker)
    times = decision_times(perp, fund, funding)
    times = times if since is None else times[times >= since]
    stop = times[-1] + pd.Timedelta(hours=1)  # both legs are open when the test ends
    perp, fund = (b[(b["start"] >= times[0] - pd.Timedelta(days=1)) & (b["end"] <= stop)]
                  .reset_index(drop=True) for b in (perp, fund))
    marks = perp.set_index("end")["close"].ffill()
    price = marks.iloc[marks.index.searchsorted(times, "right") - 1].set_axis(times)
    group = config.BY_TICKER[ticker].group
    markets = {
        ticker: Market(perp, config.TAKER_FEE_BP[group], load.maintenance(ticker), funding,
                       load.KALSHI_TICK),
        terms.fund: Market(bars_from_prices(fund, terms.fund_spread_bp), 0.0, 0.0),
    }
    return Setup(ticker, terms, markets, average_daily_funding(funding, times), price)


def targets(s: Setup, actions: pd.Series, side: int = -1) -> pd.DataFrame:
    """Account shares. ``side`` is the perp's: -1 is the strategy, 1 is it reversed."""
    w = actions * s.terms.weight
    return pd.DataFrame({s.ticker: side * w, s.terms.fund: -side * w})


def survivable_rise(collateral: float, maintenance: float, drift: float = 0.0) -> float:
    """Rise from here that brings a short's own collateral down to maintenance.

    Collateral was set as a share of the short, and the price has since moved by ``drift``.
    """
    return (1 + collateral) / (1 + maintenance) / (1 + drift) - 1


def window_rises(prices: pd.DataFrame, days: pd.DatetimeIndex, ahead: int) -> pd.Series:
    """Highest price over the next ``ahead`` trading days, against 14:30 ET today."""
    at = pd.DatetimeIndex(days + pd.Timedelta(hours=14, minutes=30)).tz_localize(config.EASTERN).tz_convert("UTC")
    ends = pd.DatetimeIndex(prices["end"])
    at = at[(at >= ends[0])]
    at = at[at <= ends[-1]]
    close, high = prices["close"].to_numpy(), prices["high"].to_numpy()
    first = ends.searchsorted(at, "right")
    rises = {}
    for i in range(len(at) - ahead):
        stretch = high[first[i]:first[i + ahead]]
        if len(stretch):
            rises[at[i]] = stretch.max() / close[first[i] - 1] - 1
    return pd.Series(rises, dtype=float)
