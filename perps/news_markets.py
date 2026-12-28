"""Daily returns that the news indices are tested against, and the markets for the trading rules.

python -m perps.news_markets     # fund, share and control prices from Yahoo, half a minute

Energy: dated futures from Databento, first contract with at least five trading days left, every return inside one
contract. Metals, grains and shares: US funds. Copper's fund has false closing prices, so Yahoo's nearest future stands
in, with small jumps when it changes contract. A spread is the return of one leg less that of the other, which is what
holding equal dollars of each would earn.
"""

from __future__ import annotations

import json
import time
from functools import cache

import numpy as np
import pandas as pd
import requests

from perps import carry, config, load
from perps.backtest import Market, bars_from_prices
from perps.clean import yahoo_frame

OUT = load.CLEAN / "news_markets"
DAYS_LEFT = 5
FIRST = "2014-06-01"
FUNDS = ("GLD", "SLV", "HG=F", "WEAT", "CORN", "XLE", "ITA", "TTF=F", "DBC")
CONTROLS = {"shares": "^GSPC", "dollar": "DX-Y.NYB", "rates": "^TNX", "vix": "^VIX"}
BILL = "^IRX"
# Name: (title, group, long leg, short leg). Futures legs are root and how many contracts further out.
INSTRUMENTS = {
    "wti": ("WTI", "outright", ("CL", 0), None),
    "brent": ("Brent", "outright", ("BZ", 0), None),
    "gas": ("Henry Hub gas", "outright", ("NG", 0), None),
    "gasoline": ("Gasoline", "outright", ("RB", 0), None),
    "diesel": ("Diesel", "outright", ("HO", 0), None),
    "gold": ("Gold", "outright", "GLD", None),
    "silver": ("Silver", "outright", "SLV", None),
    "copper": ("Copper", "outright", "HG=F", None),
    "wheat": ("Wheat", "outright", "WEAT", None),
    "corn": ("Corn", "outright", "CORN", None),
    "energy_shares": ("Energy shares (XLE)", "shares", "XLE", None),
    "defense_shares": ("Defense shares (ITA)", "shares", "ITA", None),
    "brent_wti": ("Brent less WTI", "spread", ("BZ", 0), ("CL", 0)),
    "wti_calendar": ("WTI, near less two months later", "spread", ("CL", 0), ("CL", 2)),
    "brent_calendar": ("Brent, near less two months later", "spread", ("BZ", 0), ("BZ", 2)),
    "gasoline_crack": ("Gasoline less WTI", "spread", ("RB", 0), ("CL", 0)),
    "diesel_crack": ("Diesel less WTI", "spread", ("HO", 0), ("CL", 0)),
    "ttf_hh": ("European less US gas", "spread", "TTF=F", ("NG", 0)),
    "gold_silver": ("Gold less silver", "spread", "GLD", "SLV"),
}
# What Kalshi lists, for the trading rules.
TRADED = {"KXWTIFUTURE": ("CL", 0), "KXBRENTFUTURE": ("BZ", 0), "KXHHGASFUTURE": ("NG", 0), "KXRBOBFUTURE": ("RB", 0),
          "KXDIESELFUTURE": ("HO", 0), "KXGOLDPERP": "GLD", "KXSILVERPERP": "SLV", "KXCOPPERPERP": "HG=F"}


def download() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for symbol in (*FUNDS, *CONTROLS.values(), BILL):
        for attempt in range(5):
            got = requests.get(f"{config.YAHOO}/{symbol}", headers={"User-Agent": "Mozilla/5.0"}, timeout=60, params={
                "period1": int(pd.Timestamp(FIRST).timestamp()), "period2": int(time.time()), "interval": "1d", "events": "div,split"})
            if got.ok:
                break
            time.sleep(2**attempt)
        got.raise_for_status()
        yahoo_frame(got.content).to_parquet(OUT / f"{symbol.strip('^')}.parquet")
        time.sleep(0.5)


@cache
def _futures(root: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    folder = load.CLEAN / "databento"
    spans, last_day = carry.contract_calendar(json.loads((folder / "symbology.json").read_text()), root)
    settle = carry.by_contract(pd.read_parquet(folder / "settlements.parquet"), spans, "price").dropna(how="all")[FIRST:]
    opens = carry.by_contract(pd.read_parquet(folder / "daily.parquet"), spans, "open").dropna(how="all")[FIRST:]
    dates = settle.index
    held = {}
    for i, day in enumerate(dates):
        # The last days have no later date to count to; count calendar weekdays there.
        far = dates[i + DAYS_LEFT] if i + DAYS_LEFT < len(dates) else day + pd.offsets.BDay(DAYS_LEFT)
        held[day] = int(last_day[last_day >= far].index.min())
    return settle, opens, last_day, pd.Series(held)


def sessions() -> pd.DatetimeIndex:
    """Days on which WTI settled."""
    return _futures("CL")[0].index


@cache
def futures_days(root: str, ahead: int) -> pd.DataFrame:
    """same: settlement the day before to settlement on D. after: first open once D is over to the first open one
    session later, with ``roll`` where the contract changes."""
    settle, opens, _, held = _futures(root)
    dates, rows = settle.index, []
    for i, day in enumerate(dates):
        row = {"day": day}
        if i:
            old = held.iloc[i - 1] + ahead
            if old in settle:
                row["same"] = settle.at[day, old] / settle.at[dates[i - 1], old] - 1
        if i + 2 < len(dates):
            now = held.iloc[i] + ahead
            if now in opens:
                enter, leave = (opens.loc[(opens.index > a) & (opens.index <= b), now].dropna()
                                for a, b in ((day, dates[i + 1]), (dates[i + 1], dates[i + 2])))
                if len(enter) and len(leave):
                    row["after"] = leave.iloc[0] / enter.iloc[0] - 1
        row["roll"] = bool(i and held.iloc[i] != held.iloc[i - 1])
        rows.append(row)
    return pd.DataFrame(rows).set_index("day")


def _prices(symbol: str) -> pd.DataFrame:
    return pd.read_parquet(OUT / f"{symbol.strip('^')}.parquet").set_index("date")


def _leg(leg) -> pd.Series:
    if isinstance(leg, tuple):
        return futures_days(*leg)["same"].reindex(sessions())
    close = _prices(leg)["close"].reindex(sessions())
    return close / close.ffill(limit=3).shift(1) - 1


@cache
def returns() -> pd.DataFrame:
    """Daily returns, a column an instrument."""
    out = {}
    for name, (_, _, plus, minus) in INSTRUMENTS.items():
        out[name] = _leg(plus) - (_leg(minus) if minus is not None else 0.0)
    return pd.DataFrame(out)


@cache
def controls() -> pd.DataFrame:
    """Daily change in shares, the dollar, the 10-year yield (points) and the VIX (log), and the broad commodity fund."""
    level = pd.DataFrame({k: _prices(s)["close"].reindex(sessions()).ffill(limit=3) for k, s in CONTROLS.items()})
    out = level.pct_change(fill_method=None)
    out["rates"], out["vix"] = level["rates"].diff(), np.log(level["vix"]).diff()
    out["commodities"] = _leg("DBC")
    return out


@cache
def tradable() -> pd.DataFrame:
    """Return of each Kalshi market from the first open after session D to the same moment a session later.

    Futures reopen that evening; funds the next morning, less Treasury bills. A column pair (ticker, move/roll).
    """
    days = sessions()
    bill = (_prices(BILL)["close"] / 100).reindex(days).ffill()
    gap = pd.Series(days, days).diff().dt.days.shift(-2)
    out = {}
    for ticker, leg in TRADED.items():
        if isinstance(leg, tuple):
            table = futures_days(*leg)
            out[ticker, "move"], out[ticker, "roll"] = table["after"], table["roll"]
        else:
            opened = _prices(leg)["open"].reindex(days)
            out[ticker, "move"] = opened.shift(-2) / opened.shift(-1) - 1 - bill * gap / 365
            out[ticker, "roll"] = False
    return pd.DataFrame(out)


def market(ticker: str, first=None, last=None) -> Market:
    """A session's candle starts at midnight UTC after it, so a decision made at the settlement fills at its open."""
    table = tradable()[ticker][first:last]
    moves = table["move"].fillna(0.0).astype(float)
    close = (1 + moves).cumprod()
    start = pd.DatetimeIndex(table.index).tz_localize("UTC") + pd.Timedelta(days=1)
    bars = pd.DataFrame({"start": start, "end": start + pd.Timedelta(hours=23), "open": close.shift(1).fillna(1.0).to_numpy(),
                         "close": close.to_numpy(), "roll": table["roll"].astype(bool).to_numpy()})
    bars["low"], bars["high"] = bars[["open", "close"]].min(axis=1), bars[["open", "close"]].max(axis=1)
    return Market(bars_from_prices(bars, load.assumed_spread_bp(ticker)),
                  config.TAKER_FEE_BP[config.BY_TICKER[ticker].group], load.maintenance(ticker))


if __name__ == "__main__":
    download()
