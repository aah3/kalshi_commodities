"""Trading the VIX futures curve through the fund VIXY. Rule: docs/perps/rules/strategy-vix-curve.md.

python -m perps.vix_curve download     3-month VIX, VIXY and VIX from Yahoo; free
python -m perps.vix_curve build        2011 to 2023
python -m perps.vix_curve check        2024 to 2026, once
python -m perps.vix_curve charts
"""

from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

from perps import clean, config, load, tearsheet, trend, vol_regime
from perps.backtest import Result
from perps.download import _stamp, fetch
from perps.http import Client
from perps.rawstore import RawStore
from perps.stats import best_of_many, summary, weekly_range

NAME = "strategy_vix_curve"
SYMBOLS = ("^VIX", "^VIX3M", "VIXY")
SPLIT, MIDDLE, LAST = (pd.Timestamp(x, tz="UTC") for x in ("2024-01-01", "2017-07-01", "2026-12-25"))
SIZE, BETA_DAYS, TRIES = 0.10, 60, 16
LIMITS = (1.0, 0.95, 0.90)
COSTS = {"free": (0.0, 0.0, 0.0), "base": (0.0010, 0.0001, 0.03), "stress": (0.0030, 0.0003, 0.06)}  # VIXY, SPY, borrowing a year
VERSIONS = ("Short, out when inverted", "Short, long when inverted", "Short with share risk hedged", "Short only when VIX is falling")
YEAR = 252


def download() -> None:
    client, store, now = Client(), RawStore(config.DATA_DIR / "raw"), int(time.time())
    client.session.headers["User-Agent"] = "Mozilla/5.0"
    for s in SYMBOLS:
        name = s.strip("^")
        body = fetch(client, store, f"yahoo/{name}/{_stamp(now)}", f"{config.YAHOO}/{s}", {"period1": 0, "period2": now, "interval": "1d", "events": "div,split"})
        clean._write(clean.yahoo_frame(body), load.CLEAN / "funds" / f"{name}.parquet")


def table() -> pd.DataFrame:
    """A row a day: VIX over VIX3M, the VIX regime, and open and close of VIXY and SPY above bills."""
    close = {n: pd.read_parquet(load.CLEAN / "funds" / f"{n}.parquet").set_index("date")["close"] for n in ("VIX", "VIX3M")}
    vixy, spy = (trend.above_bills(n).set_index("end")[["open", "close"]] for n in ("VIXY", "SPY"))
    ratio = (close["VIX"] / close["VIX3M"]).dropna()
    rising = vol_regime.regime("VIX", 10)["high"]
    for x in (ratio, rising):
        x.index = x.index.tz_localize("UTC") + pd.Timedelta(hours=trend.DAY_END)
    d = pd.DataFrame({"ratio": ratio, "rising": rising, "vixy_open": vixy["open"], "vixy": vixy["close"], "spy_open": spy["open"], "spy": spy["close"]}).dropna()
    return d[d.index < LAST]


def targets(d: pd.DataFrame, version: str, limit: float = 1.0) -> pd.DataFrame:
    """Share of the account wanted in VIXY and SPY, decided at each close."""
    short = d["ratio"] < limit
    if version == VERSIONS[3]:
        short &= d["rising"] == 0
    vixy = pd.Series(np.where(short, -SIZE, 0.0), index=d.index)
    if version == "Always short":
        vixy[:] = -SIZE
    if version == VERSIONS[1]:
        vixy[d["ratio"] > 1] = SIZE
    spy = pd.Series(0.0, index=d.index)
    if version == VERSIONS[2]:
        x, y = d["spy"].pct_change(), d["vixy"].pct_change()
        beta = x.rolling(BETA_DAYS).cov(y) / x.rolling(BETA_DAYS).var()
        vixy[beta.isna()] = 0.0
        spy = -vixy * beta.fillna(0.0)
    return pd.DataFrame({"vixy": vixy, "spy": spy})


def simulate(d: pd.DataFrame, want: pd.DataFrame, costs: str = "base") -> Result:
    """Daily account from $10,000: yesterday's decision is traded at the open, back to target size."""
    rates, borrow = dict(zip(("vixy", "spy"), COSTS[costs][:2])), COSTS[costs][2]
    cash, units, equity, fills, paid = 1e4, {"vixy": 0.0, "spy": 0.0}, {d.index[0]: 1e4}, [], []
    rows, wanted = d.to_dict("index"), want.to_dict("index")
    for before, day in zip(d.index[:-1], d.index[1:]):
        r = rows[day]
        account = cash + sum(u * r[f"{m}_open"] for m, u in units.items())
        for m in units:
            price = r[f"{m}_open"]
            new = wanted[before][m] * account / price
            move = new - units[m]
            if move:
                cost = abs(move) * price * rates[m]
                cash -= move * price + cost
                fills.append((m.upper(), day - pd.Timedelta(hours=6.5), move, price, 0.0, cost, 0.0))
                units[m] = new
        if units["vixy"] < 0:
            fee = -units["vixy"] * r["vixy"] * borrow / YEAR
            cash -= fee
            paid.append(("VIXY", day, fee))
        equity[day] = cash + sum(u * r[m] for m, u in units.items())
    frame = pd.DataFrame(fills, columns=["market", "time", "quantity", "mid", "fee", "spread", "slippage"])
    fees = pd.DataFrame(paid, columns=["market", "time", "paid"])
    if fees.empty:
        fees = pd.DataFrame({"market": pd.Series(dtype=str), "time": pd.Series(dtype="datetime64[ns, UTC]"), "paid": pd.Series(dtype=float)})
    curve = pd.Series(equity)
    return Result(equity=curve, fills=frame, payments=fees, price_moves=curve.iloc[-1] - 1e4 + frame["spread"].sum() + fees["paid"].sum(), liquidations=0)


def beyond(curve: pd.Series, spy: pd.Series) -> tuple[float, pd.Series]:
    r = curve.pct_change().dropna()
    x = spy.pct_change()[r.index]
    slope = float(np.cov(r, x)[0, 1] / x.var())
    return slope, r - slope * x


def judge(d: pd.DataFrame, version: str, limit: float = 1.0) -> tuple[dict, dict]:
    """All numbers of one rule over the days of ``d``."""
    want = targets(d, version, limit)
    return measure(d, want, version, limit)


def measure(d: pd.DataFrame, want: pd.DataFrame, version: str, limit: float) -> tuple[dict, dict]:
    runs = {c: simulate(d, want, c) for c in COSTS}
    curve, spy = runs["base"].equity, d["spy"] / d["spy"].iloc[0] * 1e4
    r, x, s = curve.pct_change().dropna(), spy.pct_change().dropna(), summary(curve)
    slope, rest = beyond(curve, spy)
    low, high = weekly_range(rest.rename("x").rename_axis("time").reset_index(), "time", "x")
    quarter = rest.groupby(rest.index.tz_localize(None).to_period("Q")).sum()
    size = r.std() / x.std()
    same = 1e4 * (1 + size * x).cumprod()
    same = pd.concat([pd.Series([1e4], index=[curve.index[0]]), same])
    down = x < x.quantile(0.05)
    half = lambda m: rest[m].mean() * YEAR  # noqa: E731
    row = {"version": version, "limit": limit, "short_days": (want["vixy"] < 0).mean(), "before_costs": runs["free"].equity.iloc[-1] / 1e4 - 1, "total_return": s["total_return"],
           "stress_return": runs["stress"].equity.iloc[-1] / 1e4 - 1, "return_a_year": s["return_a_year"], "sharpe": s["sharpe"], "sharpe_low95": s["sharpe_low95"],
           "sharpe_high95": s["sharpe_high95"], "worst_fall": s["worst_fall"], "worst_day": r.min(), "slope": slope, "beyond_a_year": rest.mean() * YEAR, "beyond_low95": low * YEAR,
           "beyond_high95": high * YEAR, "beyond_stress": beyond(runs["stress"].equity, spy)[1].mean() * YEAR, "first_half": half(rest.index < MIDDLE), "second_half": half(rest.index >= MIDDLE),
           "without_best_quarter": quarter.sum() - quarter.max(), "on_spy_worst_days": r[down].mean(), "same_risk_size": size, "same_risk_return": same.iloc[-1] / 1e4 - 1,
           "same_risk_worst_fall": summary(same)["worst_fall"], "spy_sharpe": summary(spy)["sharpe"], "spy_return": spy.iloc[-1] / 1e4 - 1, "spy_worst_fall": summary(spy)["worst_fall"]}
    return row, {"runs": runs, "same": same, "rest": rest}


def verdict(r: pd.Series) -> str:
    """Of the look at 2024 to 2026."""
    if r["total_return"] <= 0 or r["beyond_a_year"] <= 0:
        return "dropped"
    return "confirmed" if r["beyond_low95"] > 0 and r["beyond_stress"] > 0 else "open"


def report(name: str, rows: list, title: str) -> pd.DataFrame:
    t = pd.DataFrame([r for r, _ in rows])
    main = [(r, k) for r, k in rows if r["limit"] == 1.0 and r["version"] in VERSIONS]
    years = pd.DataFrame({r["version"]: k["runs"]["base"].equity.groupby(lambda i: i.year).last() for r, k in main + [x for x in rows if x[0]["version"] == "Always short"]})
    years = pd.concat([pd.DataFrame(1e4, index=[years.index[0] - 1], columns=years.columns), years]).pct_change().dropna()
    years.round(4).to_csv(tearsheet.TABLES / f"{name}_years.csv", index_label="year")
    tearsheet.save(name, f"{title}: cumulative P&L, share of starting account",
                   [tearsheet.Reading(r["version"], k["runs"]["base"], lines={"Stress costs": k["runs"]["stress"].equity, "SPY at the same risk": k["same"]},
                                      paired=r["version"] == VERSIONS[2]) for r, k in main], main="Net of costs")
    print(t.T.to_string(), years.round(3).to_string(), sep="\n\n")
    return t


def build() -> None:
    d = table()
    d = d[d.index < SPLIT]
    rows = [judge(d, v, limit) for v in VERSIONS for limit in LIMITS] + [judge(d, "Always short")]
    chance = best_of_many(pd.DataFrame({i: k["rest"] for i, (_, k) in enumerate(rows)}).fillna(0.0), tries=TRIES)
    for (r, _), c in zip(rows, chance):
        r["chance_if_no_edge"] = c
        r["passed"] = bool(c < 0.05 and min(r["first_half"], r["second_half"], r["beyond_stress"], r["without_best_quarter"]) > 0
                           and r["sharpe"] > r["spy_sharpe"] and r["worst_fall"] >= r["same_risk_worst_fall"])
    report(NAME, rows, "Trading the VIX futures curve, 2011 to 2023").round(4).to_csv(tearsheet.TABLES / f"{NAME}_build.csv", index=False)


def check() -> None:
    d = table()
    whole = {v: targets(d, v) for v in (*VERSIONS, "Always short")}  # signals may use earlier days
    begin = d.index[d.index < SPLIT][-1]
    d = d[d.index >= begin]
    rows = [measure(d, w[w.index >= begin], v, 1.0) for v, w in whole.items()]
    for r, _ in rows:
        r["verdict"] = verdict(pd.Series(r))
    report(f"{NAME}_check", rows, "Trading the VIX futures curve, 2024 to 2026").round(4).to_csv(tearsheet.TABLES / f"{NAME}_check_build.csv", index=False)


def charts() -> None:
    """The curve and the two unhedged rules over the whole period, before and after costs."""
    import matplotlib.pyplot as plt

    from perps.strategy_vol_regimes import dress, finish, shade

    d = table()
    blue, orange, green = tearsheet.SERIES
    figure, axes = plt.subplots(3, 1, figsize=(12, 10), sharex=True, facecolor=tearsheet.SURFACE)
    flat = d["ratio"].copy()
    flat.index = flat.index.tz_localize(None)
    for ax in axes:
        ax.axvline(pd.Timestamp("2024-01-01"), color="#808080", lw=1, ls=(0, (4, 3)))
        shade(ax, (flat > 1).astype(int))
    axes[0].plot(flat, color=blue, lw=1)
    axes[0].axhline(1, color="#808080", lw=1)
    dress(axes[0], "VIX divided by 3-month VIX. Grey: above 1, curve inverted. Dashed line: start of the check, 2024")
    for ax, version in zip(axes[1:], VERSIONS[:2]):
        want = targets(d, version)
        free, net = (simulate(d, want, c).equity for c in ("free", "base"))
        size = net.pct_change().std() / d["spy"].pct_change().std()
        same = 1e4 * (1 + size * d["spy"].pct_change().fillna(0)).cumprod()
        for curve, color, name in ((free, orange, "Before costs"), (net, blue, "After costs"), (same, green, "SPY at the same risk")):
            y = (curve / 1e4 - 1) * 100
            ax.plot(y.index.tz_localize(None), y, color=color, lw=1.4, label=f"{name}, {y.iloc[-1]:+.0f}%")
        dress(ax, f"{version}: cumulative P&L, % of starting account", percent=True)
        ax.legend(frameon=False, loc="upper left", fontsize=9)
    finish(figure, f"{NAME}_overview", "Trading the VIX futures curve through VIXY, 2011 to 2026")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["download", "build", "check", "charts"])
    {"download": download, "build": build, "check": check, "charts": charts}[parser.parse_args().step]()


if __name__ == "__main__":
    main()
