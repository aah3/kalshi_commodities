"""Does Kalshi's energy funding pay for the slope of the futures curve?

A constant one-month index slides along the curve: when the next month is cheaper,
it loses value every day with no price change. Funding would have to pay longs that
much for a perp to match dated futures. This measures how much it pays. It is a
measurement on a few weeks of one curve shape, not a strategy.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from perps import config, load
from perps.rawstore import RawStore


def contract(store: RawStore, symbol: str) -> pd.Series:
    """Hourly closes, stamped at the end of the hour."""
    result = json.loads(store.read(store.keys(f"yahoo_curve/{symbol}/")[-1]))["chart"]["result"][0]
    ends = pd.to_datetime(pd.Series(result["timestamp"]), unit="s", utc=True) + pd.Timedelta(hours=1)
    closes = pd.Series(result["indicators"]["quote"][0]["close"], index=pd.DatetimeIndex(ends), dtype=float)
    return closes[~closes.index.duplicated(keep="last")].dropna()


def compare(perp: pd.Series, near: pd.Series, far: pd.Series, gap_days: int, funding: pd.DataFrame) -> dict:
    """Per-day bp for a long: what the slope takes, what funding gives, and the shortfall."""
    d = pd.concat({"perp": perp, "near": near, "far": far}, axis=1, sort=True).dropna()
    d["perp"] *= 10.0 ** round(np.log10(d["near"].iloc[0] / d["perp"].iloc[0]))  # Kalshi quotes a fraction
    weight = ((d["perp"] - d["near"]) / (d["far"] - d["near"])).clip(0, 1)
    w = weight.shift()
    dated = ((1 - w) * d["near"].diff() + w * d["far"].diff()) / ((1 - w) * d["near"].shift() + w * d["far"].shift())
    paid = funding[(funding["time"] > d.index[0]) & (funding["time"] <= d.index[-1])]
    days = (d.index[-1] - d.index[0]) / pd.Timedelta(days=1)
    slope = (np.log(d["far"] / d["near"]) / gap_days).mean() * 1e4
    received = -paid["rate"].sum() * 1e4 / days
    move = np.log(d["perp"].iloc[-1] / d["perp"].iloc[0]) * 1e4 / days
    blend = dated.sum() * 1e4 / days
    return {"from": d.index[0].date(), "to": d.index[-1].date(), "days": days,
            "next_month_weight_start": weight.iloc[:12].median(), "next_month_weight_end": weight.iloc[-12:].median(),
            "curve_slope_bp_day": slope, "funding_to_longs_bp_day": received,
            "share_of_slope_paid": received / -slope,
            "long_perp_bp_day": move + received, "dated_futures_bp_day": blend,
            "long_perp_shortfall_bp_day": blend - move - received}


def main() -> None:
    store, rows = RawStore(config.DATA_DIR / "raw"), []
    for ticker, (near, far, gap, since) in config.CURVE_PAIRS.items():
        perp = load.kalshi_bars(ticker, 60).set_index("end")["close"].dropna()
        row = compare(perp[perp.index >= since], contract(store, near), contract(store, far), gap,
                      load.kalshi_funding(ticker))
        rows.append({"ticker": ticker, "near": near, "next": far, **row})
    table = pd.DataFrame(rows).round(3)
    table.to_csv(config.REPORT_DIR / "tables" / "funding_vs_curve.csv", index=False)
    print(table.T.to_string())


if __name__ == "__main__":
    main()
