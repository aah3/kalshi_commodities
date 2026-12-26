"""Trading after major events. The rules are frozen in docs/perps/rules/strategy-events.md."""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import announce, config, load, trend

MARKETS = {
    "energy": ["KXWTIFUTURE", "KXBRENTFUTURE", "KXHHGASFUTURE"],
    "metals": ["KXGOLDPERP", "KXSILVERPERP"],
    "crypto": ["KXBTCPERP", "KXETHPERP"],
}
ALL = [t for group in MARKETS.values() for t in group]
SCHEDULED = ("fomc", "cpi", "jobs", "confidence")
FAMILIES = {"scheduled": 5, "geopolitical": 10, "selloff": 10}  # trading days held
VOL_DAYS = 60
REACTION = 1.0
LEADER, EXPECTED, DONE = 1.5, 0.5, 0.25
PAST = {"scheduled": 12, "geopolitical": 8, "selloff": 8}
QUIET = pd.Timedelta(days=30)
SELLOFF = -0.03
SPIKE_SD, SPIKE_DAYS = 3, 365
EVENT_FILE = config.REPORT_DIR / "events_scheduled.csv"


def scheduled() -> pd.DataFrame:
    """date, kind. Known in advance."""
    news = announce.calendar()[["date", "event"]]
    more = pd.read_csv(EVENT_FILE, parse_dates=["date"])[["date", "event"]]
    return pd.concat([news, more]).rename(columns={"event": "kind"}).sort_values(["date", "kind"], ignore_index=True)


def first_of_each(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Drop a day that follows another marked day, kept or not, by 30 days or less."""
    gap = days.to_series().diff()
    return days[(gap.isna() | (gap > QUIET)).to_numpy()]


def selloffs(close: pd.Series) -> pd.DatetimeIndex:
    """Days shares closed 3% or more down."""
    change = close / close.shift(1) - 1
    return first_of_each(change.index[change <= SELLOFF])


def spikes(index: pd.Series) -> pd.DatetimeIndex:
    """Days the risk index stood out against the year before it."""
    before = index.shift(1).rolling(SPIKE_DAYS)
    return first_of_each(index.index[index > before.mean() + SPIKE_SD * before.std()])


def table(family: str, dates) -> pd.DataFrame:
    """date, kind and since: the reaction starts at the last close before ``since``."""
    out = pd.DataFrame({"date": pd.DatetimeIndex(dates), "kind": family})
    out["since"] = out["date"] - pd.Timedelta(days=1 if family == "geopolitical" else 0)
    return out


def closes(days: dict[str, pd.DataFrame], calendar: pd.DatetimeIndex, column: str = "close") -> pd.DataFrame:
    """A row per trading day of the funds. Crypto weekends are folded into Monday."""
    return pd.DataFrame({t: d.set_index("end")[column] for t, d in days.items()}).reindex(calendar)


def label(day) -> pd.Timestamp:
    return pd.Timestamp(day).tz_localize("UTC") + pd.Timedelta(hours=trend.DAY_END)


def reactions(events: pd.DataFrame, close: pd.DataFrame) -> pd.DataFrame:
    """z of each market around each event, and ``at``, the close from which it is known."""
    logs = np.log(close)
    # No fill inside a market's history: a missing close leaves the reaction missing.
    vol = logs.diff().rolling(VOL_DAYS).std()
    rows = []
    for e in events.itertuples(index=False):
        first = close.index.searchsorted(label(e.since)) - 1  # last close before
        last = close.index.searchsorted(label(e.date))  # first close on or after
        if first < 0 or last >= len(close):
            continue
        z = (logs.iloc[last] - logs.iloc[first]) / (vol.iloc[first] * np.sqrt(last - first))
        rows.append({"date": e.date, "kind": e.kind, "at": close.index[last], "row": last, **z.to_dict()})
    return pd.DataFrame(rows, columns=["date", "kind", "at", "row", *close.columns])


def follow(seen: pd.DataFrame, markets: list[str]) -> pd.DataFrame:
    """Rule F: row, market, side."""
    rows = [(r["row"], m, float(np.sign(r[m]))) for _, r in seen.iterrows() for m in markets if abs(r[m]) >= REACTION]
    return pd.DataFrame(rows, columns=["row", "market", "side"]).drop_duplicates(["row", "market"])


def laggards(seen: pd.DataFrame, need: int) -> pd.DataFrame:
    """Rule L. ``seen`` is in date order; each event is judged on earlier ones of its kind only."""
    rows = []
    for _, group in seen.groupby("kind", sort=False):
        z = group[ALL].reset_index(drop=True)
        for i in range(len(z)):
            now = z.iloc[i].dropna()
            if len(now) < 2 or now.abs().max() < LEADER:
                continue
            leader = now.abs().idxmax()
            for m in now.index.drop(leader):
                past = z.loc[: i - 1, [leader, m]].dropna() if i else z.iloc[:0]
                if len(past) < need:
                    continue
                slope = (past[m] * past[leader]).sum() / (past[leader] ** 2).sum()
                expected = slope * now[leader]
                if abs(expected) >= EXPECTED and now[m] / expected < DONE:
                    rows.append((group["row"].iloc[i], m, float(np.sign(expected))))
    out = pd.DataFrame(rows, columns=["row", "market", "side"]).sort_values(["row", "market"])
    # Two kinds of news on one day that disagree cancel out.
    out = out.groupby(["row", "market"], as_index=False)["side"].sum()
    return out[out["side"] != 0].assign(side=lambda d: np.sign(d["side"])).reset_index(drop=True)


def ordinary_laggards(z: pd.DataFrame, need: int) -> pd.DataFrame:
    """Rule L on a long run of ordinary days, each judged on the ordinary days before it."""
    v = z[ALL].to_numpy(dtype=float)
    size = np.where(np.isnan(v), -1.0, np.abs(v))
    leader = size.argmax(axis=1)
    rows = []
    for a in range(len(ALL)):
        mine = (leader == a) & (size[:, a] >= LEADER)
        for b in range(len(ALL)):
            if a == b:
                continue
            both = ~np.isnan(v[:, a]) & ~np.isnan(v[:, b])
            x, y = np.where(both, v[:, a], 0.0), np.where(both, v[:, b], 0.0)
            before = [np.r_[0.0, np.cumsum(c)[:-1]] for c in (x * y, x * x, both)]
            with np.errstate(invalid="ignore", divide="ignore"):
                expected = before[0] / before[1] * v[:, a]
                hit = mine & (before[2] >= need) & (np.abs(expected) >= EXPECTED) & (v[:, b] / expected < DONE)
            rows += [(z["row"].iloc[i], ALL[b], float(np.sign(expected[i]))) for i in np.flatnonzero(hit)]
    return pd.DataFrame(rows, columns=["row", "market", "side"]).sort_values(["row", "market"], ignore_index=True)


def targets(signals: pd.DataFrame, days: dict[str, pd.DataFrame], calendar: pd.DatetimeIndex, hold: int,
            markets: list[str]) -> pd.DataFrame:
    """Account shares at each decision. The newest signal wins; each lasts ``hold`` trading days.

    An unchanged side means no order, so a position is not resized while it is held.
    """
    out = {}
    for m in markets:
        mine = signals[signals["market"] == m]
        side = np.zeros(len(calendar))
        for s in mine.sort_values("row").itertuples():
            side[s.row:] = 0.0
            side[s.row:s.row + hold] = s.side
        vol = trend.yearly_vol(days[m].set_index("end")["close"], trend.VOL_DAYS).reindex(calendar).ffill()
        weight = pd.Series(side, calendar) * trend.RISK / vol / len(markets)
        weight = weight.where(side != 0, 0.0)
        out[m] = weight[np.r_[side[0] != 0, side[1:] != side[:-1]]]
    return pd.DataFrame(out).sort_index()


def next_opens(days: pd.DataFrame, calendar: pd.DatetimeIndex) -> np.ndarray:
    """What a decision at each close pays: the open of the market's next candle."""
    starts = pd.DatetimeIndex(days["start"])
    spot = starts.searchsorted(calendar, side="left")
    opens = np.r_[days["open"].to_numpy(dtype=float), np.nan]
    out = opens[np.minimum(spot, len(days))]
    return np.where(calendar < starts[0], np.nan, out)


def later_moves(days: dict[str, pd.DataFrame], calendar: pd.DatetimeIndex, hold: int) -> pd.DataFrame:
    """Return from the first open after each close to the one ``hold`` trading days later."""
    out = {}
    for m, d in days.items():
        price = pd.Series(next_opens(d, calendar), calendar)
        out[m] = price.shift(-hold) / price - 1
    return pd.DataFrame(out)


def intraday_moves(prices: pd.DataFrame, clock: tuple[int, int]) -> pd.DataFrame:
    """For every weekday: the first reaction around ``clock`` and what follows until 4 PM ET.

    prices: time and price, where price is what a trade at that moment would get.
    """
    price = prices.set_index("time")["price"]
    first = price.index[0].tz_convert(config.EASTERN).date()
    last = price.index[-1].tz_convert(config.EASTERN).date()
    days = pd.bdate_range(first, last)
    base = pd.Timedelta(hours=clock[0], minutes=clock[1])

    def at(minutes: int) -> np.ndarray:
        when = (days + base + pd.Timedelta(minutes=minutes)).tz_localize(config.EASTERN).tz_convert("UTC")
        return price.reindex(when).to_numpy(dtype=float)

    begin, enter = at(-5), at(30)
    close = price.reindex((days + pd.Timedelta(hours=16)).tz_localize(config.EASTERN).tz_convert("UTC")).to_numpy(dtype=float)
    out = pd.DataFrame({"day": days, "first": enter / begin - 1, "later": close / enter - 1})
    out["enter"] = (days + base + pd.Timedelta(minutes=30)).tz_localize(config.EASTERN).tz_convert("UTC")
    out["exit"] = (days + pd.Timedelta(hours=16)).tz_localize(config.EASTERN).tz_convert("UTC")
    out["usual"] = out["first"].rolling(VOL_DAYS, min_periods=50).std().shift(1)
    return out


CLOCK = {"cpi": (8, 30), "jobs": (8, 30), "confidence": (10, 0), "fomc": (14, 0)}
FED_AT_TWO = pd.Timestamp("2013-03-01")


def intraday_signals(prices: pd.DataFrame, events: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rule I on one market: the trades, and every ordinary day that would have qualified."""
    trades, ordinary = [], []
    for clock in sorted(set(CLOCK.values())):
        moves = intraday_moves(prices, clock)
        kinds = [k for k, c in CLOCK.items() if c == clock]
        mine = events[events["kind"].isin(kinds)]
        mine = mine[(mine["kind"] != "fomc") | (mine["date"] >= FED_AT_TWO)]
        moves["side"] = np.sign(moves["first"]).where(moves["first"].abs() >= moves["usual"])
        moves = moves.dropna(subset=["side", "later"])
        moves["clock"] = clock[0]
        trades.append(moves[moves["day"].isin(mine["date"])])
        ordinary.append(moves[~moves["day"].isin(events["date"])])
    # Two releases on one day: the first one's trade is kept, the later one is skipped.
    trades = pd.concat(trades).sort_values("enter").drop_duplicates("day")
    return trades.reset_index(drop=True), pd.concat(ordinary).sort_values("enter", ignore_index=True)


def data(end: pd.Timestamp) -> tuple[dict[str, pd.DataFrame], pd.DatetimeIndex]:
    """Daily candles before ``end`` and the funds' trading days."""
    days = {t: trend.days_for(t) for t in ALL}
    days = {t: d[d["end"] < end].reset_index(drop=True) for t, d in days.items()}
    return days, pd.DatetimeIndex(days["KXGOLDPERP"]["end"])


def shares() -> pd.Series:
    fund = pd.read_parquet(load.CLEAN / "funds" / "GSPC.parquet")
    return fund.set_index("date")["close"]
