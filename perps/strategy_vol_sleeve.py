"""A small volatility sleeve beside the share ETFs. Rule: docs/perps/rules/strategy-vol-sleeve.md.

Uses quotes and prices already owned. Needs ``strategy_vol_regimes legs`` and ``vix_curve download``.

python -m perps.strategy_vol_sleeve sleeves    weekly returns of each sleeve alone
python -m perps.strategy_vol_sleeve build      the portfolios; tables, statistics and tearsheets
python -m perps.strategy_vol_sleeve charts     what each sleeve added
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import check_put_spreads as later, check_vol_direction as recent, load, strategy_puts_collars as pc, strategy_vol_direction as vd
from perps import strategy_vol_hedged as hedged, strategy_vol_regimes as vr, strategy_vol_selling as first, tearsheet, vix_curve
from perps.backtest import Result
from perps.stats import best_of_many, summary

NAME = "strategy_vol_sleeve"
STORE = load.CLEAN / "options" / "sleeve"
ALONE = ("Short VIX futures", "Put spreads", "Hedged straddles")
SLEEVES = (*ALONE, "All three")
CASES = {"before": ("free", "before", 0.0), "base": ("base", "halfway", 0.5), "high": ("stress", "crossing", 1.0)}
PERIODS = {"2013 to 2023": first.calendar, "2024 to 2026": later.calendar}
RISK, SIZES, TRIES = 0.03, (0.015, 0.03, 0.06), 186
WINDOWS = {"Feb 14 to Mar 20, 2020": ("2020-02-14", "2020-03-20"), "2022": ("2021-12-31", "2022-12-30"), "Jul 26 to Aug 9, 2024": ("2024-07-26", "2024-08-09")}


def straddles(job: tuple[str, str]) -> list[dict]:
    period, symbol = job
    days = PERIODS[period]()
    if period == "2013 to 2023":
        found = hedged.packages(symbol)[0]
    else:
        quotes = pd.read_parquet(recent.CLEAN / f"{symbol}.parquet").astype({"right": str, "bid": float, "ask": float})
        found = hedged.packages(symbol, days, dict(iter(quotes.groupby("day"))), hedged.smile(quotes, days))[0]
    return [x for x in found if x["kind"] == "straddle"]


def sleeves() -> None:
    jobs = [(p, m) for p in PERIODS for m in vr.INDEX]
    with ProcessPoolExecutor(4) as pool:
        sold = dict(zip(jobs, pool.map(straddles, jobs), strict=True))
        fresh = pd.concat(pool.map(recent.legs, vr.INDEX))
    regimes, d = vd.regimes()[vd.SPAN], vix_curve.table()
    want = vix_curve.targets(d, vix_curve.VERSIONS[0])
    out = []
    for period, calendar in PERIODS.items():
        days = calendar()
        book = vr.Book(vr.all_legs() if period == "2013 to 2023" else fresh, regimes, days)
        packs = [x for m in vr.INDEX for x in sold[period, m]]
        print(period, len(packs), "straddles")
        stamps = days.tz_localize("UTC") + pc.STAMP
        for case, (vix, spread, costs) in CASES.items():
            daily = vix_curve.simulate(d, want, vix).equity
            daily.index = daily.index.normalize()
            curves = {"Short VIX futures": pd.Series(daily.reindex(days.tz_localize("UTC"), method="ffill").to_numpy(), stamps),
                      "Put spreads": vr.simulate(book, vr.SELL_SPREAD, vr.SELL_SPREAD, 4, spread)[0].equity,
                      "Hedged straddles": hedged.simulate(packs, 1.0, 3, costs, days=days)[0].equity}
            r = pd.DataFrame(curves).pct_change().iloc[1:]
            out.append(r.rename_axis("time").reset_index().assign(period=period, case=case))
    STORE.mkdir(parents=True, exist_ok=True)
    pd.concat(out).to_parquet(STORE / "sleeves.parquet", index=False)


def scales(r: pd.DataFrame) -> pd.Series:
    """What each sleeve is multiplied by to swing 3% a year. ``r``: weekly returns of 2013 to 2023 after costs."""
    size = RISK / (r[list(ALONE)].std() * np.sqrt(52))
    mixed = (r[list(ALONE)] * size).mean(axis=1)
    size["All three"] = RISK / (mixed.std() * np.sqrt(52))
    return size


def scaled(r: pd.DataFrame, size: pd.Series) -> pd.DataFrame:
    """Weekly sleeve returns at 3% a year."""
    out = r[list(ALONE)] * size[list(ALONE)]
    out["All three"] = out.mean(axis=1) * size["All three"]
    return out


def compare(sleeve: pd.Series, stocks: pd.Series) -> tuple[pd.Series, pd.Series, pd.Series, float]:
    """Portfolio, ETFs at its volatility, what the sleeve earns beyond the ETFs, and the ETF size."""
    whole = stocks + sleeve
    size, same = pc.same_risk(whole, stocks)
    slope = np.cov(sleeve, stocks)[0, 1] / stocks.var()
    return whole, same, sleeve - slope * stocks, size


def row(name: str, sleeve: pd.Series, high: pd.Series, before: pd.Series, stocks: pd.Series, begin: pd.Timestamp) -> tuple[dict, dict]:
    whole, same, rest, size = compare(sleeve, stocks)
    gap = whole - same
    curves = {"whole": pc.grow(whole, begin), "same": pc.grow(same, begin), "alone": pc.grow(sleeve, begin)}
    a, b, c = (summary(x) for x in curves.values())
    quarter = gap.groupby(gap.index.tz_localize(None).to_period("Q")).sum()
    better = pc.yearly(gap)
    gaps = {k: (lambda w, s: w - s)(*compare(x, stocks)[:2]).mean() * 52 for k, x in (("high", high), ("before", before))}
    bad = stocks <= stocks.quantile(0.05)
    return {"sleeve": name, "sleeve_before_costs": pc.grow(before, begin).iloc[-1] / 1e4 - 1, "sleeve_return": c["total_return"], "sleeve_sharpe": c["sharpe"], "sleeve_worst_fall": c["worst_fall"],
            "correlation": sleeve.corr(stocks), "on_worst_stock_weeks": sleeve[bad].mean(), "total_return": a["total_return"], "sharpe": a["sharpe"], "worst_fall": a["worst_fall"],
            "same_risk_size": size, "same_risk_return": b["total_return"], "same_risk_sharpe": b["sharpe"], "same_risk_worst_fall": b["worst_fall"],
            "better_a_year": better[0], "better_low95": better[1], "better_high95": better[2], "better_high_costs": gaps["high"], "better_before_costs": gaps["before"],
            "first_half": gap[gap.index <= first.MIDDLE].mean() * 52, "second_half": gap[gap.index > first.MIDDLE].mean() * 52,
            "without_best_quarter": quarter.sum() - quarter.max(), "beyond_a_year": rest.mean() * 52}, {**curves, "rest": rest}


def verdict(r: pd.Series) -> str:
    if r["better_a_year"] <= 0:
        return "dropped"
    return "confirmed" if r["better_low95"] > 0 and r["better_high_costs"] > 0 else "open"


def as_result(curve: pd.Series) -> Result:
    empty = pd.DataFrame(columns=["market", "time", "quantity", "mid", "fee", "spread", "slippage"]).astype({"time": "datetime64[ns, UTC]"})
    return Result(equity=curve, fills=empty, payments=empty[["market", "time"]].assign(paid=pd.Series(dtype=float)), price_moves=curve.iloc[-1] - 1e4, liquidations=0)


def build() -> None:
    raw = pd.read_parquet(STORE / "sleeves.parquet")
    get = lambda period, case: raw[(raw["period"] == period) & (raw["case"] == case)].set_index("time")[list(ALONE)]  # noqa: E731
    size = scales(get("2013 to 2023", "base"))
    data, stocks, begin = {}, {}, {}
    for p, calendar in PERIODS.items():
        shares = vr.stamped(vr.etf_returns(calendar()).mean(axis=1))
        begin[p], stocks[p] = shares.index[0], shares.iloc[1:]
        data[p] = {c: scaled(get(p, c), size) for c in CASES}
    both = "2013 to 2026"
    stocks[both], begin[both] = pd.concat(stocks.values()), begin["2013 to 2023"]
    data[both] = {c: pd.concat([data[p][c] for p in PERIODS]) for c in CASES}
    rows, grid, events = [], [], []
    for p in data:
        kept = {}
        for s in SLEEVES:
            for risk in SIZES:
                k = risk / RISK
                r, curves = row(s, *(data[p][c][s] * k for c in ("base", "high", "before")), stocks[p], begin[p])
                grid.append({"period": p, "risk": risk, **r})
                if risk == RISK:
                    rows.append({"period": p, **r})
                    kept[s] = curves
        here = [r for r in rows if r["period"] == p]
        if p == "2013 to 2023":
            chance = best_of_many(pd.DataFrame({s: kept[s]["rest"] for s in SLEEVES}), tries=TRIES)
            for r, c in zip(here, chance):
                r["chance_if_no_edge"] = c
                r["verdict"] = "passed" if (c < 0.05 and min(r["first_half"], r["second_half"], r["better_high_costs"], r["without_best_quarter"]) > 0
                                            and r["worst_fall"] >= r["same_risk_worst_fall"]) else "failed"
        elif p == "2024 to 2026":
            for r in here:
                r["verdict"] = verdict(pd.Series(r))
        if p != both:
            tearsheet.save(f"{NAME}_{p.replace(' to ', '_')}", f"ETFs plus a small volatility sleeve, {p}: cumulative P&L, share of starting account",
                           [tearsheet.Reading(f"ETFs plus {s[0].lower() + s[1:]}".replace("vIX", "VIX"), as_result(k["whole"]), k["whole"],
                                              lines={"ETFs alone at the same risk": k["same"], "The sleeve alone": k["alone"]}) for s, k in kept.items()], main="ETFs plus sleeve, after costs")
            page = tearsheet.PAGES / f"{NAME}_{p.replace(' to ', '_')}-statistics.md"
            page.write_text("\n".join(x for x in page.read_text().split("\n") if not x.startswith(("| Turnover", "| Funding", "| Time in", "| Trades", "| Won", "| Average trade", "| Fees", "| Costs"))))
        for w, (a, b) in WINDOWS.items():
            pick = lambda x: x[(x.index.normalize() > pd.Timestamp(a, tz="UTC")) & (x.index.normalize() <= pd.Timestamp(b, tz="UTC"))]  # noqa: B023, E731
            if p != both and len(pick(stocks[p])):
                events.append({"window": w, "ETFs": (1 + pick(stocks[p])).prod() - 1, **{s: (1 + pick(data[p]["base"][s])).prod() - 1 for s in SLEEVES}})
    held = pd.DataFrame([{"period": p, **summary(pc.grow(stocks[p], begin[p]))} for p in stocks])
    years = pd.concat([stocks[both].rename("ETFs"), data[both]["base"]], axis=1)
    years = (1 + years).groupby(years.index.year).prod() - 1
    t = pd.DataFrame(rows)
    save = lambda x, end, **k: x.round(4).to_csv(tearsheet.TABLES / f"{NAME}_{end}.csv", **({"index": False} | k))  # noqa: E731
    save(t, "build"), save(pd.DataFrame(grid), "sizes"), save(pd.DataFrame(events), "events"), save(held, "etfs"), save(years, "years", index=True, index_label="year")
    save(size.rename_axis("sleeve").rename("scale").reset_index(), "scales")
    print(size.to_string(), t.T.to_string(), held.T.to_string(), pd.DataFrame(events).to_string(), years.round(3).to_string(), data[both]["base"].corr().round(2).to_string(), sep="\n\n")


def charts() -> None:
    """What each sleeve added over the ETFs at the same volatility, and the stocks' worst weeks."""
    import matplotlib.pyplot as plt

    raw = pd.read_parquet(STORE / "sleeves.parquet")
    get = lambda period: raw[(raw["period"] == period) & (raw["case"] == "base")].set_index("time")[list(ALONE)]  # noqa: E731
    size = scales(get("2013 to 2023"))
    r = pd.concat([scaled(get(p), size) for p in PERIODS])
    stocks = pd.concat([vr.stamped(vr.etf_returns(c()).mean(axis=1)).iloc[1:] for c in PERIODS.values()])
    colors = dict(zip(SLEEVES, (*tearsheet.SERIES, tearsheet.INK)))
    figure, (top, low) = plt.subplots(2, 1, figsize=(12, 9.5), facecolor=tearsheet.SURFACE, height_ratios=(3, 2))
    for s in SLEEVES:
        whole, same, _, _ = compare(r[s], stocks)
        y = (whole - same).cumsum() * 100
        top.plot(y.index.tz_localize(None), y, color=colors[s], lw=2.4 if s == "All three" else 1.4, label=f"{s}, {y.iloc[-1]:+.1f}")
    top.axvline(pd.Timestamp("2024-01-01"), color="#808080", lw=1, ls=(0, (4, 3)))
    vr.dress(top, "Weekly gains over the ETFs at the same volatility, added up, points. Dashed line: 2024")
    top.axhline(0, color="#b0b0b0", lw=1, zorder=1)
    top.legend(frameon=False, loc="upper left", fontsize=9)
    group = pd.qcut(stocks, 5, labels=["Worst fifth of weeks", "2", "3", "4", "Best fifth of weeks"])
    average = r.groupby(group, observed=True).mean() * 100
    for i, s in enumerate(SLEEVES):
        low.bar(np.arange(5) + (i - 1.5) * 0.2, average[s], 0.18, color=colors[s], label=s)
    low.set_xticks(range(5), average.index)
    vr.dress(low, "Average week of each sleeve, % of the account, by how the ETFs did that week")
    low.axhline(0, color="#b0b0b0", lw=1, zorder=1)
    vr.finish(figure, f"{NAME}_overview", "A small volatility sleeve beside the ETFs, 2013 to 2026")
    print(average.round(3).to_string())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["sleeves", "build", "charts"])
    {"sleeves": sleeves, "build": build, "charts": charts}[parser.parse_args().step]()


if __name__ == "__main__":
    main()
