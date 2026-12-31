"""Selling corn and soybean option volatility with a daily futures hedge. Rule: docs/perps/rules/strategy-grain-vol.md.

Needs ``perps.grain_options`` bought and cleaned.

python -m perps.strategy_grain_vol trades    every package sold, week by week
python -m perps.strategy_grain_vol build     tables, statistics and tearsheet
python -m perps.strategy_grain_vol charts
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from perps import grain_options as go, options as op, strategy_covered_calls as cc, strategy_vol_hedged as hedged, strategy_vol_regimes as vr, tearsheet
from perps.stats import best_of_many, by_period, part, summary, weekly_range

NAME = "strategy_grain_vol"
STORE = go.CLEAN
KINDS = {"straddle": "Straddles", "protected": "Straddles, crash protection", "strip": "All out-of-the-money options", "report": "Straddles over crop reports"}
FEE, TICK = 2.5 / go.MULTIPLIER, 0.25  # cents a bushel: $2.50 a contract, and one tick on futures
WING, WING_MISS = 0.05, 0.05
REPORT_SHORTEST = 7
MIDDLE = pd.Timestamp("2017-03-17", tz="UTC")
TRIES = 4


def legs_of(kind: str, t: pd.DataFrame, s: pd.DataFrame, f: float) -> list[tuple[str, float, float]] | None:
    """(right, strike, amount): below zero is sold. Every package sells options on two futures in all."""
    if kind == "strip":
        s = s[(s["delta"].abs() >= WING) & (s["bid"] >= s["ask"] / 2)].sort_values("strike")
        if len(s) < 4 or s["right"].nunique() < 2:
            return None
        k = s["strike"].to_numpy(dtype=float)
        weight = np.gradient(k) / k**2
        return [(r, x, -2 * w) for r, x, w in zip(s["right"], k, weight / weight.sum())]
    both = t[(t["bid"] > 0).all(axis=1) & t["ask"].notna().all(axis=1)].index.to_numpy(dtype=float)
    if not len(both):
        return None
    k = float(both[np.argmin(np.abs(both - f))])
    if abs(k / f - 1) > 0.03:
        return None
    legs = [("C", k, -1.0), ("P", k, -1.0)]
    if kind == "protected":
        for right in "CP":
            rows = s[(s["right"] == right) & ((s["strike"] > k) if right == "C" else (s["strike"] < k))]
            miss = (rows["delta"].abs() - WING).abs()
            if rows.empty or miss.min() > WING_MISS:
                return None
            legs.append((right, float(rows.at[miss.idxmin(), "strike"]), 1.0))
    return legs


def price(t: pd.DataFrame, right: str, k: float) -> tuple[float, float]:
    if k not in t.index or ("bid", right) not in t.columns:
        return np.nan, np.nan
    return t.at[k, ("bid", right)], t.at[k, ("ask", right)]


def follow(legs: list, day: pd.Timestamp, f: float, expiry: pd.Timestamp, end: pd.Timestamp, dates: list, look, future: pd.Series) -> dict | None:
    """Gain before costs, and costs, up to each of ``dates``, in cents. None if an opening quote is bad.

    look(day) gives (quotes by strike, implied forward, {strike: yearly volatility}). ``end`` before ``expiry`` buys the package back.
    """
    opening = 0.0
    value = 0.0
    t, _, vols = look(day)
    for right, k, n in legs:
        bid, ask = price(t, right, k)
        if not (bid > 0 and ask >= bid) or (n < 0 and bid < ask / 2) or k not in vols:
            return None
        value += n * (bid + ask) / 2
        opening += abs(n) * ((ask - bid) / 2 + FEE)
    right, strike, amount = (np.array(x) for x in zip(*legs))
    call, known, held, level, replaced = right == "C", dict(vols), 0.0, f, 0

    def target(price_now: float, now: pd.Timestamp) -> float:
        years = max((expiry - now).days, 0) / 365
        iv = np.array([known[k] for k in strike])
        return -float((amount * op.black(price_now, strike, np.maximum(iv * np.sqrt(years), 1e-4), call)[1]).sum())

    shares = target(f, day)
    cost, gain, held = opening + abs(shares) * (TICK + FEE), 0.0, shares
    settled = future[(future.index >= day) & (future.index <= end)].dropna()
    gains, costs, last = [], [], value
    for d in dates:
        final = d == dates[-1]
        early = final and end < expiry  # bought back during the session, before the settlement
        steps = settled[(settled.index <= d) & ((settled.index < d) | (not early))]
        settled = settled[settled.index > d]
        for now, x in steps.items():
            gain += held * (x - level)
            level = x
            if now < end:
                new = target(x, now)
                cost += abs(new - held) * (TICK + FEE)
                held = new
        if final and not early:
            last = sum(n * op.worth(r, k, level) for r, k, n in legs)
            cost += sum(abs(n) * (TICK + FEE) for r, k, n in legs if op.worth(r, k, level) > 0) + abs(held) * (TICK + FEE)
        else:
            t, g, vols = look(d)
            g = g if g == g else future.asof(d)
            if early:
                gain += held * (g - level)
                cost += abs(held) * (TICK + FEE)
                level = g
            known |= {k: vols[k] for k in set(strike) if k in vols}
            last, years = 0.0, max((expiry - d).days, 0) / 365
            for r, k, n in legs:
                bid, ask = price(t, r, k)
                if not (ask > 0 and ask <= max(3 * max(bid if bid == bid else 0, 0), 2.0)):
                    replaced += 1
                    mid = float(op.black(g, np.array([k]), np.maximum(known[k] * np.sqrt(np.array([years])), 1e-4), np.array([r == "C"]))[0][0])
                    half = 0.05 * mid + TICK / 2
                else:
                    bid = bid if bid > 0 else 0.0
                    mid, half = (bid + ask) / 2, (ask - bid) / 2
                last += n * mid
                if early:
                    cost += abs(n) * (half + FEE)
        gains.append(last - value + gain)
        costs.append(cost)
    return {"gain": gains, "cost": costs, "replaced": replaced}


def market_trades(market: str) -> tuple[list[dict], dict]:
    q = pd.read_parquet(go.CLEAN / "quotes.parquet").astype({"right": str})
    q = q[q["market"] == market]
    # Prices below zero or crossed are errors.
    q = q[(q["ask"] > 0) & ~(q["bid"] > q["ask"])].assign(bid=lambda x: x["bid"].fillna(0.0))
    days, prices = go.sessions(), go.settlements(market)
    smiles = {k: g for k, g in hedged.smile(q, days).groupby(["day", "expiry"])}
    chains, months, tables = dict(iter(q.groupby("day"))), q.drop_duplicates("expiry").set_index("expiry")["month"], {}
    weekly, out, skipped = go.weekly(), [], {}

    def look(expiry):
        def one(day):
            if (day, expiry) not in tables:
                t = op.table(chains[day], expiry) if day in chains else pd.DataFrame()
                s = smiles.get((day, expiry))
                tables[day, expiry] = (t, np.nan if s is None else float(s["forward"].iloc[0]), {} if s is None else dict(zip(s["strike"], s["iv"])))
            return tables[day, expiry]
        return one

    def sell(kind, day, expiry, end, dates):
        s = smiles.get((day, expiry))
        t, f, _ = look(expiry)(day)
        legs = legs_of(kind, t, s, f) if s is not None else None
        future = prices[go.underlying(market, pd.Period(months[expiry]))]
        done = follow(legs, day, f, expiry, end, dates, look(expiry), future) if legs else None
        if done is None:
            skipped[KINDS[kind]] = skipped.get(KINDS[kind], 0) + 1
            return
        near = s.loc[(s["strike"] - f).abs().idxmin()]
        real = np.log(future[(future.index >= day) & (future.index <= end)].dropna()).diff().dropna()
        out.append({"market": market, "kind": kind, "day": day, "expiry": expiry, "spot": f, "legs": len(legs), "iv": near["iv"],
                    "realised": np.sqrt((real**2).mean() * 252) if len(real) > 5 else np.nan, "dates": dates, **done})

    for day in weekly:
        if day not in chains:
            skipped["no quotes"] = skipped.get("no quotes", 0) + 1
            continue
        found = op.expiry_for(day, chains[day]["expiry"].unique(), days)
        if found is None or found[0] >= go.END:
            continue
        dates = [*weekly[(weekly > day) & (weekly < found[0])], found[0]]
        for kind in ("straddle", "protected", "strip"):
            sell(kind, day, found[0], found[0], dates)
    for before, day in go.reports().itertuples(index=False):
        if before not in chains or day not in chains:
            continue
        listed = pd.DatetimeIndex(sorted(chains[before]["expiry"].unique()))
        listed = listed[(listed - before).days >= REPORT_SHORTEST]
        if len(listed):
            sell("report", before, listed[0], day, [day])
    return out, skipped


def trades() -> None:
    done = {m: market_trades(m) for m in go.MARKETS}
    t = pd.DataFrame([x for v in done.values() for x in v[0]])
    t["dates"] = [json.dumps([f"{d:%Y-%m-%d}" for d in x]) for x in t["dates"]]
    t.to_parquet(STORE / "trades.parquet", index=False)
    skipped = pd.DataFrame({m: v[1] for m, v in done.items()}).fillna(0).astype(int)
    skipped.to_csv(tearsheet.TABLES / f"{NAME}_skipped.csv", index_label="package")
    print(t.groupby(["market", "kind"]).agg(sales=("day", "size"), replaced=("replaced", "sum")), skipped)


def account(t: pd.DataFrame, costs: float, grid: pd.DatetimeIndex) -> pd.Series:
    """Weekly return of the account. Sales by the week: each 1/4.35 of it, half a market. Reports: half a market each time."""
    r = pd.Series(0.0, grid)
    for x in t.itertuples():
        size = 0.5 / x.spot / (1.0 if x.kind == "report" else op.WEEKS_OPEN)
        path = np.r_[0.0, np.array(x.gain) - costs * np.array(x.cost)]
        for d, change in zip(x.dates, np.diff(path)):
            r[d] += size * change
    return r


def curve_of(r: pd.Series) -> pd.Series:
    c = 1e4 * (1 + r).cumprod()
    c.index = c.index.tz_localize("UTC") + pd.Timedelta(hours=20)
    return c


def markets_move(grid: pd.DatetimeIndex) -> pd.Series:
    """Average move of the nearest corn and soybean futures at least 45 days from delivery, between dates."""
    out = []
    for m in go.MARKETS:
        p = go.settlements(m).ffill()
        total = pd.Series(0.0, grid)
        for a, b in zip(grid[:-1], grid[1:]):
            c = next(x for x in p.columns if pd.Timestamp(x + "-01") >= a + pd.Timedelta(days=45) and p[x].get(a, np.nan) == p[x].get(a, np.nan))
            total[b] = p[c].get(b, np.nan) / p[c][a] - 1
        out.append(total)
    return pd.concat(out, axis=1).mean(axis=1)


def beyond(r: pd.Series, x: pd.Series) -> dict:
    """What is left after the futures' own moves."""
    d = pd.DataFrame({"r": r, "x": x}).dropna()
    slope = np.cov(d["r"], d["x"])[0, 1] / d["x"].var()
    left = (d["r"] - slope * d["x"]).rename("left").rename_axis("time").reset_index()
    left["time"] = left["time"].dt.tz_localize("UTC")
    low, high = weekly_range(left, "time", "left")
    a_year = len(d) / ((d.index[-1] - d.index[0]).days / 365.25)
    return {"slope": slope, "beyond_a_year": left["left"].mean() * a_year, "beyond_low95": low * a_year, "beyond_high95": high * a_year}


def read() -> pd.DataFrame:
    t = pd.read_parquet(STORE / "trades.parquet")
    t["dates"] = [[pd.Timestamp(d) for d in json.loads(x)] for x in t["dates"]]
    t["before"] = [g[-1] / s * 100 for g, s in zip(t["gain"], t["spot"])]
    t["after"] = [(g[-1] - c[-1]) / s * 100 for g, c, s in zip(t["gain"], t["cost"], t["spot"])]
    return t


def build() -> None:
    t, rows, sheets, daily = read(), [], [], {}
    for kind, title in KINDS.items():
        d = t[t["kind"] == kind]
        weekly = go.weekly()
        days = pd.DatetimeIndex(sorted({x for v in d["dates"] for x in v} | {d["day"].min()})) if kind == "report" else weekly
        grid = days[days >= d["day"].min()]
        r = {c: account(d, c, grid) for c in (0.0, 0.5, 1.0, 1.5)}
        curves = {c: curve_of(x) for c, x in r.items()}
        main, base, free = curves[1.0], summary(curves[1.0]), summary(curves[0.0])
        moves = markets_move(grid)
        rows.append({"reading": title, "sales": len(d), "before_costs": free["total_return"], "before_sharpe": free["sharpe"],
                     "before_low95": free["sharpe_low95"], "before_high95": free["sharpe_high95"], "half_costs": curves[0.5].iloc[-1] / 1e4 - 1,
                     **{k: base[k] for k in ("total_return", "return_a_year", "sharpe", "sharpe_low95", "sharpe_high95", "worst_fall")},
                     "first_half": part(main, None, MIDDLE).iloc[-1] / main.iloc[0] - 1, "second_half": main.iloc[-1] / part(main, None, MIDDLE).iloc[-1] - 1,
                     "return_1.5x_costs": curves[1.5].iloc[-1] / 1e4 - 1, "without_best_quarter": (1 + base["total_return"]) / (1 + by_period(main, "Q").max()) - 1,
                     "worst_week": r[1.0].min(), "worst_week_on": r[1.0].idxmin().date(), **beyond(r[1.0], moves),
                     "won_pct": (d["after"] > 0).mean() * 100, "average_pct": d["after"].mean(), "average_before_pct": d["before"].mean(), "worst_pct": d["after"].min()})
        daily[title] = r[1.0]
        sheets.append(tearsheet.Reading(title, cc.as_result(main), main, lines={"Half the costs": curves[0.5], "Before all costs": curves[0.0]}))
    table = pd.DataFrame(rows)
    every = pd.DataFrame(daily).fillna(0.0)
    every.index = every.index.tz_localize("UTC")
    table["chance_if_no_edge"] = best_of_many(every, tries=TRIES).to_numpy()
    table["passed"] = ((table["chance_if_no_edge"] < 0.05) & (table["first_half"] > 0) & (table["second_half"] > 0) & (table["return_1.5x_costs"] > 0)
                       & (table["without_best_quarter"] > 0) & (table["beyond_low95"] > 0) & (table["worst_fall"] > -0.5))
    s = t[t["kind"] != "report"].assign(year=lambda x: x["day"].dt.year, month=lambda x: x["day"].dt.month,
                                        level=lambda x: x.groupby(["market", "kind"])["iv"].transform(lambda v: pd.qcut(v, 3, labels=["low", "middle", "high"]).astype(str)))
    figures = {"iv": ("iv", "mean"), "realised": ("realised", "mean"), "sales": ("day", "size"), "before_pct": ("before", "mean"), "after_pct": ("after", "mean"), "worst_pct": ("after", "min")}
    groups = {"market": t, "month": s, "year": s, "level": s}
    for by, frame in groups.items():
        keys = ["kind", "market"] if by == "market" else ["kind", by]
        frame.groupby(keys).agg(**figures).reset_index().round(4).to_csv(tearsheet.TABLES / f"{NAME}_{by}.csv", index=False)
        print(frame.groupby(keys).agg(**figures).round(3).to_string())
    table.round(4).to_csv(tearsheet.TABLES / f"{NAME}_build.csv", index=False)
    every.to_parquet(STORE / "returns.parquet")
    tearsheet.save(NAME, "Selling corn and soybean volatility, June 2010 to 2023: cumulative P&L, share of starting account", sheets, main="After all costs")
    page = tearsheet.PAGES / f"{NAME}-statistics.md"
    page.write_text("\n".join(x for x in page.read_text().split("\n") if not x.startswith(("| Turnover", "| Funding", "| Time in", "| Trades", "| Won", "| Average", "| Winning", "| Profit factor", "| Median days", "| Fees", "| Costs"))))
    print(table.T.to_string())


def charts() -> None:
    """Where the premium goes, implied against realised volatility by month, and the P&L."""
    import matplotlib.pyplot as plt

    t, r = read(), pd.read_parquet(STORE / "returns.parquet")
    blue, orange, green = tearsheet.SERIES
    figure = plt.figure(figsize=(12, 10), facecolor=tearsheet.SURFACE)
    grid = figure.add_gridspec(2, 2, height_ratios=(1, 1.25))
    ax = figure.add_subplot(grid[0, 0])
    for i, (m, name) in enumerate((("ZC", "Corn"), ("ZS", "Soybeans"))):
        for j, kind in enumerate(("straddle", "report")):
            d = t[(t["market"] == m) & (t["kind"] == kind)]
            for k, (column, color) in enumerate((("before", blue), ("after", orange))):
                at = i * 2 + j + k * 0.38 - 0.19
                bar = ax.bar(at, d[column].mean(), 0.34, color=color, label=("Before costs", "After costs")[k] if i + j == 0 else None)
                ax.bar_label(bar, [f"{d[column].mean():+.2f}"], padding=2, fontsize=9, color=tearsheet.INK)
    ax.set_xticks(range(4), ["Corn,\nmonthly", "Corn,\ncrop reports", "Soybeans,\nmonthly", "Soybeans,\ncrop reports"], fontsize=9)
    vr.dress(ax, "Average straddle sold, % of the future's price")
    ax.axhline(0, color="#b0b0b0", lw=1, zorder=1)
    ax.margins(y=0.2)
    ax.legend(frameon=False, fontsize=9, loc="upper right")
    ax = figure.add_subplot(grid[0, 1])
    d = t[t["kind"] == "straddle"]
    by = d.groupby(d["day"].dt.month)[["iv", "realised"]].mean() * 100
    for column, color, label in (("iv", blue, "Implied when sold"), ("realised", orange, "What followed")):
        ax.plot(by.index, by[column], color=color, lw=2, marker="o", ms=5, label=label)
    ax.set_xticks(range(1, 13), list("JFMAMJJASOND"))
    ax.set_ylim(0, None)
    vr.dress(ax, "Yearly volatility by month of sale, %")
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    ax = figure.add_subplot(grid[1, :])
    for title, color in zip(r.columns, (blue, orange, green, tearsheet.INK)):
        y = ((1 + r[title]).cumprod() - 1) * 100
        ax.plot(y.index.tz_localize(None), y, color=color, lw=1.6, label=f"{title}, {y.iloc[-1]:+.0f}%")
    vr.dress(ax, "Cumulative P&L after costs, % of the account", percent=True)
    ax.legend(frameon=False, loc="upper left", fontsize=9, ncols=2)
    ax.margins(y=0.2)
    vr.finish(figure, f"{NAME}_overview", "Selling corn and soybean volatility, hedged daily, June 2010 to 2023")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["trades", "build", "charts"])
    {"trades": trades, "build": build, "charts": charts}[parser.parse_args().step]()


if __name__ == "__main__":
    main()
