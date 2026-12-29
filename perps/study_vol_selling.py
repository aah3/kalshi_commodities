"""What do sellers of volatility earn, and does it pay to wait for a spike? Design: docs/perps/rules/study-vol-selling.md.

python -m perps.study_vol_selling download   after study_vol_shock download
python -m perps.study_vol_selling run        a few seconds; writes tables/vol_selling*.csv
"""

from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

from perps import clean, config, load, trend, vol_shock
from perps.download import _stamp, fetch
from perps.http import Client
from perps.rawstore import RawStore
from perps.reversal import mean_range
from perps.study_vol_shock import DRAWS, END, GROUPS, MARKETS, TABLES, alone, draw_shifts, events, market, quarter

INDEXES = {"PUT": "S&P 500 put selling", "SHORTVOL": "Short VIX futures", "SVXY": "Short VIX fund (SVXY)"}  # SVXY added later
BAD = {"PUT": ["2020-03-13"]}  # 35% up and 28% down the next day, while shares moved 9% and 11%
MONTH, HAIRCUT = 21, 0.9


def download() -> None:
    client, store, now = Client(), RawStore(config.DATA_DIR / "raw"), int(time.time())
    client.session.headers["User-Agent"] = "Mozilla/5.0"
    for s in INDEXES:
        body = fetch(client, store, f"yahoo/{s}/{_stamp(now)}", f"{config.YAHOO}/{s if s == 'SVXY' else '^' + s}",
                     {"period1": 0, "period2": now, "interval": "1d", "events": "div,split"})
        rows = clean.yahoo_frame(body)
        rows = rows[~rows["date"].isin(pd.to_datetime(BAD.get(s, [])))].reset_index(drop=True)
        clean._write(rows, load.CLEAN / "funds" / f"{s}.parquet")


def straddle(price: pd.Series, vol: pd.Series, keep: float = HAIRCUT) -> pd.DataFrame:
    """Premium, and what is left of it at expiry, as shares of the price at the sale."""
    premium = keep * np.sqrt(2 / np.pi) * vol / 100 * np.sqrt(MONTH / vol_shock.YEAR)
    return pd.DataFrame({"premium": premium, "kept": premium - (price.shift(-MONTH) / price - 1).abs()})


def later_vol(price: pd.Series) -> pd.Series:
    """Volatility over the next month, percent a year."""
    square = np.log(price).diff() ** 2
    return np.sqrt(square.rolling(MONTH).mean().shift(-MONTH) * vol_shock.YEAR) * 100


def raw_price(name: str, d: pd.DataFrame) -> pd.Series:
    fund = pd.read_parquet(load.CLEAN / "funds" / f"{MARKETS[name][1]}.parquet").set_index("date")["close"]
    fund.index = fund.index.tz_localize("UTC") + pd.Timedelta(hours=trend.DAY_END)
    return fund.reindex(d.index)


def premium_row(name: str, d: pd.DataFrame) -> dict:
    p = raw_price(name, d)
    s, full, after = straddle(p, d["vol"]), straddle(p, d["vol"], 1.0), later_vol(p)
    ok, gap = s["kept"].notna(), d["vol"] - after
    fridays = s["kept"][ok & (d.index.dayofweek == 4)]
    shock = events(d)["shock"]
    out = {"market": name, "from": d.index[0].date(), "expected": d["vol"][ok].mean(), "followed": after[ok].mean(),
           "expected_higher_pct": (gap[ok] > 0).mean() * 100,
           "after_shock_expected": d["vol"].iloc[shock].mean(), "after_shock_followed": after.iloc[shock].mean()}
    for label, x in (("any_day", s["kept"][ok]), ("after_shock", s["kept"].iloc[shock].dropna()), ("any_day_full_premium", full["kept"][ok])):
        mean, low, high = mean_range(x.to_numpy() * 100, quarter(x.index))
        out |= {label: mean, f"{label}_low95": low, f"{label}_high95": high}
    return out | {"premium": s["premium"][ok].mean() * 100, "losing_pct": (fridays < 0).mean() * 100,
                  "worst": fridays.min() * 100, "worst_sale": fridays.idxmin().date()}


def index_row(symbol: str) -> dict:
    days = trend.above_bills(symbol).set_index("end")["close"]
    days = days[days.index < END]
    share = trend.above_bills("SPY").set_index("end")["close"].reindex(days.index)
    out = {"index": INDEXES[symbol], "from": days.index[0].date()}
    for label, x in (("", days), ("spy_", share)):
        x = x.dropna()
        r = np.log(x).diff().dropna()
        years = len(r) / vol_shock.YEAR
        out |= {f"{label}yearly_pct": ((x.iloc[-1] / x.iloc[0]) ** (1 / years) - 1) * 100,
                f"{label}sharpe": x.pct_change().mean() / x.pct_change().std() * np.sqrt(vol_shock.YEAR),
                f"{label}worst_fall_pct": (x / x.cummax() - 1).min() * 100, f"{label}worst_day_pct": x.pct_change().min() * 100}
    return out | {"link_to_spy": days.pct_change().corr(share.pct_change())}


def by_level(name: str, d: pd.DataFrame) -> list[dict]:
    """Added after the results: the straddle when volatility is above or below its past-year median."""
    s, level = straddle(raw_price(name, d), d["vol"]), vol_shock.signals(d["price"], d["vol"])["level"]
    out = []
    for label, pick in (("above", level > 0), ("below", level <= 0)):
        x = s[pick].dropna()
        mean, low, high = mean_range(x["kept"].to_numpy() * 100, quarter(x.index))
        out.append({"market": name, "volatility": label, "days": len(x), "kept": mean, "low95": low, "high95": high,
                    "share_of_premium_pct": (x["kept"] / x["premium"]).mean() * 100, "worst": x["kept"].min() * 100})
    return out


def timing() -> pd.DataFrame:
    data = {n: market(n) for n in MARKETS}
    shifts = np.r_[0, draw_shifts(min(map(len, data.values())))]
    real, null, half = {}, {}, {}

    def add(key, y, how, x):
        stat = how(y, x, shifts)
        middle, spread = stat[1:].mean(), stat[1:].std()
        real[key], null[key] = (stat[0] - middle) / spread, (stat[1:] - middle) / spread
        n, at = len(y) // 2, np.array([0])
        half[key] = [how(y[:n], x[x < n] if how is vol_shock.event_stat else x[:n], at)[0],
                     how(y[n:], x[x >= n] - n if how is vol_shock.event_stat else x[n:], at)[0]]

    for name, d in data.items():
        s = straddle(raw_price(name, d), d["vol"])
        y = (s["kept"] / s["premium"]).to_numpy()
        add((name, "shock"), y, vol_shock.event_stat, events(d)["shock"])
        add((name, "level"), y, vol_shock.rank_stat, vol_shock.signals(d["price"], d["vol"])["level"].to_numpy())
    d = data["S&P 500"]
    short = trend.above_bills("SHORTVOL").set_index("end")["close"].reindex(d.index)
    first = int(np.argmax(short.notna().to_numpy()))
    short, d = short.iloc[first:], d.iloc[first:]
    found = events(d)["shock"]
    shifts = np.r_[0, draw_shifts(len(short))]
    swing = short.pct_change().rolling(63).std()
    rows, joint = [], []
    for h in (5, 21):
        gain = vol_shock.ahead(short, h)
        add(("Short VIX futures", h), (gain / (swing * np.sqrt(h))).to_numpy(), vol_shock.event_stat, found)
        x = gain.iloc[found].dropna()
        mean, low, high = mean_range(x.to_numpy() * 100, quarter(x.index))
        rows.append({"group": "Short VIX futures", "what": f"{h} days after shock", "after": mean, "low95": low, "high95": high,
                     "any_day": gain.mean() * 100, "z": real["Short VIX futures", h], "halves": half["Short VIX futures", h]})
        joint.append(null["Short VIX futures", h])
    for what in ("shock", "level"):
        for g in GROUPS:
            keys = [(n, what) for n in data if MARKETS[n][0] == g]
            draws = np.mean([null[k] for k in keys], axis=0)
            rows.append({"group": g, "what": f"straddle, {what}", "z": np.mean([real[k] for k in keys]) / draws.std(),
                         "halves": list(np.mean([half[k] for k in keys], axis=0))})
            joint.append(draws / draws.std())
    t, joint = pd.DataFrame(rows), np.stack(joint, axis=1)
    t["chance_alone"] = alone(t["z"].to_numpy(), joint)
    top = np.abs(joint).max(1)
    t["chance_in_all"] = [(1 + (top >= abs(z)).sum()) / (DRAWS + 1) for z in t["z"]]
    t[["first_half", "second_half"]] = t.pop("halves").to_list()
    return t


def run() -> None:
    tables = {"premium": pd.DataFrame([premium_row(n, market(n)) for n in MARKETS]),
              "indexes": pd.DataFrame([index_row(s) for s in INDEXES]), "timing": timing(),
              "level": pd.DataFrame([r for n in MARKETS for r in by_level(n, market(n))])}
    for name, t in tables.items():
        t.to_csv(TABLES / f"vol_selling_{name}.csv", index=False, float_format="%.4g")
        print(t.T.to_string() if name != "timing" else t.to_string())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["download", "run"])
    {"download": download, "run": run}[parser.parse_args().step]()


if __name__ == "__main__":
    main()
