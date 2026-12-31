"""Selling volatility with daily hedging, and selling the dearest contracts. Rule: docs/perps/rules/strategy-vol-hedged.md.

Uses the option quotes already bought for ``perps.strategy_vol_selling``. Nothing is downloaded.

python -m perps.strategy_vol_hedged implied    implied volatility of every contract
python -m perps.strategy_vol_hedged build      2013 to 2023; tables, statistics and chart
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import load, options as op, strategy_vol_selling as first, tearsheet, trend
from perps.backtest import Result
from perps.stats import best_of_many, by_period, daily_returns, part, summary, weekly_range

NAME = "strategy_vol_hedged"
SHARES, ALL = ["SPY", "QQQ", "IWM"], ["SPY", "QQQ", "IWM", "GLD", "SLV", "USO"]
BUCKETS = {"put 0.10": ("P", 0.10), "put 0.25": ("P", 0.25), "put 0.50": ("P", 0.50), "call 0.25": ("C", 0.25), "call 0.10": ("C", 0.10)}
DELTA_MISS, TIGHT, WING = 0.05, 0.8, 0.05
SHARE_COST = 0.01
PICKS, TRIES = 3, 14
IMPLIED = load.CLEAN / "options" / "implied"
SCORES = {"iv": "Highest implied volatility", "dear": "Dearest against recent moves", "unusual": "Dearest against own normal"}


def smile(quotes: pd.DataFrame, calendar: pd.DatetimeIndex) -> pd.DataFrame:
    """Implied volatility and delta at each strike, from the side out of the money. One market, any days."""
    q = quotes.drop_duplicates(["day", "expiry", "strike", "right"], keep="last")
    keys = ["day", "expiry", "strike"]
    call, put = (q[q["right"] == r].set_index(keys)[["bid", "ask"]] for r in "CP")
    t = call.join(put, how="outer", lsuffix="_c", rsuffix="_p").reset_index()
    mid_c, mid_p = (t["bid_c"] + t["ask_c"]) / 2, (t["bid_p"] + t["ask_p"]) / 2
    # Forward: from the strike where both sides are quoted and cost most nearly the same.
    both = (t["bid_c"] > 0) & (t["bid_p"] > 0) & t["ask_c"].notna() & t["ask_p"].notna()
    gap = (mid_c - mid_p)[both]
    at = gap.abs().groupby([t["day"][both], t["expiry"][both]]).idxmin()
    f = (t.loc[at, "strike"].to_numpy() + gap[at].to_numpy())
    t = t.merge(pd.DataFrame({"forward": f}, index=at.index).reset_index(), on=["day", "expiry"])
    last = calendar[np.clip(calendar.searchsorted(t["expiry"], "right") - 1, 0, None)]
    # An expiry between two weekly dates keeps its own date; one on a weekend closes the Friday before.
    end = t["expiry"].where((t["expiry"] - last).dt.days > 1, last)
    t["days"] = (end - t["day"]).dt.days
    is_call = t["strike"] >= t["forward"]
    t["right"] = np.where(is_call, "C", "P")
    t["bid"], t["ask"] = t["bid_c"].where(is_call, t["bid_p"]), t["ask_c"].where(is_call, t["ask_p"])
    t = t[(t["days"] > 0) & (t["bid"] > 0) & (t["ask"] >= t["bid"])].reset_index(drop=True)
    f, k, c = t["forward"].to_numpy(), t["strike"].to_numpy(), (t["right"] == "C").to_numpy()
    sd = op.implied(f, k, ((t["bid"] + t["ask"]) / 2).to_numpy(), c)
    t["iv"], t["delta"] = sd / np.sqrt(t["days"] / 365), op.black(f, k, sd, c)[1]
    return t[["day", "expiry", "days", "strike", "right", "bid", "ask", "forward", "iv", "delta"]]


def save_implied(symbol: str) -> str:
    quotes = pd.read_parquet(first.CLEAN / f"{symbol}.parquet").astype({"right": str, "bid": float, "ask": float})
    t = smile(quotes, first.calendar())
    IMPLIED.mkdir(parents=True, exist_ok=True)
    t.to_parquet(IMPLIED / f"{symbol}.parquet", index=False)
    return f"{symbol}: {len(t):,} contracts, middle volatility {t['iv'].median():.1%}"


def fair(index: pd.Series) -> pd.Series:
    """Yearly volatility expected from the ETF's own past, known the day before."""
    var = np.log(index).diff() ** 2 * 252
    return np.sqrt((var.rolling(21).mean() + var.rolling(252).mean()) / 2).shift(1)


def candidates(strikes: pd.DataFrame) -> dict[str, pd.Series]:
    """The contract for each delta, from one market, day and expiry."""
    out = {}
    for name, (right, goal) in BUCKETS.items():
        # Near the money either side's volatility stands for the put.
        d = strikes["delta"].abs() if goal < 0.5 else (strikes["delta"] - (strikes["right"] == "C")).abs()
        rows = strikes[(strikes["right"] == right)] if goal < 0.5 else strikes
        if rows.empty:
            continue
        i = (d[rows.index] - goal).abs().idxmin()
        if abs(d[i] - goal) <= DELTA_MISS:
            out[name] = rows.loc[i]
    return out


def hedge(sale: op.Sale, vols: dict, index: pd.Series, weeks: list[pd.Timestamp]) -> tuple[dict, dict]:
    """Gain of the share hedge and dollars of trading it, a share of the package, for each week to its closing day.

    vols: for each weekly day, (forward, {strike: yearly volatility}).
    A share's price is the forward carried along by the ETF's returns, because downloaded prices are adjusted for later dividends.
    """
    right, strike, side = (np.array(x) for x in zip(*sale.legs))
    call, known, held = right == "C", {}, 0.0
    gain, cost, level = {}, {}, np.nan
    for week, later in zip(weeks[:-1], weeks[1:]):
        f, now = vols.get(week, (np.nan, {}))
        known |= {k: now[k] for k in set(strike) if k in now}
        days = index.index[(index.index >= week) & (index.index <= later)]
        x = index[days].to_numpy()
        p = (f if f == f else level) * x / x[0]
        level = p[-1]
        left = np.array([(sale.close - d).days for d in days[:-1]]) / 365
        iv = np.array([known[k] for k in strike])
        delta = np.array([(side * op.black(a, strike, np.maximum(iv * np.sqrt(t), 1e-4), call)[1]).sum()
                          for a, t in zip(p[:-1], left)])
        shares = -delta
        gain[later] = float((shares * p[:-1] * (x[1:] / x[:-1] - 1)).sum())
        cost[later] = float(np.abs(np.diff(np.r_[held, shares])).sum()) * SHARE_COST
        held = shares[-1]
    cost[weeks[-1]] += abs(held) * SHARE_COST
    return gain, cost


def packages(symbol: str, days: pd.DatetimeIndex | None = None, quotes: dict | None = None, smiles: pd.DataFrame | None = None) -> tuple[list[dict], dict]:
    """Every package this market could sell, with weekly values and hedge results. Per share of the ETF. 2013 to 2023 unless given other quotes."""
    if days is None:
        days, quotes, smiles = first.calendar(), first.chains(symbol), pd.read_parquet(IMPLIED / f"{symbol}.parquet")
    strikes = {k: g for k, g in smiles.groupby(["day", "expiry"])}
    old = first.chains("USO1") if symbol == "USO" else {}
    old_strikes = {k: g for k, g in pd.read_parquet(IMPLIED / "USO1.parquet").groupby(["day", "expiry"])} if old else {}
    index = first.excess(symbol)
    normal, tables, out, skipped = fair(index), {}, [], {}

    def look(day, expiry, split):
        key = (day, expiry, split)
        if key not in tables:
            chain = (old if split else quotes).get(day)
            t = op.table(chain, expiry) if chain is not None else pd.DataFrame()
            s = (old_strikes if split else strikes).get((day, expiry))
            vol = (np.nan, {}) if s is None else (s["forward"].iloc[0], dict(zip(s["strike"], s["iv"])))
            tables[key] = (t, op.forward(t), vol)
        return tables[key]

    def add(kind, name, sale, about):
        weeks = [sale.day, *days[(days > sale.day) & (days <= sale.close)]]
        vols, marks, replaced, spot, last = {}, [], 0, sale.spot, sale.day
        for w in weeks:
            t, f, vols[w] = look(w, sale.expiry, symbol == "USO" and sale.day < first.SPLIT <= w)
            if w == sale.day:
                continue
            spot, last = f if f == f else spot * index[w] / index[last], w
            mid, paid, bad = op.value(sale, t, spot, w == sale.close)
            replaced += bad
            marks.append({"day": w, "mid": mid, "paid": paid})
        gain, cost = hedge(sale, vols, index, weeks)
        for m in marks:
            m |= {"hedge": gain[m["day"]], "hedge_cost": cost[m["day"]]}
        out.append({"market": symbol, "kind": kind, "bucket": name, "day": sale.day, "close": sale.close, "legs": sale.legs, "spot": sale.spot,
                    "credit_mid": sale.mid, "credit": sale.credit, "marks": marks, "replaced": replaced, **about})

    def miss(why):
        skipped[why] = skipped.get(why, 0) + 1

    def package(day, found, t, f, legs):
        """A sale at these strikes, or None on a bad quote."""
        mid = credit = 0.0
        for right, k, side in legs:
            bid, ask = t.at[k, ("bid", right)], t.at[k, ("ask", right)]
            if not (bid > 0 and ask >= bid) or (side < 0 and bid < ask / 2):
                return None
            mid -= side * (bid + ask) / 2
            credit -= side * (bid if side < 0 else ask)
        return op.Sale(symbol, day, *found, legs, f, mid, credit)

    for day in days:
        found = op.expiry_for(day, quotes[day]["expiry"].unique(), days) if day in quotes else None
        if found is None or (day, found[0]) not in strikes:
            miss("no expiry")
            continue
        t, f, (_, vol) = look(day, found[0], False)
        s = strikes[day, found[0]]
        wing = {}
        for right in "CP":
            rows = s[s["right"] == right]
            if len(rows):
                i = (rows["delta"].abs() - WING).abs().idxmin()
                if abs(abs(rows.at[i, "delta"]) - WING) <= DELTA_MISS:
                    wing[right] = float(rows.at[i, "strike"])
        if symbol in SHARES:
            legs = op.choose("straddle", t, f)
            body = legs[0][1]
            sale = package(day, found, t, f, legs) if body in vol else None
            add("straddle", "straddle", sale, {}) if sale else miss("straddle")
            if len(wing) == 2 and wing["P"] < body < wing["C"]:
                sale = package(day, found, t, f, legs + [("C", wing["C"], 1), ("P", wing["P"], 1)]) if body in vol else None
            else:
                sale = None
            add("straddle, protected", "straddle", sale, {}) if sale else miss("straddle, protected")
        for name, row in candidates(s).items():
            right, k = BUCKETS[name][0], float(row["strike"])
            bid, ask = t.at[k, ("bid", right)], t.at[k, ("ask", right)]
            if not (bid > 0 and bid >= TIGHT * ask):
                miss(name)
                continue
            about = {"iv": row["iv"], "dear": row["iv"] / normal.get(day, np.nan)}
            add("single", name, package(day, found, t, f, [(right, k, -1)]), about)
            w = wing.get(right)
            if w is not None and (w > k if right == "C" else w < k):
                sale = package(day, found, t, f, [(right, k, -1), (right, w, 1)])
                if sale:
                    add("single, protected", name, sale, about)
    return out, skipped


def score(singles: pd.DataFrame) -> pd.DataFrame:
    """Adds how unusual each contract's dearness is for its own ETF and delta, from earlier weeks only."""
    wide = singles.pivot(index="day", columns=["market", "bucket"], values="dear")
    usual = wide.rolling(52, min_periods=26).median().shift(1)
    long = (wide / usual).stack(["market", "bucket"], future_stack=True).rename("unusual").reset_index()
    return singles.merge(long, on=["day", "market", "bucket"], how="left")


def pick(singles: pd.DataFrame, by: str) -> pd.DataFrame:
    """The highest three each week, at most one an ETF."""
    rows = singles.dropna(subset=[by]).sort_values(["day", by, "market", "bucket"], ascending=[True, False, True, True])
    return rows.drop_duplicates(["day", "market"]).groupby("day").head(PICKS)


def results(s: dict, costs: float = 1.0, hedged: bool = True) -> float:
    """Dollars a share made by one package from sale to close."""
    end = s["marks"][-1]
    legs = len(s["legs"])
    made = s["credit_mid"] - end["mid"] - costs * (s["credit_mid"] - s["credit"] + end["paid"] - end["mid"] + 2 * legs * op.FEE)
    return made + hedged * sum(m["hedge"] - costs * m["hedge_cost"] for m in s["marks"])


def simulate(sales: list[dict], size: float, split, costs: float = 1.0, hedged: bool = True, days: pd.DatetimeIndex | None = None) -> tuple[Result, pd.DataFrame]:
    """Weekly account from $10,000. ``split``: packages a week, a number or by day."""
    start, equity, book, opened = 10_000.0, {}, [], {}
    for s in sales:
        opened.setdefault(s["day"], []).append(s)
    cash, fills, trades, paid = start, [], [], []
    for day in first.calendar() if days is None else days:
        now = 0.0
        for b in book:
            m, u = b["weekly"][day], b["units"]
            gain = hedged * (m["hedge"] - costs * m["hedge_cost"])
            cash += u * gain
            paid.append((b["id"], day, -u * gain))
            if day == b["close"]:
                spread, fee = (m["paid"] - m["mid"]) * costs, len(b["legs"]) * op.FEE * costs
                cash -= u * (m["mid"] + spread + fee)
                fills.append((b["id"], day, u, m["mid"], u * fee, u * spread))
                trades.append({"market": b["market"], "bucket": b["bucket"], "opened": b["day"], "closed": day,
                               "result_pct": results(b, costs, hedged) / b["spot"] * 100})
            else:
                now += u * m["mid"]
        book = [b for b in book if day != b["close"]]
        worth = cash - now
        for s in opened.get(day, []):
            u = size * max(worth, 0.0) / (split if np.isscalar(split) else split[day]) / op.WEEKS_OPEN / s["spot"]
            spread, fee = (s["credit_mid"] - s["credit"]) * costs, len(s["legs"]) * op.FEE * costs
            cash += u * (s["credit_mid"] - spread - fee)
            now += u * s["credit_mid"]
            name = f"{s['market']} {s['bucket']} {day:%Y-%m-%d}"
            fills.append((name, day, -u, s["credit_mid"], u * fee, u * spread))
            book.append({**s, "units": u, "id": name, "weekly": {m["day"]: m for m in s["marks"]}})
        equity[day] = cash - now
    curve = pd.Series(equity)
    stamp = pd.Timedelta(hours=20)
    curve.index = curve.index.tz_localize("UTC") + stamp
    frame = pd.DataFrame(fills, columns=["market", "time", "quantity", "mid", "fee", "spread"]).assign(slippage=0.0)
    flows = pd.DataFrame(paid, columns=["market", "time", "paid"])
    for x in (frame, flows):
        x["time"] = x["time"].dt.tz_localize("UTC") + stamp
    return Result(equity=curve, fills=frame, payments=flows, price_moves=cash - start, liquidations=0), pd.DataFrame(trades)


def beyond(r: pd.Series, markets: list[str]) -> dict:
    """What is left after the ETFs' own moves that week."""
    x = pd.concat([first.asset("shares"), *(etf(m) for m in markets[1:])], axis=1).mean(axis=1) if len(markets) > 1 else first.asset("shares")
    both = pd.DataFrame({"r": r, "x": x}).dropna()
    slope = np.cov(both["r"], both["x"])[0, 1] / both["x"].var()
    left = (both["r"] - slope * both["x"]).rename("left").rename_axis("time").reset_index()
    low, high = weekly_range(left, "time", "left")
    return {"slope": slope, "beyond_a_year": left["left"].mean() * 52, "beyond_low95": low * 52, "beyond_high95": high * 52}


def etf(symbol: str) -> pd.Series:
    """Weekly return above bills, on the account's own times."""
    r = first.excess(symbol).reindex(first.calendar(), method="ffill").pct_change().dropna()
    r.index = r.index.tz_localize("UTC") + pd.Timedelta(hours=20)
    return r


def fifths(singles: pd.DataFrame) -> pd.DataFrame:
    """Contracts sorted each week from cheapest to dearest: average hedged result, % of the ETF's price."""
    rows = []
    for by in SCORES:
        d = singles.dropna(subset=[by])
        group = np.ceil(d.groupby("day")[by].rank(pct=True, method="first") * 5).clip(1, 5).astype(int).rename("fifth")
        for column in ("before", "after"):
            weekly = d.groupby(["day", group])[column].mean().unstack()
            weekly["dearest less cheapest"] = weekly[5] - weekly[1]
            for g in weekly:
                w = weekly[g].dropna().rename("x").rename_axis("time").reset_index()
                w["time"] = w["time"].dt.tz_localize("UTC")
                low, high = weekly_range(w, "time", "x")
                rows.append({"sorted_by": SCORES[by], "costs": column, "fifth": g, "average_pct": w["x"].mean(), "low95": low, "high95": high})
    return pd.DataFrame(rows)


def build() -> None:
    with ProcessPoolExecutor(4) as pool:
        done = dict(zip(ALL, pool.map(packages, ALL), strict=True))
    sales = [x for v in done.values() for x in v[0] if x["close"] < first.END]
    kinds = {k: [x for x in sales if x["kind"] == k] for k in ("straddle", "straddle, protected", "single", "single, protected")}
    frame = pd.DataFrame([{k: x[k] for k in ("day", "market", "bucket", "iv", "dear")} | {
        "row": i, "before": results(x, 0.0) / x["spot"] * 100, "after": results(x) / x["spot"] * 100}
        for i, x in enumerate(kinds["single"])])
    singles = score(frame)
    chosen = {by: pick(singles, by) for by in SCORES}
    safe = {(x["day"], x["market"], x["bucket"]): x for x in kinds["single, protected"]}
    take = {by: [kinds["single"][i] for i in c["row"]] for by, c in chosen.items()}
    guarded = [safe[k] for k in zip(chosen["dear"]["day"], chosen["dear"]["market"], chosen["dear"]["bucket"]) if k in safe]
    counts = singles.groupby("day").size()
    plan = [("Hedged straddles, shares", kinds["straddle"], 1.0, 3, SHARES[:1], True),
            ("Hedged straddles, shares, crash protection", kinds["straddle, protected"], 1.0, 3, SHARES[:1], True),
            (SCORES["iv"], take["iv"], 2.0, PICKS, ALL, True),
            (SCORES["dear"], take["dear"], 2.0, PICKS, ALL, True),
            (SCORES["unusual"], take["unusual"], 2.0, PICKS, ALL, True),
            (SCORES["dear"] + ", crash protection", guarded, 2.0, PICKS, ALL, True),
            ("For comparison: straddles, no hedge", kinds["straddle"], 1.0, 3, SHARES[:1], False),
            ("For comparison: every contract", kinds["single"], 2.0, counts, ALL, True)]
    rows, sheets, returns, every = [], [], {}, []
    for title, chosen_sales, size, split, against, hedged in plan:
        runs = {c: simulate(chosen_sales, size, split, c, hedged) for c in (0.0, 0.5, 1.0, 1.5)}
        main, trades = runs[1.0]
        begin = main.fills["time"].min()
        curve = part(main.equity, begin)
        curves = {c: part(r.equity, begin) for c, (r, _) in runs.items()}
        base, r = summary(curve), curve.pct_change().dropna()
        free = summary(curves[0.0])
        rows.append({"reading": title, "sales": len(trades), "from": begin.date(),
                     "before_costs": free["total_return"], "before_sharpe": free["sharpe"], "before_low95": free["sharpe_low95"],
                     "before_high95": free["sharpe_high95"], "before_worst_fall": free["worst_fall"],
                     "half_costs": curves[0.5].iloc[-1] / curves[0.5].iloc[0] - 1,
                     **{k: base[k] for k in ("total_return", "return_a_year", "sharpe", "sharpe_low95", "sharpe_high95", "worst_fall")},
                     "first_half": part(curve, None, first.MIDDLE).iloc[-1] / curve.iloc[0] - 1,
                     "second_half": curve.iloc[-1] / part(curve, None, first.MIDDLE).iloc[-1] - 1,
                     "return_1.5x_costs": curves[1.5].iloc[-1] / curves[1.5].iloc[0] - 1,
                     "without_best_quarter": (1 + base["total_return"]) / (1 + by_period(curve, "Q").max()) - 1,
                     "volatility": r.std() * np.sqrt(52), "worst_week": r.min(), "worst_week_on": r.idxmin().date(), **beyond(r, against),
                     "won_pct": (trades["result_pct"] > 0).mean() * 100, "average_pct": trades["result_pct"].mean(), "worst_pct": trades["result_pct"].min(),
                     "won_before_pct": (runs[0.0][1]["result_pct"] > 0).mean() * 100, "average_before_pct": runs[0.0][1]["result_pct"].mean()})
        returns[title] = daily_returns(curve)
        every.append(trades.assign(reading=title, before=runs[0.0][1]["result_pct"]))
        sheets.append(tearsheet.Reading(title, main, curve, lines={"Half the costs": curves[0.5], "Before all costs": curves[0.0]}))
    t = pd.DataFrame(rows)
    judged = ~t["reading"].str.startswith("For comparison")
    odds = best_of_many(pd.DataFrame({k: v for k, v in returns.items() if not k.startswith("For")}).fillna(0.0), tries=TRIES)
    t["chance_if_no_edge"] = np.nan
    t.loc[judged, "chance_if_no_edge"] = odds.to_numpy()
    t["passed"] = (judged & (t["chance_if_no_edge"] < 0.05) & (t["first_half"] > 0) & (t["second_half"] > 0) & (t["return_1.5x_costs"] > 0)
                   & (t["without_best_quarter"] > 0) & (t["beyond_low95"] > 0) & (t["worst_fall"] > -0.5))
    tables = tearsheet.TABLES
    t.round(4).to_csv(tables / f"{NAME}_build.csv", index=False)
    sorted_ = fifths(singles)
    sorted_.round(4).to_csv(tables / f"{NAME}_fifths.csv", index=False)
    trades = pd.concat(every)
    by = trades.groupby(["reading", "market"]).agg(sales=("result_pct", "size"), before=("before", "mean"), after=("result_pct", "mean"),
                                                   worst=("result_pct", "min")).reset_index()
    by.round(4).to_csv(tables / f"{NAME}_markets.csv", index=False)
    kinds_of = singles.groupby(["market", "bucket"]).agg(weeks=("iv", "size"), implied=("iv", "mean"), dear=("dear", "median"),
                                                         before=("before", "mean"), after=("after", "mean")).reset_index()
    kinds_of.round(4).to_csv(tables / f"{NAME}_contracts.csv", index=False)
    skipped = pd.DataFrame([{"market": m, "quotes_replaced": sum(x["replaced"] for x in v[0]), **v[1]} for m, v in done.items()]).fillna(0)
    skipped.to_csv(tables / f"{NAME}_skipped.csv", index=False)
    tearsheet.save(NAME, "Selling volatility with a daily hedge: cumulative P&L, share of starting account", sheets, main="After all costs")
    page = tearsheet.PAGES / f"{NAME}-statistics.md"
    page.write_text(page.read_text().replace("Funding received a year", "Gain on the share hedge a year, after its costs"))
    for x in (t.T, sorted_, by, kinds_of, skipped):
        print(x.to_string(), end="\n\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["implied", "build"])
    if parser.parse_args().step == "build":
        build()
    else:
        with ProcessPoolExecutor(3) as pool:
            print(*pool.map(save_implied, [*ALL, "USO1"]), sep="\n")


if __name__ == "__main__":
    main()
