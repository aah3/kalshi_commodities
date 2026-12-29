"""Strategy 1, trend following. The rule is frozen in docs/perps/rules/strategy-1-trend.md."""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import config, load
from perps.backtest import Market, bars_from_prices

DAY_END = 21  # UTC: 4 PM ET in winter, 5 PM in summer, after the funds have closed
FRIDAY = 4
RISK = 0.40  # yearly volatility per market before averaging (Moskowitz, Ooi, Pedersen)
MONTHS = (1, 3, 12)
VOL_DAYS = 60
GROUPS = {
    "crypto": ["KXBTCPERP", "KXETHPERP", "KXSOLPERP"],
    "energy": ["KXWTIFUTURE", "KXBRENTFUTURE", "KXHHGASFUTURE"],
    "metals": ["KXGOLDPERP", "KXSILVERPERP"],
}
GROUPS["together"] = [t for g in ("crypto", "energy", "metals") for t in GROUPS[g]]

LOOKBACKS = (5, 10, 20, 30, 60, 90, 150, 250, 360)  # Zarattini, Pagani, Barbon
DONCHIAN_RISK = 0.25
DONCHIAN_VOL_DAYS = 90
DONCHIAN_CAP = 2.0
DONCHIAN_BAND = 0.20


def crypto_days(ticker: str) -> pd.DataFrame:
    """Binance hours joined into days that end at 21:00 UTC."""
    hours = pd.read_parquet(load.CLEAN / "binance" / f"{config.BY_TICKER[ticker].binance}_klines.parquet")
    offset = pd.Timedelta(hours=DAY_END)
    end = (hours["end"] - offset).dt.ceil("D") + offset
    days = hours.groupby(end).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                                  close=("close", "last"), hours=("close", "size"))
    days = days[days.pop("hours") == 24]
    return _with_times(days)


def fund_days(ticker: str) -> pd.DataFrame:
    """A fund's return above Treasury bills, compounded, as a stand-in for a perp.

    A perp ties up no cash, so its profit matches the return above bills. The
    fund's own rolls are already in its return.
    """
    return above_bills(config.FUNDS[ticker])


def above_bills(symbol: str) -> pd.DataFrame:
    fund = pd.read_parquet(load.CLEAN / "funds" / f"{symbol}.parquet").set_index("date")
    bill = pd.read_parquet(load.CLEAN / "funds" / "IRX.parquet").set_index("date")["close"] / 100
    before = fund["close"].shift(1)
    gap = fund.index.to_series().diff().dt.days.fillna(0)
    # The bill rate known the day before.
    interest = bill.reindex(bill.index.union(fund.index)).ffill().shift(1).reindex(fund.index).fillna(0) * gap / 365
    growth = (fund["close"] / before - interest).fillna(1.0)
    index = growth.cumprod()
    start = index.shift(1).fillna(1.0)
    days = pd.DataFrame({c: start * (fund[c] / before - interest) for c in ("open", "high", "low")})
    days["close"] = index
    days = days.iloc[1:]
    days["low"], days["high"] = days.min(axis=1), days.max(axis=1)
    days.index = days.index.tz_localize("UTC") + pd.Timedelta(hours=DAY_END)
    return _with_times(days)


def _with_times(days: pd.DataFrame) -> pd.DataFrame:
    days = days.rename_axis("end").reset_index()
    days.insert(0, "start", days["end"] - pd.Timedelta(days=1))
    return days


def days_for(ticker: str) -> pd.DataFrame:
    return fund_days(ticker) if ticker in config.FUNDS else crypto_days(ticker)


def market_for(ticker: str, days: pd.DataFrame, funding: str) -> Market:
    """``funding``: "zero", "source" (crypto only; zero for funds) or "stressed"."""
    if ticker in config.FUNDS:
        paid = None
        if funding == "stressed":
            paid = pd.DataFrame({"time": days["end"], "rate": load.stress_rate(ticker), "against": True})
        base = Market(days, config.TAKER_FEE_BP[config.BY_TICKER[ticker].group],
                      load.maintenance(ticker), paid)
    else:
        base = load.outside_market(ticker, funding)
        if base.funding is not None:
            base.funding = base.funding[base.funding["time"] <= days["end"].iloc[-1]]
    return Market(bars_from_prices(days, load.assumed_spread_bp(ticker)), base.taker_bp,
                  base.maintenance, base.funding)


def _closes(days: dict[str, pd.DataFrame]) -> pd.DataFrame:
    return pd.DataFrame({t: d.set_index("end")["close"] for t, d in days.items()})


def yearly_vol(close: pd.Series, window: int) -> pd.Series:
    """From the last ``window`` trading days, scaled by that market's days a year."""
    close = close.dropna()
    weekends = (close.index.dayofweek >= 5).any()
    return np.log(close).diff().rolling(window).std() * np.sqrt(365.25 if weekends else 252)


def trend_sign(close: pd.Series) -> pd.Series:
    """Average sign of the past 1, 3 and 12 month returns. Missing until 12 months exist."""
    close = close.dropna()
    signs = []
    for months in MONTHS:
        then = close.index - pd.DateOffset(months=months)
        spot = close.index.searchsorted(then, side="right") - 1
        past = np.where(spot >= 0, close.to_numpy()[np.maximum(spot, 0)], np.nan)
        signs.append(np.sign(close.to_numpy() / past - 1))
    return pd.Series(np.mean(signs, axis=0), index=close.index)


def trend_targets(days: dict[str, pd.DataFrame], long_only: bool = False) -> pd.DataFrame:
    """Weights set each Friday at 21:00 UTC. ``long_only`` is the buy-and-hold comparison."""
    closes = _closes(days)
    weights = {}
    for t in closes:
        sign = trend_sign(closes[t])
        side = sign.where(sign.isna(), 1.0) if long_only else sign
        weights[t] = side * RISK / yearly_vol(closes[t], VOL_DAYS)
    table = pd.DataFrame(weights).reindex(closes.index).ffill(limit=7)
    table = table[table.index.dayofweek == FRIDAY].dropna(how="all")
    return table.div(table.notna().sum(axis=1), axis=0)


def donchian_position(close: np.ndarray, lookback: int) -> np.ndarray:
    """1 while in a breakout, else 0, decided on each close."""
    series = pd.Series(close)
    upper, lower = series.rolling(lookback).max().to_numpy(), series.rolling(lookback).min().to_numpy()
    middle = (upper + lower) / 2
    held, stop, out = False, np.nan, np.zeros(len(close))
    for i, price in enumerate(close):
        if np.isnan(upper[i]):
            continue
        if held and price <= stop:
            held = False
        elif not held and price >= upper[i]:
            held, stop = True, middle[i]
        if held:
            stop = max(stop, middle[i])
        out[i] = held
    return out


def donchian_targets(days: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Average of nine breakout models, long or flat, resized when 20% out of line."""
    closes = _closes(days)
    table = {}
    for t in closes:
        close = closes[t].dropna()
        votes = np.mean([donchian_position(close.to_numpy(), n) for n in LOOKBACKS], axis=0)
        size = np.minimum(DONCHIAN_RISK / yearly_vol(close, DONCHIAN_VOL_DAYS).to_numpy(), DONCHIAN_CAP)
        want, used, last_vote = [], np.nan, np.nan
        for i, (vote, scale) in enumerate(zip(votes, size, strict=True)):
            if i < max(LOOKBACKS) or np.isnan(scale):
                want.append(np.nan)
                continue
            if vote != last_vote or np.isnan(used) or abs(scale / used - 1) > DONCHIAN_BAND:
                used = scale
            last_vote = vote
            want.append(vote * used)
        table[t] = pd.Series(want, index=close.index)
    frame = pd.DataFrame(table).dropna(how="all")
    frame = frame.div(frame.notna().sum(axis=1), axis=0)
    # An unchanged weight means no order, so small drift is left alone.
    return frame.where(frame.ne(frame.shift()) | frame.isna()).dropna(how="all")
