"""Where do commodities mean-revert? Design: docs/perps/rules/study-reversal.md.

python -m perps.study_reversal run      about two minutes; writes tables/reversal.csv
python -m perps.study_reversal charts
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import carry, clean, config, load, reversal
from perps.intraday import Quotes
from perps.rawstore import RawStore
from perps.reversal import Series

END = pd.Timestamp("2024-01-01", tz="UTC")
TABLE = config.REPORT_DIR / "tables" / "reversal.csv"
HORIZONS = {
    "daily": [1, 2, 3, 5, 10, 21, 42, 63, 126, 252],
    "hourly": [1, 2, 4, 8, 12, 24, 48, 72, 120],
    "kalshi": [1, 2, 5, 10, 15, 30, 60, 120, 240, 480, 1440],
    "futures": [1, 2, 5, 10, 15, 30],
    "spot": [1, 2, 3, 5, 10, 21, 42, 63, 126, 252, 504, 756],
}
COUNTED = ("daily", "hourly", "kalshi", "futures")
BAR = {"daily": "day", "hourly": "hour", "kalshi": "minute", "futures": "minute", "spot": "day"}
DRAWS = {"daily": 2000, "hourly": 1000, "kalshi": 500, "futures": 500, "spot": 1000}
BATCH = 25
METAL_FUNDS = {"KXGOLDPERP": "GLD", "KXSILVERPERP": "SLV", "KXPLATINUMPERP": "PPLT", "KXPALLADIUMPERP": "PALL",
               "KXCOPPERPERP": "CPER"}
NAMES = {"KXBTCPERP": "Bitcoin", "KXETHPERP": "Ether", "KXSOLPERP": "Solana", "KXXRPPERP": "XRP",
         "KXGOLDPERP": "Gold", "KXSILVERPERP": "Silver", "KXPLATINUMPERP": "Platinum",
         "KXPALLADIUMPERP": "Palladium", "KXCOPPERPERP": "Copper", "KXWTIFUTURE": "WTI", "KXBRENTFUTURE": "Brent",
         "KXHHGASFUTURE": "Natural gas", "KXRBOBFUTURE": "Gasoline", "KXDIESELFUTURE": "Diesel"}
GROUPS = ("energy", "metals", "crypto")


def fee(ticker: str) -> float:
    return 2 * config.TAKER_FEE_BP[config.BY_TICKER[ticker].group]


def series(ticker: str, slot, time, price, half_life: int, trip=None, fresh=None) -> Series:
    trip = fee(ticker) + load.assumed_spread_bp(ticker) if trip is None else trip
    time = pd.DatetimeIndex(time).tz_convert("UTC").tz_localize(None).to_numpy("datetime64[ns]")
    return Series(NAMES[ticker], config.BY_TICKER[ticker].group, np.asarray(slot, dtype=np.int64), time,
                  np.asarray(price, dtype=float), half_life, trip, fresh)


def binance(ticker: str) -> pd.Series:
    path = load.CLEAN / "binance" / f"{config.BY_TICKER[ticker].binance}_klines.parquet"
    return pd.read_parquet(path).set_index("end")["close"]


def since_first(times: pd.DatetimeIndex, bar: str) -> np.ndarray:
    return ((times - times[0]) // pd.Timedelta(1, bar)).to_numpy()


def daily() -> list[Series]:
    out = []
    for ticker in carry.ROOTS:
        days = carry.until(carry.curve(ticker), END).days
        out.append(series(ticker, np.arange(len(days)), days["end"].dt.normalize(), days["close"], 20))
    store = RawStore(config.DATA_DIR / "raw")
    for ticker, fund in METAL_FUNDS.items():
        rows = clean.yahoo_frame(store.read(store.keys(f"yahoo/{fund}/")[-1])).set_index("date")["close"]
        rows = rows[(rows.index < END.tz_localize(None)) & (rows.index >= ("2019" if fund == "CPER" else "2000"))]
        out.append(series(ticker, np.arange(len(rows)), rows.index.tz_localize("UTC"), rows, 20))
    for m in config.MARKETS:
        if m.group == "crypto":
            rows = binance(m.ticker)
            rows = rows[(rows.index.hour == 0) & (rows.index <= END)]
            out.append(series(m.ticker, since_first(rows.index, "D"), rows.index, rows, 20))
    return out


def hourly() -> list[Series]:
    out = []
    for m in config.MARKETS:
        if not m.binance:
            continue
        rows = binance(m.ticker)
        if m.group == "crypto":
            rows = rows[rows.index <= END]
        else:
            et = rows.index.tz_convert(config.EASTERN)
            closed = ((et.dayofweek == 4) & (et.hour > 17)) | (et.dayofweek == 5) | ((et.dayofweek == 6) & (et.hour < 19))
            rows = rows[~closed]
        out.append(series(m.ticker, since_first(rows.index, "h"), rows.index, rows, 120))
    return out


def kalshi() -> list[Series]:
    out = []
    for ticker in NAMES:
        rows = load.kalshi_bars(ticker, 1).dropna(subset=["close"])
        if rows["end"].iloc[-1] - rows["end"].iloc[0] < pd.Timedelta(weeks=4):
            continue
        spread = (rows["ask_close"] - rows["bid_close"]) / rows["close"] * 1e4
        times = pd.DatetimeIndex(rows["end"])
        out.append(series(ticker, since_first(times, "min"), times, rows["close"], 1440, fee(ticker) + spread.to_numpy()))
    return out


def futures() -> list[Series]:
    """Each day's window is a run of minutes, set two hours apart from the next on the grid."""
    out = []
    for ticker, name in (("KXWTIFUTURE", "oil"), ("KXHHGASFUTURE", "gas")):
        quotes = Quotes.load(name, carry.ROOTS[ticker], END)
        rows = pd.concat([g.assign(id=i) for i, g in quotes.by_id.items()]).sort_index()
        et = rows.index.tz_convert(config.EASTERN)
        day = et.tz_localize(None).normalize()
        held = {d: quotes.contract(d) for d in day.unique()}
        rows = rows[rows["id"].to_numpy() == day.map(held).to_numpy()]
        et = rows.index.tz_convert(config.EASTERN)
        window = pd.factorize(et.strftime("%Y-%m-%d ") + np.where(et.hour < 13, "a", "p"))[0]
        minute = (et.hour * 60 + et.minute).to_numpy() - np.where(et.hour < 13, 540, 900)
        fresh = np.r_[True, window[1:] != window[:-1]]
        out.append(series(ticker, window * 250 + minute, rows.index, (rows["bid"] + rows["ask"]) / 2, 240, fresh=fresh))
    return out


def spot() -> list[Series]:
    out = []
    for ticker in ("KXWTIFUTURE", "KXBRENTFUTURE", "KXHHGASFUTURE"):
        rows = pd.read_parquet(load.CLEAN / "spot" / f"{config.BY_TICKER[ticker].spot}.parquet").set_index("date")["price"]
        rows = rows[(rows.index < END.tz_localize(None)) & (rows > 0)].dropna().sort_index()
        out.append(series(ticker, np.arange(len(rows)), rows.index.tz_localize("UTC"), rows, 20))
    return out


SETS = {"daily": daily, "hourly": hourly, "kalshi": kalshi, "futures": futures, "spot": spot}


def null_draws(job: tuple[Series, np.ndarray, list[int], range]) -> np.ndarray:
    s, calendar, horizons, seeds = job
    signs = reversal.flips(calendar, seeds)[:, np.searchsorted(calendar, s.time)]
    return reversal.measure(s, horizons, signs)


def with_groups(values: np.ndarray, groups: list[str]) -> np.ndarray:
    """(..., markets, horizons) with a row added for the average of each group."""
    rows = [values]
    for g in GROUPS:
        member = [i for i, x in enumerate(groups) if x == g]
        if len(member) > 1:
            part = values[..., member, :]
            rows.append(np.where(np.isfinite(part).all(-2), part.mean(-2), np.nan)[..., None, :])
    return np.concatenate(rows, axis=-2)


def half(s: Series, second: bool) -> Series:
    cut = np.searchsorted(s.slot, (s.slot[0] + s.slot[-1]) // 2)
    part = slice(cut, None) if second else slice(None, cut)
    trip = s.round_trip if np.isscalar(s.round_trip) else s.round_trip[part]
    return Series(s.name, s.group, s.slot[part], s.time[part], s.price[part], s.half_life, trip,
                  None if s.fresh is None else s.fresh[part])


def study(name: str, pool: ProcessPoolExecutor) -> pd.DataFrame:
    members, horizons = SETS[name](), HORIZONS[name]
    calendar = np.unique(np.concatenate([s.time for s in members]))
    seeds = [range(a, min(a + BATCH, DRAWS[name])) for a in range(0, DRAWS[name], BATCH)]
    jobs = [(s, calendar, horizons, b) for s in members for b in seeds]
    parts = list(pool.map(null_draws, jobs))
    null = np.stack([np.concatenate(parts[i * len(seeds):(i + 1) * len(seeds)]) for i in range(len(members))], axis=1)
    groups = [s.group for s in members]
    labels = [s.name for s in members] + [f"{g} average" for g in GROUPS if groups.count(g) > 1]

    def table(**kwargs):
        return with_groups(np.stack([reversal.measure(kwargs.get("pick", lambda s: s)(s), horizons, skip=kwargs.get("skip", 0))
                                     for s in members]), groups)

    found = table()
    z, alone, joint = reversal.chances(found.ravel(), with_groups(null, groups).reshape(len(null), -1))
    out = pd.DataFrame({
        "set": name, "market": np.repeat(labels, len(horizons)), "bars": np.tile(horizons, len(labels)), "bar": BAR[name],
        "given_back": found.ravel(), "z": z, "chance_alone": alone, "chance_in_set": joint,
        "chance_all": np.minimum(joint * len(COUNTED), 1), "skip_one": table(skip=1).ravel(),
        "first_half": table(pick=lambda s: half(s, False)).ravel(), "second_half": table(pick=lambda s: half(s, True)).ravel()})
    money = []
    for s in members:
        for h in horizons:
            row = {"market": s.name, "bars": h, "from": s.time[0], "to": s.time[-1]}
            for label, large in (("", False), ("large_", True)):
                b = reversal.bets(s, h, 0 if name in ("daily", "spot") else 1, large) if reversal.enough(s, h) else None
                if b is None or b.empty:
                    continue
                size = max(2 * h, 5) if BAR[name] == "day" else None
                block = b["slot"] // size if size else pd.DatetimeIndex(b["time"]).to_period("W").asi8
                gross, low, high = reversal.mean_range(b["gross"].to_numpy(), np.asarray(block))
                row |= {f"{label}bets": len(b), f"{label}gross_bp": gross, f"{label}low95": low, f"{label}high95": high,
                        f"{label}cost_bp": b["cost"].mean()}
            money.append(row)
    return out.merge(pd.DataFrame(money), on=["market", "bars"], how="left")


def verdicts(t: pd.DataFrame) -> pd.DataFrame:
    signs = np.sign(t[["given_back", "skip_one", "first_half", "second_half"]]).sum(axis=1)
    t["observed"] = np.where(t["chance_all"] < 0.05, np.select([signs == 4, signs == -4], ["reversal", "momentum"], ""), "")
    t["covers_costs"] = t["gross_bp"] > t["cost_bp"]
    t["large_covers_costs"] = t["large_gross_bp"] > t["large_cost_bp"]
    return t


def run() -> None:
    with ProcessPoolExecutor(4) as pool:
        t = verdicts(pd.concat([study(n, pool) for n in SETS], ignore_index=True))
    t.to_csv(TABLE, index=False, float_format="%.5g")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["run", "charts"])
    {"run": run, "charts": lambda: __import__("perps.reversal_charts", fromlist=["draw"]).draw()}[parser.parse_args().step]()


if __name__ == "__main__":
    main()
