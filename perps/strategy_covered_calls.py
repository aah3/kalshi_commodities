"""Covered calls on SPY: 100 shares, one call sold. Rule: docs/perps/rules/strategy-covered-calls.md.

Uses quotes already owned. Needs ``strategy_vol_hedged implied``.

python -m perps.strategy_covered_calls download    XYLD, a real covered call fund, from Yahoo; free
python -m perps.strategy_covered_calls sales       every call that could be sold, and its weekly value
python -m perps.strategy_covered_calls build       tables, statistics and tearsheets
python -m perps.strategy_covered_calls charts
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import check_put_spreads as later, check_vol_direction as recent, clean, config, load, options as op, strategy_puts_collars as pc
from perps import strategy_vol_hedged as hedged, strategy_vol_regimes as vr, strategy_vol_selling as first, tearsheet
from perps.backtest import Result
from perps.download import _stamp, fetch
from perps.http import Client
from perps.rawstore import RawStore
from perps.stats import best_of_many, summary

NAME = "strategy_covered_calls"
STORE = load.CLEAN / "options" / "covered"
DELTAS, WEEKS = (0.50, 0.40, 0.30, 0.20, 0.10), (1, 2, 4, 8, 13)
MAIN = ((0.50, 4), (0.30, 4), (0.30, 1), (0.30, 13))
PERIODS = {"2013 to 2023": first.calendar, "2024 to 2026": later.calendar}
MISS, CALLED, TRIES = 0.05, 0.02, 211


def title(delta: float, weeks: int) -> str:
    return f"{delta:.2f} delta, {weeks} week{'s' if weeks > 1 else ''}"


def download() -> None:
    client, store, now = Client(), RawStore(config.DATA_DIR / "raw"), int(time.time())
    client.session.headers["User-Agent"] = "Mozilla/5.0"
    body = fetch(client, store, f"yahoo/XYLD/{_stamp(now)}", f"{config.YAHOO}/XYLD", {"period1": 0, "period2": now, "interval": "1d", "events": "div,split"})
    clean._write(clean.yahoo_frame(body), load.CLEAN / "funds" / "XYLD.parquet")


def prices() -> pd.DataFrame:
    """SPY by day as it traded: open, close, dividend on its ex-date, and the bill rate known the day before."""
    store = RawStore(config.DATA_DIR / "raw")
    r = json.loads(store.read(store.keys("yahoo/SPY/")[-1]))["chart"]["result"][0]
    day = lambda t: pd.to_datetime(pd.Series(t), unit="s", utc=True).dt.tz_convert(config.EASTERN).dt.tz_localize(None).dt.normalize()  # noqa: E731
    q = r["indicators"]["quote"][0]
    d = pd.DataFrame({"open": q["open"], "close": q["close"]}, dtype=float).set_index(pd.DatetimeIndex(day(r["timestamp"]))).dropna()
    d = d[~d.index.duplicated(keep="last")]
    paid = list(r["events"]["dividends"].values())
    d["dividend"] = pd.Series([x["amount"] for x in paid], index=pd.DatetimeIndex(day([x["date"] for x in paid])), dtype=float).reindex(d.index).fillna(0.0)
    bill = pd.read_parquet(load.CLEAN / "funds" / "IRX.parquet").set_index("date")["close"] / 100
    d["bill"] = bill.reindex(bill.index.union(d.index)).ffill().shift(1).reindex(d.index).fillna(0.0)
    return d


def expiry_for(day: pd.Timestamp, listed, days: pd.DatetimeIndex, weeks: int) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """The expiry to sell and the weekly date it ends on."""
    best = None
    for e in sorted(pd.DatetimeIndex(listed)):
        i, left = days.searchsorted(e, "right") - 1, (e - day).days
        if days[i] <= day or (e - days[i]).days > 1 or not 0.5 * 7 * weeks <= left <= 1.5 * 7 * weeks:
            continue
        miss = abs(left - 7 * weeks)
        if best is None or miss < best[0]:
            best = (miss, e, days[i])
    return best and best[1:]


def exercised(px: pd.DataFrame, strike: float, day: pd.Timestamp, until: pd.Timestamp, end: pd.Timestamp, vol: float) -> tuple[pd.Timestamp, float] | None:
    """First ex-dividend date after ``day``, to ``until``, with the call exercised the evening before, and what that costs a share."""
    inside = px[(px.index > day) & (px.index <= until)]
    for ex, row in inside[inside["dividend"] > 0].iterrows():
        before = px.index[px.index.searchsorted(ex) - 1]
        spot, left = px.at[before, "close"], (end - before).days / 365
        if before < day or spot <= strike:
            continue
        call = op.black(spot - row["dividend"], np.array([strike]), np.array([max(vol * np.sqrt(left), 1e-4)]), np.array([True]))[0][0]
        put = call - (spot - row["dividend"] - strike)
        if row["dividend"] > put + strike * px.at[ex, "bill"] * left:
            return ex, row["open"] + row["dividend"] - strike
    return None


def sell(day: pd.Timestamp, delta: float, weeks: int, days, quotes: dict, smiles: dict, px: pd.DataFrame) -> dict | None:
    """One call from sale to end: dollars a share, worth at each weekly date."""
    found = expiry_for(day, quotes[day]["expiry"].unique(), days, weeks) if day in quotes else None
    if found is None or (day, found[0]) not in smiles:
        return None
    expiry, end = found
    side = smiles[day, expiry]
    side = side[side["right"] == "C"]
    miss = (side["delta"].abs() - delta).abs()
    if side.empty or miss.min() > MISS:
        return None
    o = side.loc[miss.idxmin()]
    strike, vol = float(o["strike"]), float(o["iv"])
    if o["bid"] < o["ask"] / 2:
        return None
    mid, marks, early, guessed = float(o["bid"] + o["ask"]) / 2, [], None, 0
    for w in days[(days > day) & (days <= end)]:
        early = exercised(px, strike, marks[-1][0] if marks else day, w, end, vol)
        spot = px.at[w, "close"]
        if early:
            marks.append((w, early[1], "exercised early"))
            break
        if w == end:
            marks.append((w, max(spot - strike, 0.0), "called away" if spot > strike else "lapsed"))
            break
        s = smiles.get((w, expiry))
        s = s[s["strike"] == strike] if s is not None else None
        if s is not None and len(s):
            s = s.iloc[0]
            vol = float(s["iv"])
            worth = (s["bid"] + s["ask"]) / 2 + (0 if s["right"] == "C" else s["forward"] - strike)
        else:
            guessed += 1
            worth = op.black(spot, np.array([strike]), np.array([vol * np.sqrt((end - w).days / 365)]), np.array([True]))[0][0]
        marks.append((w, float(max(worth, spot - strike, 0.0)), "open"))
    return {"delta": delta, "weeks": weeks, "day": day, "expiry": expiry, "end": end, "closed": marks[-1][0], "strike": strike, "spot": float(px.at[day, "close"]), "iv": float(o["iv"]),
            "sold_delta": float(o["delta"]), "mid": mid, "bid": float(o["bid"]), "how": marks[-1][2], "paid": marks[-1][1], "guessed": guessed, "marks": [(d, x) for d, x, _ in marks]}


def sales_of(period: str) -> pd.DataFrame:
    days, px = PERIODS[period](), prices()
    if period == "2013 to 2023":
        quotes, smile = first.chains("SPY"), pd.read_parquet(hedged.IMPLIED / "SPY.parquet")
    else:
        q = pd.read_parquet(recent.CLEAN / "SPY.parquet").astype({"right": str, "bid": float, "ask": float})
        quotes, smile = dict(iter(q.groupby("day"))), hedged.smile(q, days)
    smiles = dict(iter(smile.groupby(["day", "expiry"])))
    rows = [sell(day, delta, weeks, days, quotes, smiles, px) for day in days for weeks in WEEKS for delta in DELTAS]
    return pd.DataFrame([r for r in rows if r]).assign(period=period)


def sales() -> None:
    with ProcessPoolExecutor(2) as pool:
        t = pd.concat(pool.map(sales_of, PERIODS), ignore_index=True)
    STORE.mkdir(parents=True, exist_ok=True)
    t["marks"] = [json.dumps([(str(d.date()), x) for d, x in m]) for m in t["marks"]]
    t.to_parquet(STORE / "sales.parquet", index=False)
    print(t.groupby(["period", "weeks", "delta"]).agg(sales=("day", "size"), guessed=("guessed", "sum"), left=("expiry", lambda e: ((e - t.loc[e.index, "day"]).dt.days / 7).mean()),
                                                      sold_delta=("sold_delta", "mean")).round(2).unstack().to_string())


def path(book: dict, days: pd.DatetimeIndex, spot: pd.Series, start: int, fill: str) -> tuple[pd.Series, list[dict]]:
    """Weekly gain of the sold calls, a share of SPY's price, one contract at a time from the ``start``-th week."""
    gain, held, until, taken = pd.Series(0.0, days), None, days[start], []
    fee = 0.0 if fill == "mid" else op.FEE
    value, i = 0.0, 0
    for before, day in zip(days, days[1:]):
        if held is None and before >= until and before in book:
            held, i = book[before], 0
            taken.append(held)
            value = held["mid"]
            gain[day] += (held[fill] - held["mid"] - fee) / spot[before]
        if held is not None:
            when, worth = held["marks"][i]
            assert when == day
            i += 1
            last = i == len(held["marks"])
            cost = CALLED if last and worth > 0 and fill != "mid" else 0.0
            gain[day] += (value - worth - cost) / spot[before]
            value = worth
            if last:
                held, until = None, held["end"]
    return gain.iloc[1:], taken


def average(t: pd.DataFrame, days: pd.DatetimeIndex, spot: pd.Series, weeks: int, fill: str) -> tuple[pd.Series, pd.DataFrame, list[dict]]:
    """Mean over every start week, each start alone, and the calls sold."""
    book = {r["day"]: r for r in t.to_dict("records")}
    runs = [path(book, days, spot, k, fill) for k in range(weeks)]
    each = pd.concat([g for g, _ in runs], axis=1)
    return each.mean(axis=1), each, [x for _, taken in runs for x in taken]


def verdict(r: pd.Series) -> str:
    if r["better_a_year"] <= 0:
        return "dropped"
    return "confirmed" if r["better_low95"] > 0 else "open"


def as_result(curve: pd.Series) -> Result:
    empty = pd.DataFrame(columns=["market", "time", "quantity", "mid", "fee", "spread", "slippage"]).astype({"time": "datetime64[ns, UTC]"})
    return Result(equity=curve, fills=empty, payments=empty[["market", "time"]].assign(paid=pd.Series(dtype=float)), price_moves=curve.iloc[-1] - 1e4, liquidations=0)


def read_sales() -> pd.DataFrame:
    t = pd.read_parquet(STORE / "sales.parquet")
    t["marks"] = [[(pd.Timestamp(d), x) for d, x in json.loads(m)] for m in t["marks"]]
    return t


def weekly(period: str) -> tuple[pd.DatetimeIndex, pd.Series, pd.Series]:
    """Weekly dates, SPY's price, and its return above bills."""
    days, px = PERIODS[period](), prices()
    spot = px["close"].reindex(days)
    return days, spot, vr.stamped(first.excess("SPY").reindex(days, method="ffill").pct_change()).iloc[1:]


def row(t: pd.DataFrame, period: str, delta: float, weeks: int) -> tuple[dict, dict]:
    days, spot, stock = weekly(period)
    t = t[(t["period"] == period) & (t["delta"] == delta) & (t["weeks"] == weeks)]
    call, each, taken = average(t, days, spot, weeks, "bid")
    free = average(t, days, spot, weeks, "mid")[0]
    call, free, begin = vr.stamped(call), vr.stamped(free), days[0].tz_localize("UTC") + pc.STAMP
    whole = stock + call
    size, same = pc.same_risk(whole, stock)
    gap = whole - same
    slope = np.cov(call, stock)[0, 1] / stock.var()
    rest = call - slope * stock
    curves = {"whole": pc.grow(whole, begin), "same": pc.grow(same, begin), "spy": pc.grow(stock, begin), "free": pc.grow(stock + free, begin)}
    a, b, s = (summary(curves[k]) for k in ("whole", "same", "spy"))
    better, quarter = pc.yearly(gap), gap.groupby(gap.index.tz_localize(None).to_period("Q")).sum()
    starts = [pc.grow(stock + vr.stamped(each[c]), begin).iloc[-1] / 1e4 - 1 for c in each]
    years, calls = len(stock) / 52, pd.DataFrame(taken)
    dollars = lambda x: float(x.sum()) * 100 / weeks / years  # noqa: E731
    out = {"period": period, "version": title(delta, weeks), "delta": delta, "weeks": weeks, "calls_a_start": len(calls) / weeks, "before_costs": curves["free"].iloc[-1] / 1e4 - 1,
           "total_return": a["total_return"], "return_a_year": a["return_a_year"], "volatility": whole.std() * np.sqrt(52), "sharpe": a["sharpe"], "sharpe_low95": a["sharpe_low95"], "sharpe_high95": a["sharpe_high95"],
           "worst_fall": a["worst_fall"], "spy_return": s["total_return"], "spy_sharpe": s["sharpe"], "spy_worst_fall": s["worst_fall"], "same_risk_size": size, "same_risk_return": b["total_return"],
           "same_risk_worst_fall": b["worst_fall"], "call_a_year": call.mean() * 52, "call_before_costs": free.mean() * 52, "better_a_year": better[0], "better_low95": better[1], "better_high95": better[2],
           "first_half": gap[gap.index <= first.MIDDLE].mean() * 52, "second_half": gap[gap.index > first.MIDDLE].mean() * 52, "without_best_quarter": quarter.sum() - quarter.max(),
           "beyond_a_year": rest.mean() * 52, "lowest_start": min(starts), "highest_start": max(starts), "lapsed_pct": (calls["how"] == "lapsed").mean() * 100,
           "exercised_early_pct": (calls["how"] == "exercised early").mean() * 100, "premium_pct_a_year": (calls["mid"] / calls["spot"]).sum() / weeks / years,
           "dollars_premium": dollars(calls["bid"]), "dollars_paid": -dollars(calls["paid"]), "dollars_costs": -dollars(op.FEE + CALLED * (calls["paid"] > 0)),
           "dollars_net": dollars(calls["bid"] - calls["paid"] - op.FEE - CALLED * (calls["paid"] > 0)), "dollars_spy": 100 * (spot.iloc[-1] - spot.iloc[0]) / years}
    return out, {**curves, "rest": rest, "call": call, "calls": calls, "stock": stock}


def build() -> None:
    t, rows, kept = read_sales(), [], {}
    for p in PERIODS:
        found = [row(t, p, d, n) for n in WEEKS for d in DELTAS]
        rows += [r for r, _ in found]
        kept |= {(p, r["delta"], r["weeks"]): k for r, k in found}
        if p == "2013 to 2023":
            chance = best_of_many(pd.DataFrame({i: k["rest"] for i, (_, k) in enumerate(found)}), tries=TRIES)
            for (r, _), c in zip(found, chance):
                r["chance_if_no_edge"] = c
                r["verdict"] = "passed" if c < 0.05 and min(r["first_half"], r["second_half"], r["without_best_quarter"]) > 0 and r["worst_fall"] >= r["same_risk_worst_fall"] else "failed"
        else:
            for r, _ in found:
                r["verdict"] = verdict(pd.Series(r))
        name = f"{NAME}_{p.replace(' to ', '_')}"
        tearsheet.save(name, f"Covered calls on SPY, {p}: cumulative P&L, share of starting account",
                       [tearsheet.Reading(title(*m), as_result(kept[p, *m]["whole"]), kept[p, *m]["whole"], lines={"SPY alone": kept[p, *m]["spy"], "SPY at the same risk": kept[p, *m]["same"]}) for m in MAIN], main="Covered call, after costs")
        page = tearsheet.PAGES / f"{name}-statistics.md"
        page.write_text("\n".join(x for x in page.read_text().split("\n") if not x.startswith(("| Turnover", "| Funding", "| Time in", "| Trades", "| Won", "| Average trade", "| Fees", "| Costs"))))
    table = pd.DataFrame(rows)
    save = lambda x, end, **k: x.round(4).to_csv(tearsheet.TABLES / f"{NAME}_{end}.csv", **({"index": False} | k))  # noqa: E731
    save(table, "build")
    whole = {title(*m): pd.concat([kept[p, *m]["whole"].pct_change().dropna() for p in PERIODS]) for m in MAIN}
    stock = pd.concat([kept[p, *MAIN[0]]["stock"] for p in PERIODS])
    fund = first.excess("XYLD")
    fund = pd.concat([vr.stamped(fund.reindex(c(), method="ffill").pct_change()).iloc[1:] for c in PERIODS.values()])
    all_ = pd.DataFrame({"SPY": stock, **whole, "XYLD fund": fund})
    all_.to_parquet(STORE / "weekly.parquet")
    years = (1 + all_.fillna(0)).groupby(all_.index.year).prod() - 1
    calls = pd.DataFrame({k: pd.concat([kept[p, *m]["call"] for p in PERIODS]) for m, k in zip(MAIN, whole)}) * 100
    by_week = calls.groupby(pd.cut(stock, [-1, -0.03, -0.01, 0.01, 0.03, 1], labels=["SPY down over 3%", "down 1 to 3%", "within 1%", "up 1 to 3%", "up over 3%"]), observed=True).agg(["mean"])
    by_week.columns = [c[0] for c in by_week]
    by_week.insert(0, "weeks", stock.groupby(pd.cut(stock, [-1, -0.03, -0.01, 0.01, 0.03, 1], labels=by_week.index), observed=True).size())
    both = all_.dropna()
    funds = pd.DataFrame([{"held": k, "from": both.index[0].date(), **{a: b for a, b in summary(pc.grow(both[k], both.index[0] - pd.Timedelta(days=7))).items()}, "volatility": both[k].std() * np.sqrt(52)}
                          for k in ("SPY", title(*MAIN[0]), "XYLD fund")])
    level = pd.read_parquet(load.CLEAN / "funds" / "VIX.parquet").set_index("date")["close"]
    level.index = pd.DatetimeIndex(level.index).tz_localize(None)
    vol = []
    for d, n in MAIN:
        g = t[(t["delta"] == d) & (t["weeks"] == n)].copy()
        g["vix"] = [level[level.index < x].iloc[-1] for x in g["day"]]
        cuts = g.loc[g["period"] == "2013 to 2023", "vix"].quantile([1 / 3, 2 / 3]).to_numpy()
        px = prices()["close"]
        g["net"] = (g["bid"] - op.FEE - g["paid"] - CALLED * (g["paid"] > 0)) / g["spot"] * 100
        g["beyond"] = g["net"] + g["sold_delta"] * (px.reindex(g["closed"]).to_numpy() / g["spot"].to_numpy() - 1) * 100
        g["group"] = np.where(g["vix"] < cuts[0], f"VIX below {cuts[0]:.0f}", np.where(g["vix"] < cuts[1], f"VIX {cuts[0]:.0f} to {cuts[1]:.0f}", f"VIX above {cuts[1]:.0f}"))
        for p, h in (("2013 to 2023", g[g["period"] == "2013 to 2023"]), ("2024 to 2026", g[g["period"] == "2024 to 2026"])):
            for name, x in h.groupby("group"):
                vol.append({"period": p, "version": title(d, n), "group": name, "calls": len(x), "lapsed_pct": (x["how"] == "lapsed").mean() * 100, "premium_pct": (x["bid"] / x["spot"]).mean() * 100,
                            "net_pct": x["net"].mean(), "beyond_shares_pct": x["beyond"].mean()})
    save(years, "years", index_label="year", index=True), save(by_week, "by_week", index=True, index_label="spy_week"), save(funds, "fund"), save(pd.DataFrame(vol), "by_vix")
    main = table[[(d, n) in MAIN for d, n in zip(table["delta"], table["weeks"])]]
    print(main.T.to_string(), years.round(3).to_string(), by_week.round(3).to_string(), funds.to_string(), pd.DataFrame(vol).round(3).to_string(), sep="\n\n")
    for column in ("total_return", "sharpe", "better_a_year", "beyond_a_year", "call_a_year", "chance_if_no_edge", "exercised_early_pct"):
        print(column, table.pivot(index=["period", "weeks"], columns="delta", values=column).round(4).to_string(), sep="\n")
    print(table.groupby("period")["verdict"].value_counts())


def charts() -> None:
    """P&L over both periods, dollars by strike, and the gain at the same risk for all 25."""
    import matplotlib.pyplot as plt

    r, t = pd.read_parquet(STORE / "weekly.parquet"), pd.read_csv(tearsheet.TABLES / f"{NAME}_build.csv")
    figure = plt.figure(figsize=(12, 13), facecolor=tearsheet.SURFACE)
    grid = figure.add_gridspec(3, 2, height_ratios=(3, 2.2, 2))
    top = figure.add_subplot(grid[0, :])
    shown = {"SPY": tearsheet.INK, title(0.50, 4): tearsheet.SERIES[1], title(0.30, 4): tearsheet.SERIES[0], title(0.30, 13): tearsheet.SERIES[2]}
    for name, color in shown.items():
        y = ((1 + r[name]).cumprod() - 1) * 100
        top.plot(y.index.tz_localize(None), y, color=color, lw=1.6, label=f"{'SPY alone' if name == 'SPY' else 'Calls at ' + name}, {y.iloc[-1]:+.0f}%")
    top.axvline(pd.Timestamp("2024-01-01"), color="#808080", lw=1, ls=(0, (4, 3)))
    vr.dress(top, "Cumulative P&L after costs, % of starting account. Dashed line: 2024", percent=True)
    top.legend(frameon=False, loc="upper left", fontsize=9)
    for j, p in enumerate(PERIODS):
        d = t[(t["period"] == p) & (t["weeks"] == 4)].sort_values("delta", ascending=False)
        ax, x = figure.add_subplot(grid[1, j]), np.arange(len(d))
        for i, (column, label, color) in enumerate((("dollars_premium", "Premium taken in", tearsheet.SERIES[0]), ("dollars_paid", "Paid out when SPY passed the strike", tearsheet.SERIES[1]), ("dollars_net", "Net, after costs", tearsheet.INK))):
            ax.bar(x + (i - 1) * 0.27, d[column] / 1000, 0.25, color=color, label=label)
        ax.set_xticks(x, [f"{v:.2f}" for v in d["delta"]])
        ax.set_xlabel("Delta of the call sold")
        vr.dress(ax, f"{p}: $ thousand a year on 100 shares, 4-week calls")
        ax.axhline(0, color="#b0b0b0", lw=1, zorder=1)
        ax.margins(y=0.25)
        ax.legend(frameon=False, loc="upper right", fontsize=8)
        ax = figure.add_subplot(grid[2, j])
        m = t[t["period"] == p].pivot(index="weeks", columns="delta", values="better_a_year")[sorted(DELTAS, reverse=True)] * 100
        ax.imshow(m, cmap="RdBu", vmin=-3.5, vmax=3.5, aspect="auto", alpha=0.75)
        for a in range(m.shape[0]):
            for b in range(m.shape[1]):
                ax.text(b, a, f"{m.iat[a, b]:+.1f}", ha="center", va="center", color=tearsheet.INK)
        ax.set_xticks(range(m.shape[1]), [f"{v:.2f}" for v in m.columns])
        ax.set_yticks(range(m.shape[0]), [f"{v} week{'s' if v > 1 else ''}" for v in m.index])
        ax.set_xlabel("Delta of the call sold")
        vr.dress(ax, f"{p}: gain a year over SPY at the same risk, points")
        ax.grid(False)
    vr.finish(figure, f"{NAME}_overview", "Covered calls on SPY, 2013 to 2026")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["download", "sales", "build", "charts"])
    {"download": download, "sales": sales, "build": build, "charts": charts}[parser.parse_args().step]()


if __name__ == "__main__":
    main()
