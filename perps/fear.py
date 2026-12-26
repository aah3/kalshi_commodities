"""OVX risk-on/risk-off signals. The rule is frozen in docs/perps/rules/strategy-ovx.md."""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import load, trend

YEAR = 252  # trading days
REALIZED_DAYS = 22  # about the 30 calendar days OVX looks ahead
BAND = 0.20  # a size is left alone until it is this far out of line
GROUPS = {
    "oil": ["KXWTIFUTURE", "KXBRENTFUTURE"],
    "energy": ["KXWTIFUTURE", "KXBRENTFUTURE", "KXHHGASFUTURE", "KXRBOBFUTURE"],
}
RULES = {"L": "level, long or short", "F": "level, long or flat", "P": "fear premium, long or short"}
FREQUENCIES = {"daily": "D", "weekly": "W", "monthly": "M"}


def ovx() -> pd.Series:
    """OVX closes in percent a year, stamped at the end of the trading day in UTC."""
    frame = pd.read_parquet(load.CLEAN / "funds" / "OVX.parquet").set_index("date")["close"]
    frame.index = frame.index.tz_localize("UTC") + pd.Timedelta(hours=trend.DAY_END)
    return frame


def premium(index: pd.Series, uso: pd.Series) -> pd.Series:
    """Variance OVX implies less the variance USO just had, both a year."""
    moved = np.log(uso).diff().rolling(REALIZED_DAYS).var() * YEAR
    return (index / 100) ** 2 - moved.reindex(index.index)


def sides(rule: str, index: pd.Series, uso: pd.Series) -> pd.Series:
    """1 = risk-on, held long. Otherwise risk-off: -1 short, or 0 flat for rule F.

    Risk-on is a reading at or below its own median of the past year.
    """
    reading = premium(index, uso) if rule == "P" else index
    typical = reading.rolling(YEAR).median()
    calm = (reading <= typical).astype(float)
    off = 0.0 if rule == "F" else -1.0
    return calm.where(calm == 1, off).where(typical.notna()).dropna()


def decisions(daily: pd.Series, frequency: str) -> pd.Series:
    """The last trading day of each period. An unfinished period gives no decision."""
    period = daily.index.tz_localize(None).to_period(FREQUENCIES[frequency])
    if frequency == "daily" or daily.empty:
        return daily
    last = np.r_[period[1:] != period[:-1], False]
    if frequency == "weekly":
        last[-1] = daily.index[-1].dayofweek == trend.FRIDAY
    return daily[last]


def targets(side: pd.Series, days: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Equal-risk weights, changed when the side turns or a size is 20% out of line."""
    table = {}
    for ticker, frame in days.items():
        close = frame.set_index("end")["close"]
        size = (trend.RISK / trend.yearly_vol(close, trend.VOL_DAYS)).reindex(side.index)
        want, used, before = [], np.nan, np.nan
        for now, scale in zip(side, size, strict=True):
            if np.isnan(scale):
                want.append(np.nan)
                continue
            if now != before or np.isnan(used) or abs(scale / used - 1) > BAND:
                used = scale
            before = now
            want.append(now * used)
        table[ticker] = pd.Series(want, index=side.index)
    frame = pd.DataFrame(table).dropna(how="all")
    frame = frame.div(frame.notna().sum(axis=1), axis=0)
    # An unchanged weight means no order, so small drift is left alone.
    return frame.where(frame.ne(frame.shift()) | frame.isna()).dropna(how="all")


def rotated(side: pd.Series, seed: int) -> pd.Series:
    """The same run of sides started at a random date: same turnover, no information."""
    shift = np.random.default_rng(seed).integers(1, len(side))
    return pd.Series(np.roll(side.to_numpy(), shift), index=side.index)
