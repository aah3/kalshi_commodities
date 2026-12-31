"""Sell one at-the-money SPY call, buy two higher ones. Rule: docs/perps/rules/strategy-call-backspread.md.

Uses quotes already owned. Needs ``strategy_vol_hedged implied``.

python -m perps.strategy_call_backspread trades    every set that could be opened, and its weekly value
python -m perps.strategy_call_backspread build     tables, statistics and tearsheets
python -m perps.strategy_call_backspread charts
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import check_vol_direction as recent, load, options as op, strategy_covered_calls as cc, strategy_puts_collars as pc
from perps import strategy_vol_hedged as hedged, strategy_vol_regimes as vr, strategy_vol_selling as first, tearsheet
from perps.stats import best_of_many, summary

NAME = "strategy_call_backspread"
STORE = load.CLEAN / "options" / "backspread"
SOLD, BOUGHT, WEEKS = 0.50, (0.35, 0.30, 0.20), (2, 4, 8, 13)
EXITS = ("held", "half-way", "half-way, calm only")
MAIN = ((0.30, 4, "held"), (0.30, 13, "held"), (0.30, 13, "half-way"), (0.30, 13, "half-way, calm only"))
TRIES, WIDE = 247, 0.001
MOVES = [-1, -0.05, -0.02, 0, 0.02, 0.04, 0.06, 0.10, 1]
MOVE_NAMES = ["down over 5%", "down 2 to 5%", "down 0 to 2%", "up 0 to 2%", "up 2 to 4%", "up 4 to 6%", "up 6 to 10%", "up over 10%"]


def title(bought: float, weeks: int, how: str) -> str:
    return f"Buy 2 at {bought:.2f}, {weeks} weeks, {how}"


def combine(sold: dict, bought: dict, weekly: list[pd.Timestamp], halves: dict) -> dict:
    """The set's worth at each weekly date, middle prices, and what closing early costs. Per share."""
    value, close = [], []
    legs = ((sold, -1), (bought, 2))
    known = [dict(leg["marks"]) for leg, _ in legs]
    for w in weekly:
        worth = cost = 0.0
        for (leg, n), marks in zip(legs, known):
            alive = w < leg["closed"]
            worth += n * (marks[w] if w in marks else leg["paid"])
            if alive:
                cost += abs(n) * (halves.get((w, leg["strike"]), WIDE * leg["spot"]) + op.FEE)
            elif leg["paid"] > 0:
                cost += abs(n) * cc.CALLED
        value.append(worth)
        close.append(cost)
    return {"value": value, "close": close}


def sets_of(period: str) -> pd.DataFrame:
    days, px = cc.PERIODS[period](), cc.prices()
    if period == "2013 to 2023":
        quotes, smile = first.chains("SPY"), pd.read_parquet(hedged.IMPLIED / "SPY.parquet")
    else:
        q = pd.read_parquet(recent.CLEAN / "SPY.parquet").astype({"right": str, "bid": float, "ask": float})
        quotes, smile = dict(iter(q.groupby("day"))), hedged.smile(q, days)
    smiles, calls, rows = dict(iter(smile.groupby(["day", "expiry"]))), {}, []
    for day in days:
        for weeks in WEEKS:
            sold = cc.sell(day, SOLD, weeks, days, quotes, smiles, px)
            if sold is None:
                continue
            for goal in BOUGHT:
                bought = cc.sell(day, goal, weeks, days, quotes, smiles, px)
                if bought is None or bought["strike"] <= sold["strike"]:
                    continue
                expiry, end = sold["expiry"], sold["end"]
                weekly, halves = list(days[(days > day) & (days <= end)]), {}
                for w in weekly[:-1]:
                    if (w, expiry) not in calls:
                        g = quotes[w]
                        g = g[(g["expiry"] == expiry) & (g["right"] == "C")].drop_duplicates("strike", keep="last")
                        calls[w, expiry] = dict(zip(g["strike"], zip(g["bid"], g["ask"])))
                    for k in (sold["strike"], bought["strike"]):
                        bid, ask = calls[w, expiry].get(k, (np.nan, np.nan))
                        if ask > 0 and ask >= max(bid, 0):
                            halves[w, k] = (ask - max(bid, 0)) / 2
                rows.append({"bought": goal, "weeks": weeks, "day": day, "end": end, "spot": sold["spot"], "low_strike": sold["strike"], "high_strike": bought["strike"],
                             "mid": 2 * bought["mid"] - sold["mid"], "open": 2 * (bought["mid"] - bought["bid"]) + sold["mid"] - sold["bid"] + 3 * op.FEE,
                             "guessed": sold["guessed"] + bought["guessed"], "dates": weekly, **combine(sold, bought, weekly, halves)})
    return pd.DataFrame(rows).assign(period=period)


def trades() -> None:
    with ProcessPoolExecutor(2) as pool:
        t = pd.concat(pool.map(sets_of, cc.PERIODS), ignore_index=True)
    STORE.mkdir(parents=True, exist_ok=True)
    t["dates"] = [json.dumps([str(d.date()) for d in x]) for x in t["dates"]]
    t.to_parquet(STORE / "sets.parquet", index=False)
    print(t.assign(paid=t["mid"] / t["spot"] * 100, gap=(t["high_strike"] / t["low_strike"] - 1) * 100).groupby(["period", "weeks", "bought"])[["day", "guessed", "paid", "gap"]]
          .agg({"day": "size", "guessed": "sum", "paid": "mean", "gap": "mean"}).round(2).to_string())


def calm_days(days: pd.DatetimeIndex) -> dict:
    """True where VIX closed the day before below its median of the past year."""
    v = pd.read_parquet(load.CLEAN / "funds" / "VIX.parquet").set_index("date")["close"]
    v.index = pd.DatetimeIndex(v.index).tz_localize(None)
    low = v < v.rolling(252).median()
    return {d: bool(low[low.index < d].iloc[-1]) for d in days}


def path(book: dict, days: pd.DatetimeIndex, spot: pd.Series, start: int, stay: int | None, calm: dict | None, costs: bool) -> tuple[pd.Series, list[dict]]:
    """Weekly gain, a share of SPY's price, one set at a time from the ``start``-th week. ``stay``: weeks before closing, None to hold."""
    gain, held, taken, i, value = pd.Series(0.0, days), None, [], 0, 0.0
    for n, (before, day) in enumerate(zip(days, days[1:])):
        if held is None and n >= start and before in book and (calm is None or calm[before]):
            held, i, value = book[before], 0, book[before]["mid"]
            taken.append({**held, "result": -costs * held["open"]})
            gain[day] -= costs * held["open"] / spot[before]
        if held is not None:
            assert held["dates"][i] == day
            last = i == len(held["dates"]) - 1 or (stay is not None and i + 1 >= stay)
            change = held["value"][i] - value - costs * last * held["close"][i]
            gain[day] += change / spot[before]
            taken[-1]["result"] += change
            taken[-1]["closed"] = day
            value, i = held["value"][i], i + 1
            if last:
                held = None
    return gain.iloc[1:], taken


def run(t: pd.DataFrame, period: str, bought: float, weeks: int, how: str, costs: bool = True) -> tuple[pd.Series, pd.DataFrame, pd.DataFrame]:
    """Average weekly gain over the start weeks, each start alone, and the trades."""
    days, spot, _ = cc.weekly(period)
    book = {r["day"]: r for r in t[(t["period"] == period) & (t["bought"] == bought) & (t["weeks"] == weeks)].to_dict("records")}
    stay = None if how == "held" else weeks // 2
    runs = [path(book, days, spot, k, stay, calm_days(days) if "calm" in how else None, costs) for k in range(stay or weeks)]
    each = pd.concat([g for g, _ in runs], axis=1)
    taken = pd.DataFrame([x for _, y in runs for x in y])
    taken["result_pct"] = taken["result"] / taken["spot"] * 100
    taken["move"] = spot.reindex(taken["closed"]).to_numpy() / taken["spot"].to_numpy() - 1
    return vr.stamped(each.mean(axis=1)), each, taken


def verdict(r: pd.Series) -> str:
    if r["total_return"] <= 0 or r["beyond_a_year"] <= 0:
        return "dropped"
    return "confirmed" if r["beyond_low95"] > 0 else "open"


def row(t: pd.DataFrame, period: str, bought: float, weeks: int, how: str) -> tuple[dict, dict]:
    days, _, stock = cc.weekly(period)
    begin = days[0].tz_localize("UTC") + pc.STAMP
    gain, each, taken = run(t, period, bought, weeks, how)
    free = run(t, period, bought, weeks, how, costs=False)[0]
    slope = np.cov(gain, stock)[0, 1] / stock.var()
    rest = gain - slope * stock
    mean, low, high = pc.yearly(rest)
    curve, beside = pc.grow(gain, begin), pc.grow(stock + gain, begin)
    s, b, spy = summary(curve), summary(beside), summary(pc.grow(stock, begin))
    quarter = rest.groupby(rest.index.tz_localize(None).to_period("Q")).sum()
    size, same = pc.same_risk(stock + gain, stock)
    free_curve = pc.grow(free, begin)
    starts = [(1 + each[c]).prod() - 1 for c in each]
    x = taken["result_pct"]
    out = {"period": period, "version": title(bought, weeks, how), "bought": bought, "weeks": weeks, "exit": how, "trades_a_start": len(taken) / each.shape[1], "before_costs": free_curve.iloc[-1] / 1e4 - 1,
           "total_return": s["total_return"], "return_a_year": s["return_a_year"], "volatility": gain.std() * np.sqrt(52), "sharpe": s["sharpe"], "sharpe_low95": s["sharpe_low95"], "sharpe_high95": s["sharpe_high95"],
           "worst_fall": s["worst_fall"], "slope": slope, "beyond_a_year": mean, "beyond_low95": low, "beyond_high95": high, "first_half": rest[rest.index <= first.MIDDLE].mean() * 52,
           "second_half": rest[rest.index > first.MIDDLE].mean() * 52, "without_best_quarter": quarter.sum() - quarter.max(), "won_pct": (x > 0).mean() * 100, "average_pct": x.mean(),
           "average_win_pct": x[x > 0].mean(), "average_loss_pct": x[x <= 0].mean(), "best_pct": x.max(), "worst_pct": x.min(), "lowest_start": min(starts), "highest_start": max(starts),
           "dollars_a_year": taken["result"].sum() * 100 / each.shape[1] / (len(stock) / 52), "with_spy_return": b["total_return"], "with_spy_sharpe": b["sharpe"], "with_spy_worst_fall": b["worst_fall"],
           "spy_return": spy["total_return"], "spy_sharpe": spy["sharpe"], "spy_worst_fall": spy["worst_fall"], "with_spy_better_a_year": (stock + gain - same).mean() * 52}
    return out, {"curve": curve, "free": free_curve, "rest": rest, "gain": gain, "taken": taken, "stock": stock, "same": pc.grow(gain.std() / stock.std() * stock, begin)}


def by_move(taken: pd.DataFrame) -> pd.DataFrame:
    g = taken.groupby(pd.cut(taken["move"], MOVES, labels=MOVE_NAMES), observed=False)["result_pct"]
    return pd.DataFrame({"share_of_trades_pct": g.size() / len(taken) * 100, "average_pct": g.mean(), "won_pct": g.apply(lambda x: (x > 0).mean() * 100)}).rename_axis("spy_move").reset_index()


def build() -> None:
    t = pd.read_parquet(STORE / "sets.parquet")
    t["dates"] = [[pd.Timestamp(d) for d in json.loads(x)] for x in t["dates"]]
    rows, kept = [], {}
    combos = [(b, w, e) for e in EXITS for w in WEEKS for b in BOUGHT]
    for p in cc.PERIODS:
        found = [row(t, p, *c) for c in combos]
        kept |= {(p, *c): k for c, (_, k) in zip(combos, found)}
        rows += [r for r, _ in found]
        if p == "2013 to 2023":
            chance = best_of_many(pd.DataFrame({i: k["rest"] for i, (_, k) in enumerate(found)}), tries=TRIES)
            for (r, _), c in zip(found, chance):
                r["chance_if_no_edge"] = c
                r["verdict"] = "passed" if c < 0.05 and min(r["first_half"], r["second_half"], r["without_best_quarter"], r["total_return"]) > 0 else "failed"
        else:
            for r, _ in found:
                r["verdict"] = verdict(pd.Series(r))
        name = f"{NAME}_{p.replace(' to ', '_')}"
        tearsheet.save(name, f"Sell 1 at-the-money SPY call, buy 2 higher, {p}: cumulative P&L, share of starting account",
                       [tearsheet.Reading(title(*m), cc.as_result(kept[p, *m]["curve"]), kept[p, *m]["curve"], lines={"Before all costs": kept[p, *m]["free"], "SPY at the same risk": kept[p, *m]["same"]}) for m in MAIN], main="After all costs")
        page = tearsheet.PAGES / f"{name}-statistics.md"
        page.write_text("\n".join(x for x in page.read_text().split("\n") if not x.startswith(("| Turnover", "| Funding", "| Time in", "| Trades", "| Won", "| Average trade", "| Fees", "| Costs"))))
    table = pd.DataFrame(rows)
    moves = pd.concat([by_move(pd.concat([kept[p, *m]["taken"] for p in cc.PERIODS])).assign(version=title(*m)) for m in MAIN])
    weekly = pd.DataFrame({"SPY": pd.concat([kept[p, *MAIN[0]]["stock"] for p in cc.PERIODS]), **{title(*m): pd.concat([kept[p, *m]["gain"] for p in cc.PERIODS]) for m in MAIN}})
    weekly.to_parquet(STORE / "weekly.parquet")
    years = (1 + weekly).groupby(weekly.index.year).prod() - 1
    save = lambda x, end, **k: x.round(4).to_csv(tearsheet.TABLES / f"{NAME}_{end}.csv", **({"index": False} | k))  # noqa: E731
    save(table, "build"), save(moves, "by_move"), save(years, "years", index=True, index_label="year")
    print(table[[tuple(x) in MAIN for x in table[["bought", "weeks", "exit"]].to_numpy()]].T.to_string(), moves.round(2).to_string(), years.round(3).to_string(), sep="\n\n")
    for column in ("total_return", "beyond_a_year", "won_pct"):
        print(column, table.pivot(index=["period", "exit", "weeks"], columns="bought", values=column).round(4).to_string(), sep="\n")
    print(table.groupby("period")["verdict"].value_counts())


def charts() -> None:
    """Where the trade wins and loses by SPY's move, how often SPY lands there, and the P&L."""
    import matplotlib.pyplot as plt

    m, r = pd.read_csv(tearsheet.TABLES / f"{NAME}_by_move.csv"), pd.read_parquet(STORE / "weekly.parquet")
    figure = plt.figure(figsize=(12, 12.5), facecolor=tearsheet.SURFACE)
    grid = figure.add_gridspec(3, 2, height_ratios=(2.2, 1.4, 3))
    for j, (version, words) in enumerate(((title(*MAIN[0]), "4-week calls, held"), (title(*MAIN[1]), "13-week calls, held"))):
        d = m[m["version"] == version]
        for i, (column, label) in enumerate((("average_pct", "average result of a trade, % of SPY's price"), ("share_of_trades_pct", "how often SPY ended there, % of trades"))):
            ax = figure.add_subplot(grid[i, j])
            color = [tearsheet.SERIES[1] if x < 0 else tearsheet.SERIES[0] for x in d["average_pct"]]
            bars = ax.bar(range(len(d)), d[column], 0.72, color=color)
            ax.bar_label(bars, [f"{x:+.1f}" if i == 0 else f"{x:.0f}" for x in d[column]], padding=2, fontsize=8.5, color=tearsheet.INK)
            ax.set_xticks(range(len(d)), [x.replace("down ", "down\n").replace("up ", "up\n") for x in d["spy_move"]], fontsize=8)
            ax.margins(y=0.2)
            vr.dress(ax, f"{words}: {label}")
            ax.axhline(0, color="#b0b0b0", lw=1, zorder=1)
    ax = figure.add_subplot(grid[2, :])
    for m_, color in zip(MAIN, (*tearsheet.SERIES, tearsheet.INK)):
        y = ((1 + r[title(*m_)]).cumprod() - 1) * 100
        ax.plot(y.index.tz_localize(None), y, color=color, lw=1.5, label=f"{m_[1]} weeks, {m_[2]}, {y.iloc[-1]:+.0f}%")
    ax.axvline(pd.Timestamp("2024-01-01"), color="#808080", lw=1, ls=(0, (4, 3)))
    vr.dress(ax, "Cumulative P&L after costs, % of the account, one set for every 100 shares' worth. Dashed line: 2024", percent=True)
    ax.legend(frameon=False, loc="upper left", fontsize=9, ncols=2)
    ax.margins(y=0.18)
    vr.finish(figure, f"{NAME}_overview", "Sell 1 at-the-money SPY call, buy 2 at 0.30 delta, 2013 to 2026")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["trades", "build", "charts"])
    {"trades": trades, "build": build, "charts": charts}[parser.parse_args().step]()


if __name__ == "__main__":
    main()
