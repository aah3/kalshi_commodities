"""Selling puts, and collars, on share ETFs against holding the ETFs. Rule: docs/perps/rules/strategy-puts-collars.md.

Needs the option quotes and ``python -m perps.strategy_vol_hedged implied``. Nothing is downloaded.

python -m perps.strategy_puts_collars      2013 to 2023; tables, statistics and chart
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import options as op, strategy_vol_hedged as hedged, strategy_vol_selling as first, tearsheet, vol_shock
from perps.backtest import Result
from perps.stats import best_of_many, by_period, part, summary, weekly_range
from perps.study_vol_shock import market

NAME = "strategy_puts_collars"
MARKETS = {"SPY": "S&P 500", "QQQ": "Nasdaq-100", "IWM": "Russell 2000"}
READINGS = [("put", False), ("put", True), ("collar", False), ("collar", True)]
DELTA, MISS, TRIES, SPIKE_DAYS = 0.25, 0.05, 18, 5
STAMP = pd.Timedelta(hours=20)


def spikes(d: pd.DataFrame) -> pd.Series:
    """Days, by date, on which the price fell and volatility jumped."""
    hit = (vol_shock.surprise(np.log(d["price"]).diff()) <= vol_shock.FALL) & (vol_shock.surprise(np.log(d["vol"]).diff()) >= vol_shock.JUMP)
    hit.index = hit.index.tz_localize(None).normalize()
    return hit


def after_spike(hit: pd.Series, day: pd.Timestamp) -> bool:
    return bool(hit[hit.index < day].iloc[-SPIKE_DAYS:].any())


def legs_for(kind: str, t: pd.DataFrame, f: float, strikes: pd.DataFrame) -> list[tuple[str, float, int]] | None:
    if kind == "put":
        return [("P", float(t.index[np.argmin(np.abs(t.index.to_numpy() - f))]), -1)]
    legs = []
    for right, side in (("P", 1), ("C", -1)):
        rows = strikes[strikes["right"] == right]
        miss = (rows["delta"].abs() - DELTA).abs()
        if rows.empty or miss.min() > MISS:
            return None
        legs.append((right, float(rows.at[miss.idxmin(), "strike"]), side))
    return legs


def packages(symbol: str) -> tuple[list[dict], dict]:
    days, quotes, index = first.calendar(), first.chains(symbol), first.excess(symbol)
    strikes = dict(iter(pd.read_parquet(hedged.IMPLIED / f"{symbol}.parquet").groupby(["day", "expiry"])))
    hit, out, skipped = spikes(market(MARKETS[symbol])), [], {}
    for day in days:
        found = op.expiry_for(day, quotes[day]["expiry"].unique(), days)
        if found is None or (day, found[0]) not in strikes:
            skipped["no expiry"] = skipped.get("no expiry", 0) + 1
            continue
        t = op.table(quotes[day], found[0])
        f = op.forward(t)
        for kind in ("put", "collar"):
            legs = legs_for(kind, t, f, strikes[day, found[0]])
            quoted = [(t.at[k, ("bid", r)], t.at[k, ("ask", r)], s) for r, k, s in legs or []]
            if not quoted or any(not (b > 0 and a >= b) or (s < 0 and b < a / 2) for b, a, s in quoted):
                skipped[kind] = skipped.get(kind, 0) + 1
                continue
            sale = op.Sale(symbol, day, *found, legs, f, sum(-s * (b + a) / 2 for b, a, s in quoted), sum(-s * (b if s < 0 else a) for b, a, s in quoted))
            marks, spot, last, replaced = [], f, day, 0
            for w in days[(days > day) & (days <= sale.close)]:
                later = op.table(quotes[w], sale.expiry)
                seen = op.forward(later)
                spot, last = seen if seen == seen else spot * index[w] / index[last], w
                mid, paid, bad = op.value(sale, later, spot, w == sale.close)
                replaced += bad
                marks.append({"day": w, "mid": mid, "paid": paid, "hedge": 0.0, "hedge_cost": 0.0})
            out.append({"market": symbol, "bucket": kind, "kind": kind, "day": day, "close": sale.close, "legs": legs, "spot": f, "credit_mid": sale.mid,
                        "credit": sale.credit, "marks": marks, "replaced": replaced, "spike": after_spike(hit, day)})
    return out, skipped


def only_spikes(sales: list[dict]) -> list[dict]:
    """Packages after a spike, one at a time in each ETF."""
    out, busy = [], {}
    for s in sorted(sales, key=lambda s: (s["day"], s["market"])):
        if s["spike"] and s["day"] >= busy.get(s["market"], s["day"]):
            out.append(s)
            busy[s["market"]] = s["close"]
    return out


def simulate(sales: list[dict], share: float, etfs: pd.DataFrame | None, prices: pd.DataFrame, costs: float = 1.0) -> tuple[Result, pd.DataFrame]:
    """Weekly account from $10,000. ``share``: part of an ETF's third traded at each sale.

    etfs: weekly returns above bills of the ETFs held at 1x next to the options, or None.
    """
    opened: dict = {}
    for s in sales:
        opened.setdefault(s["day"], []).append(s)
    cash, book, equity, fills, trades, flows = 10_000.0, [], {}, [], [], []
    held = pd.Series(0.0, index=prices.columns)  # shares
    before = None
    for day in first.calendar():
        if etfs is not None and before is not None:
            gain = float((held * prices.loc[before] * etfs.loc[day]).sum())
            cash += gain
            flows.append(("ETFs", day, -gain))
        now = 0.0
        for b in book:
            m, u = b["weekly"][day], b["units"]
            if day == b["close"]:
                spread, fee = (m["paid"] - m["mid"]) * costs, len(b["legs"]) * op.FEE * costs
                cash -= u * (m["mid"] + spread + fee)
                fills.append((b["id"], day, u, m["mid"], u * fee, u * spread))
                trades.append({"market": b["market"], "opened": b["day"], "result_pct": hedged.results(b, costs, False) / b["spot"] * 100})
            else:
                now += u * m["mid"]
        book = [b for b in book if day != b["close"]]
        worth = cash - now
        for s in opened.get(day, []):
            u = worth / len(MARKETS) * share / s["spot"]
            spread, fee = (s["credit_mid"] - s["credit"]) * costs, len(s["legs"]) * op.FEE * costs
            cash += u * (s["credit_mid"] - spread - fee)
            now += u * s["credit_mid"]
            name = f"{s['market']} {day:%Y-%m-%d}"
            fills.append((name, day, -u, s["credit_mid"], u * fee, u * spread))
            book.append({**s, "units": u, "id": name, "weekly": {m["day"]: m for m in s["marks"]}})
        if etfs is not None:
            goal = worth / len(MARKETS) / prices.loc[day]
            paid = float((goal - held).abs().sum()) * hedged.SHARE_COST * costs
            cash -= paid
            flows.append(("ETFs", day, paid))
            held = goal
        equity[day] = cash - now
        before = day
    curve = pd.Series(equity)
    curve.index = curve.index.tz_localize("UTC") + STAMP
    frame = pd.DataFrame(fills, columns=["market", "time", "quantity", "mid", "fee", "spread"]).assign(slippage=0.0)
    paid = pd.DataFrame(flows, columns=["market", "time", "paid"]).astype({"time": "datetime64[ns]", "paid": float})
    for x in (frame, paid):
        x["time"] = x["time"].dt.tz_localize("UTC") + STAMP
    return Result(equity=curve, fills=frame, payments=paid, price_moves=cash - 1e4, liquidations=0), pd.DataFrame(trades)


def same_risk(r: pd.Series, etf: pd.Series) -> tuple[float, pd.Series]:
    """Size of the ETF holding with the strategy's volatility, and its weekly returns."""
    both = pd.concat([r, etf], axis=1, join="inner")
    size = float(both.iloc[:, 0].std() / both.iloc[:, 1].std())
    return size, size * both.iloc[:, 1]


def yearly(x: pd.Series) -> tuple[float, float, float]:
    low, high = weekly_range(x.rename("x").rename_axis("time").reset_index(), "time", "x")
    return x.mean() * 52, low * 52, high * 52


def grow(r: pd.Series, begin: pd.Timestamp) -> pd.Series:
    return 1e4 * pd.concat([pd.Series([1.0], index=[begin]), (1 + r).cumprod()])


def build() -> None:
    with ProcessPoolExecutor(3) as pool:
        done = dict(zip(MARKETS, pool.map(packages, MARKETS), strict=True))
    sales = [x for v in done.values() for x in v[0]]
    days = first.calendar()
    prices = pd.DataFrame({m: pd.Series({x["day"]: x["spot"] for x in done[m][0]}) for m in MARKETS}).reindex(days).ffill().bfill()
    etfs = pd.DataFrame({m: first.excess(m).reindex(days, method="ffill").pct_change() for m in MARKETS})
    mix = etfs.mean(axis=1).dropna()
    mix.index = mix.index.tz_localize("UTC") + STAMP
    rows, sheets, gaps = [], [], {}
    for kind, spike in READINGS:
        title = ("Selling puts" if kind == "put" else "Collars") + (", only after spikes" if spike else ", every week")
        chosen = [x for x in sales if x["kind"] == kind and x["close"] < first.END]
        chosen = only_spikes(chosen) if spike else chosen
        runs = {c: simulate(chosen, 1.0 if spike else 1 / op.WEEKS_OPEN, etfs if kind == "collar" else None, prices, c) for c in (0.0, 0.5, 1.0, 1.5)}
        begin = runs[1.0][0].equity.index[0]
        curves = {c: r.equity for c, (r, _) in runs.items()}
        gap, sizes, holds = {}, {}, {}
        for c, curve in curves.items():
            r = curve.pct_change().dropna()
            sizes[c], holds[c] = same_risk(r, mix)
            gap[c] = r - holds[c]
        curve, trades = curves[1.0], runs[1.0][1]
        base, free, holding = summary(curve), summary(curves[0.0]), grow(holds[1.0], begin)
        hold = summary(holding)
        g = gap[1.0]
        quarter = g.groupby(g.index.tz_localize(None).to_period("Q")).sum()
        r = curve.pct_change().dropna()
        slope = np.cov(r, mix[r.index])[0, 1] / mix[r.index].var()
        beyond = yearly(r - slope * mix[r.index])
        gy, gb = yearly(g), yearly(gap[0.0])
        rows.append({"reading": title, "packages": len(chosen), "before_costs": free["total_return"], "before_sharpe": free["sharpe"],
                     "half_costs": curves[0.5].iloc[-1] / 1e4 - 1,
                     **{k: base[k] for k in ("total_return", "return_a_year", "sharpe", "sharpe_low95", "sharpe_high95", "worst_fall")},
                     "volatility": r.std() * np.sqrt(52), "hold_size": sizes[1.0], "hold_return": hold["total_return"], "hold_sharpe": hold["sharpe"],
                     "hold_worst_fall": hold["worst_fall"], "gap_a_year": gy[0], "gap_low95": gy[1], "gap_high95": gy[2],
                     "gap_before_costs": gb[0], "gap_before_low95": gb[1], "gap_before_high95": gb[2],
                     "gap_first_half": g[g.index <= first.MIDDLE].sum(), "gap_second_half": g[g.index > first.MIDDLE].sum(),
                     "gap_1.5x_costs": gap[1.5].mean() * 52, "gap_without_best_quarter": quarter.sum() - quarter.max(),
                     "slope": slope, "beyond_a_year": beyond[0], "beyond_low95": beyond[1], "beyond_high95": beyond[2],
                     "won_pct": (trades["result_pct"] > 0).mean() * 100, "average_pct": trades["result_pct"].mean(), "worst_pct": trades["result_pct"].min(),
                     "average_before_pct": runs[0.0][1]["result_pct"].mean(), "worst_week": r.min(), "worst_week_on": r.idxmin().date()})
        gaps[title] = g
        sheets.append(tearsheet.Reading(title, runs[1.0][0], curve, paired=kind == "collar",
                                        lines={"Before all costs": curves[0.0], "Holding the ETFs at the same risk": holding}))
    t = pd.DataFrame(rows)
    t["chance_if_no_edge"] = best_of_many(pd.DataFrame(gaps).fillna(0.0), tries=TRIES).to_numpy()
    t["passed"] = ((t["chance_if_no_edge"] < 0.05) & (t["gap_first_half"] > 0) & (t["gap_second_half"] > 0) & (t["gap_1.5x_costs"] > 0)
                   & (t["gap_without_best_quarter"] > 0) & (t["total_return"] > 0) & (t["worst_fall"] >= t["hold_worst_fall"]))
    t.round(4).to_csv(tearsheet.TABLES / f"{NAME}_build.csv", index=False)
    each = pd.DataFrame([{"kind": x["kind"], "market": x["market"], "day": x["day"], "when": "after a spike" if x["spike"] else "other weeks",
                          "before": hedged.results(x, 0.0, False) / x["spot"] * 100, "after": hedged.results(x, 1.0, False) / x["spot"] * 100} for x in sales])
    timing = each.groupby(["kind", "market", "when"])[["before", "after"]].agg(["size", "mean"])
    timing.columns = ["packages", "before", "drop", "after"]
    timing = timing.drop(columns="drop").reset_index()
    ranges = []
    for kind, d in each.groupby("kind"):
        weeks = d.pivot_table(index="day", columns="when", values="after")
        for when in weeks:
            w = weeks[when].dropna()
            w.index = w.index.tz_localize("UTC")
            low, high = weekly_range(w.rename("x").rename_axis("time").reset_index(), "time", "x")
            ranges.append({"kind": kind, "market": "all three", "when": when, "packages": int((d["when"] == when).sum()), "after": w.mean(), "low95": low, "high95": high})
    timing = pd.concat([timing, pd.DataFrame(ranges)])
    timing.round(4).to_csv(tearsheet.TABLES / f"{NAME}_timing.csv", index=False)
    full = pd.concat([mix, *(e.set_axis(e.index.tz_localize("UTC") + STAMP) for _, e in etfs.items())], axis=1, keys=["equal mix", *MARKETS], sort=True).dropna()
    alone = pd.DataFrame([{"held": k, **{a: v for a, v in summary(grow(full[k], sheets[0].curve.index[0])).items()}} for k in full])
    alone.round(4).to_csv(tearsheet.TABLES / f"{NAME}_holding.csv", index=False)
    falls = pd.DataFrame([{"reading": s.title, "period": n, "strategy": part(c, a, b).iloc[-1] / part(c, a, b).iloc[0] - 1,
                           "same_risk": part(h, a, b).iloc[-1] / part(h, a, b).iloc[0] - 1}
                          for s in sheets for c, h in [(s.curve, s.lines["Holding the ETFs at the same risk"])]
                          for n, a, b in (("crash, Feb 14 to Mar 20 2020", *pd.to_datetime(["2020-02-15", "2020-03-21"], utc=True)),
                                          ("slow fall, 2022", *pd.to_datetime(["2022-01-01", "2023-01-01"], utc=True)))])
    falls.round(4).to_csv(tearsheet.TABLES / f"{NAME}_falls.csv", index=False)
    print(falls.to_string())
    tearsheet.save(NAME, "Selling puts and collars on share ETFs: cumulative P&L, share of starting account", sheets, main="After all costs")
    page = tearsheet.PAGES / f"{NAME}-statistics.md"
    text = page.read_text().replace("Funding received a year", "Return on the ETFs held a year, after their costs").replace("Time in the market", "Time with options open")
    # A collar's options cost about nothing together, so their turnover says nothing.
    page.write_text("\n".join(line for line in text.split("\n") if not line.startswith("| Turnover")))
    print(t.T.to_string(), timing.to_string(), alone.to_string(), {m: (v[1], sum(x["replaced"] for x in v[0])) for m, v in done.items()}, sep="\n\n")


if __name__ == "__main__":
    build()
