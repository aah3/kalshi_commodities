"""Do prices rebound after a fall that makes expected volatility jump? Design: docs/perps/rules/study-vol-shock.md.

python -m perps.study_vol_shock download   Yahoo and FRED, a few seconds
python -m perps.study_vol_shock count      how many shocks; shows no return
python -m perps.study_vol_shock run        about ten seconds; writes tables/vol_shock_*.csv
python -m perps.study_vol_shock lead       a closer look at what passed, added after the results
python -m perps.study_vol_shock charts
"""

from __future__ import annotations

import argparse
import io
import time

import numpy as np
import pandas as pd

from perps import carry, clean, config, load, trend, vol_shock
from perps.download import _stamp, fetch
from perps.http import Client
from perps.rawstore import RawStore
from perps.reversal import mean_range

END = pd.Timestamp("2024-01-01", tz="UTC")  # later years are kept shut for a strategy
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv"
MARKETS = {  # name: group, fund, volatility index
    "S&P 500": ("shares", "SPY", "VIX"),
    "Nasdaq-100": ("shares", "QQQ", "VXN"),
    "Russell 2000": ("shares", "IWM", "RVX"),
    "WTI": ("oil", "USO", "OVX"),
    "Brent": ("oil", "BNO", "OVX"),
    "Gold": ("metals", "GLD", "GVZ"),
    "Silver": ("metals", "SLV", "VXSLV"),
}
GROUPS = ("shares", "oil", "metals")
YAHOO = ["SPY", "QQQ", "IWM", "USO", "BNO", "GLD", "SLV", "^IRX", "^VIX", "^VXN", "^OVX", "^GVZ", "^VXSLV"]
FRED_SERIES = {"RVX": "RVXCLS", "VXSLV": "VXSLVCLS"}  # Yahoo has no RVX, and silver only from 2022
EVENT_DAYS, SIGNAL_DAYS = (1, 5, 21, 63), (5, 21, 63)
PATH = (*range(1, 11), 15, 21, 30, 42, 63)
DRAWS, SEED = 2000, 20261229
TABLES = config.REPORT_DIR / "tables"


def download() -> None:
    client, store, now = Client(), RawStore(config.DATA_DIR / "raw"), int(time.time())
    client.session.headers["User-Agent"] = "Mozilla/5.0"
    for s in YAHOO:
        body = fetch(client, store, f"yahoo/{s.strip('^')}/{_stamp(now)}", f"{config.YAHOO}/{s}",
                     {"period1": 0, "period2": now, "interval": "1d", "events": "div,split"})
        clean._write(clean.yahoo_frame(body), load.CLEAN / "funds" / f"{s.strip('^')}.parquet")
    plain = Client()  # FRED leaves a browser's name hanging
    for name, series in FRED_SERIES.items():
        body = fetch(plain, store, f"fred/{series}/{_stamp(now)}", FRED, {"id": series})
        rows = pd.read_csv(io.BytesIO(body), parse_dates=["observation_date"]).dropna()
        rows.columns = ["date", "close"]
        clean._write(rows.reset_index(drop=True), load.CLEAN / "fred" / f"{name}.parquet")


def index_closes(name: str) -> pd.Series:
    parts = [load.CLEAN / d / f"{name}.parquet" for d in ("fred", "funds")]
    rows = pd.concat([pd.read_parquet(p)[["date", "close"]] for p in parts if p.exists()])
    s = rows.drop_duplicates("date", keep="last").set_index("date")["close"].sort_index()
    s.index = s.index.tz_localize("UTC") + pd.Timedelta(hours=trend.DAY_END)
    return s


def market(name: str) -> pd.DataFrame:
    """price, open and vol for days that have all of them, before 2024."""
    _, fund, index = MARKETS[name]
    days = trend.above_bills(fund).set_index("end")
    out = pd.DataFrame({"price": days["close"], "open": days["open"], "vol": index_closes(index)}).dropna()
    return out[out.index < END]


def futures(name: str) -> pd.DataFrame:
    """The same on dated futures, settlement to settlement."""
    ticker = {"WTI": "KXWTIFUTURE", "Brent": "KXBRENTFUTURE"}[name]
    days = carry.until(carry.curve(ticker), END).days.set_index("end")["close"]
    return pd.DataFrame({"price": days, "open": days, "vol": index_closes("OVX")}).dropna()


def events(d: pd.DataFrame) -> dict[str, np.ndarray]:
    found = vol_shock.shocks(d["price"], d["vol"])
    return {"shock": found, "calmed": vol_shock.turned(d["vol"], found)}


def cells() -> list[tuple[str, int]]:
    return [(k, h) for k in ("shock", "calmed") for h in EVENT_DAYS] + \
           [(k, h) for k in ("level", "change", "premium") for h in SIGNAL_DAYS]


def statistics(d: pd.DataFrame, shifts: np.ndarray) -> np.ndarray:
    """(shifts, cells). Shift 0 is the real thing."""
    marks, reading = events(d), vol_shock.signals(d["price"], d["vol"])
    out = []
    for kind, h in cells():
        y = vol_shock.per_risk(d["price"], d["vol"], h).to_numpy()
        out.append(vol_shock.event_stat(y, marks[kind], shifts) if kind in marks
                   else vol_shock.rank_stat(y, reading[kind].to_numpy(), shifts))
    return np.stack(out, axis=1)


def draw_shifts(shortest: int) -> np.ndarray:
    """One set for all markets, so that links between them stay in."""
    rng = np.random.default_rng(SEED)
    return rng.integers(vol_shock.MIN_SHIFT, shortest - vol_shock.MIN_SHIFT, DRAWS)


def scores(data: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The luck test: a table for single markets, and one for groups, which decide."""
    shifts = draw_shifts(min(map(len, data.values())))
    real, null = {}, {}
    for name, d in data.items():
        s = statistics(d, np.r_[0, shifts])
        middle, spread = s[1:].mean(0), s[1:].std(0)
        real[name], null[name] = (s[0] - middle) / spread, (s[1:] - middle) / spread
    label = pd.MultiIndex.from_tuples(cells(), names=["what", "days"])
    halves = {n: [statistics(d.iloc[a], np.array([0]))[0] for a in (slice(None, len(d) // 2), slice(len(d) // 2, None))]
              for n, d in data.items()}
    single = pd.concat([pd.DataFrame({"market": n, "z": real[n], "chance_alone": alone(real[n], null[n]),
                                      "first_half": halves[n][0], "second_half": halves[n][1]}, index=label) for n in data])
    rows, joint = [], []
    for g in GROUPS:
        members = [n for n in data if MARKETS[n][0] == g]
        draws = np.mean([null[n] for n in members], axis=0)
        size = draws.std(0)
        joint.append(draws / size)
        z = np.mean([real[n] for n in members], axis=0) / size
        both = [np.mean([halves[n][i] for n in members], axis=0) for i in (0, 1)]
        rows.append(pd.DataFrame({"group": g, "z": z, "chance_alone": alone(z, joint[-1]),
                                  "first_half": both[0], "second_half": both[1]}, index=label))
    top = np.abs(np.concatenate(joint, axis=1)).max(1)
    group = pd.concat(rows)
    group["chance_in_all"] = [(1 + (top >= abs(z)).sum()) / (DRAWS + 1) for z in group["z"]]
    group["same_sign"] = np.sign(group["first_half"]) == np.sign(group["second_half"])
    return single, group


def alone(z: np.ndarray, null: np.ndarray) -> np.ndarray:
    return (1 + (np.abs(null) >= np.abs(z)).sum(0)) / (len(null) + 1)


def quarter(index: pd.DatetimeIndex) -> np.ndarray:
    return index.tz_localize(None).to_period("Q").asi8


def after(d: pd.DataFrame, rows: np.ndarray, h: int, from_open: bool = False) -> dict:
    """Average return after ``rows``, against the average day. In percent."""
    r = vol_shock.ahead(d["price"], h)
    if from_open:
        r = d["price"].shift(-h) / d["open"].shift(-1) - 1
    picked = r.iloc[rows].dropna()
    mean, low, high = mean_range(picked.to_numpy() * 100, quarter(picked.index))
    return {"events": len(picked), "mean": mean, "low95": low, "high95": high, "median": picked.median() * 100,
            "up_pct": (picked > 0).mean() * 100, "average_day": vol_shock.ahead(d["price"], h).mean() * 100}


def returns(name: str, d: pd.DataFrame, source: str = "fund") -> list[dict]:
    kinds = {**events(d), "quiet fall": vol_shock.quiet_falls(d["price"], d["vol"])}
    out = [{"market": name, "source": source, "what": k, "days": h, **after(d, rows, h)}
           for k, rows in kinds.items() for h in PATH]
    if source == "fund":
        out += [{"market": name, "source": "from next open", "what": "shock", "days": h, **after(d, kinds["shock"], h, True)}
                for h in EVENT_DAYS]
    return out


def reversion(name: str, d: pd.DataFrame) -> dict:
    """How fast volatility falls back, and how fast the price does."""
    v, p, rows = np.log(d["vol"].to_numpy()), d["price"].to_numpy(), events(d)["shock"]
    rows = rows[rows + 63 < len(d)]
    jump, fall = v[rows] - v[rows - 1], np.log(p[rows - 1] / p[rows])
    out = {"market": name, "from": d.index[0].date(), "shocks": len(rows), "vol_before": np.median(d["vol"].iloc[rows - 1]),
           "vol_jump_pct": np.median(np.expm1(jump)) * 100, "price_fall_pct": np.median(np.expm1(-fall)) * 100,
           "half_life_days": vol_shock.half_life(d["vol"])}
    for h in (1, 5, 10, 21, 63):
        out[f"jump_undone_{h}d_pct"] = np.median((v[rows] - v[rows + h]) / jump) * 100
    out["vol_back_days"] = np.median(vol_shock.recovery(1 / d["vol"].to_numpy(), rows, jump, 63))
    took = vol_shock.recovery(p, rows, fall, 63)
    daily = d["vol"].to_numpy() / 100 / np.sqrt(vol_shock.YEAR)
    usual = np.arange(len(p) - 64)
    normal = vol_shock.recovery(p, usual, np.median(fall / daily[rows]) * daily[usual], 63)
    out |= {"price_back_days": np.median(took), "price_back_63d_pct": np.isfinite(took).mean() * 100,
            "ordinary_days": np.median(normal), "ordinary_63d_pct": np.isfinite(normal).mean() * 100}
    r, dv = np.diff(np.log(p)), np.diff(v)
    out |= {"same_day_link": np.corrcoef(dv, r)[0, 1], "next_day_link": np.corrcoef(dv[:-1], r[1:])[0, 1]}
    return out


def buckets(name: str, d: pd.DataFrame, h: int = 21) -> list[dict]:
    """Return over the next month by how high volatility is against its past year, in fifths."""
    level = vol_shock.signals(d["price"], d["vol"])["level"]
    r = vol_shock.ahead(d["price"], h)
    ok = level.notna() & r.notna()
    fifth = pd.qcut(level[ok], 5, labels=False) + 1
    out = []
    for q in range(1, 6):
        x = r[ok][fifth == q]
        mean, low, high = mean_range(x.to_numpy() * 100, quarter(x.index))
        out.append({"market": name, "fifth": q, "vol": d["vol"][x.index].mean(), "mean": mean, "low95": low, "high95": high,
                    "swing": x.std() * 100, "worst": x.min() * 100})
    return out


def lead() -> None:
    """Added after the results: a closer look at the one thing that passed, shares the day after "calmed"."""
    rows = []
    for name in (n for n in MARKETS if MARKETS[n][0] == "shares"):
        d = market(name)
        r = np.log(d["price"]).diff()
        size, at = vol_shock.surprise(r), events(d)["calmed"]
        next_day = {"close to close": vol_shock.ahead(d["price"], 1), "close to next open": d["open"].shift(-1) / d["price"] - 1,
                    "next open to close": d["price"].shift(-1) / d["open"].shift(-1) - 1}
        up = np.flatnonzero(size >= np.median(size.iloc[at]))
        wild = vol_shock.signals(d["price"], d["vol"])["level"].to_numpy() > 0
        picks = {("calmed", k): (at, v) for k, v in next_day.items()}
        years = d.index[at].year
        ordinary = np.setdiff1d(up, at)
        everything = next_day["close to close"]
        picks |= {("calmed, before 2008", "close to close"): (at[years < 2008], everything),
                  ("calmed, 2008-2009", "close to close"): (at[(years == 2008) | (years == 2009)], everything),
                  ("calmed, 2010-2019", "close to close"): (at[(years >= 2010) & (years < 2020)], everything),
                  ("calmed, 2020-2023", "close to close"): (at[years >= 2020], everything),
                  ("other days up as much", "close to close"): (ordinary, everything),
                  ("other days up as much, high volatility", "close to close"): (ordinary[wild[ordinary]], everything)}
        for (what, span), (rows_at, v) in picks.items():
            x = v.iloc[rows_at].dropna()
            mean, low, high = mean_range(x.to_numpy() * 100, quarter(x.index))
            rows.append({"market": name, "what": what, "span": span, "days": len(x), "mean": mean, "low95": low, "high95": high,
                         "down_pct": (x < 0).mean() * 100, "that_day": np.median(np.expm1(r.iloc[rows_at])) * 100})
    pd.DataFrame(rows).to_csv(TABLES / "vol_shock_lead.csv", index=False, float_format="%.4g")


def run() -> None:
    data = {n: market(n) for n in MARKETS}
    single, group = scores(data)
    rows = [r for n, d in data.items() for r in returns(n, d)]
    if (load.CLEAN / "databento" / "settlements.parquet").exists():
        rows += [r for n in ("WTI", "Brent") for r in returns(n, futures(n), "futures")]
    tables = {"single": single.reset_index(), "groups": group.reset_index(), "returns": pd.DataFrame(rows),
              "reversion": pd.DataFrame([reversion(n, d) for n, d in data.items()]),
              "fifths": pd.DataFrame([b for n, d in data.items() for b in buckets(n, d)])}
    for name, t in tables.items():
        t.to_csv(TABLES / f"vol_shock_{name}.csv", index=False, float_format="%.4g")


def count() -> None:
    for n in MARKETS:
        d = market(n)
        e = events(d)
        print(f"{n:13} {d.index[0].date()} {len(d):5} days  shocks {len(e['shock']):4}  calmed {len(e['calmed']):4}"
              f"  quiet falls {len(vol_shock.quiet_falls(d['price'], d['vol'])):4}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["download", "count", "run", "lead", "charts"])
    step = parser.parse_args().step
    if step == "charts":
        from perps import vol_shock_charts
        vol_shock_charts.draw()
    else:
        {"download": download, "count": count, "run": run, "lead": lead}[step]()


if __name__ == "__main__":
    main()
