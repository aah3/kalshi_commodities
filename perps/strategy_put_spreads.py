"""Selling put spreads on share ETFs, 1 to 8 weeks to expiry. Rule: docs/perps/rules/strategy-put-spreads.md.

Needs the option quotes and ``python -m perps.strategy_vol_hedged implied``. Nothing is downloaded.

python -m perps.strategy_put_spreads      2013 to 2023; tables, statistics and charts
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import config, options as op, strategy_puts_collars as pc, strategy_vol_hedged as hedged, strategy_vol_selling as first, tearsheet
from perps.backtest import Result
from perps.rawstore import RawStore
from perps.stats import best_of_many, part, summary
from perps.study_vol_shock import MARKETS as INDEXES, index_closes

NAME = "strategy_put_spreads"
WEEKS = (1, 2, 3, 4, 5, 6, 8)
AT_ONCE = {n: n for n in WEEKS} | {8: 2}  # sales open together
SOLD, BOUGHT, MISS = 0.25, 0.10, 0.05
AT_RISK, TRIES = 0.25, 25
FILLS = {"limit": 0.0, "halfway": 0.5, "crossing": 1.0}  # share of the distance from middle to far side
FIFTHS = ("1 calmest", "2", "3", "4", "5 stormiest")


def real_prices(symbol: str) -> pd.DataFrame:
    """Official close as it was, and the return from that close to the next open with any dividend."""
    store = RawStore(config.DATA_DIR / "raw")
    r = json.loads(store.read(store.keys(f"yahoo/{symbol}/")[-1]))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    date = pd.to_datetime(pd.Series(r["timestamp"]), unit="s", utc=True).dt.tz_convert(config.EASTERN).dt.tz_localize(None).dt.normalize()
    d = pd.DataFrame({"close": q["close"], "open": q["open"], "adjusted": r["indicators"]["adjclose"][0]["adjclose"]}, dtype=float).set_index(date).dropna()
    d = d[~d.index.duplicated(keep="last")]
    d["overnight"] = (d["open"] * d["adjusted"] / d["close"]).shift(-1) / d["adjusted"] - 1
    return d[["close", "overnight"]]


def strikes_for(puts: pd.DataFrame) -> tuple[float, float] | None:
    """Sold and bought strike, from the puts out of the money at one expiry."""
    out = []
    for goal in (SOLD, BOUGHT):
        miss = (puts["delta"].abs() - goal).abs()
        if puts.empty or miss.min() > MISS:
            return None
        out.append(float(puts.at[miss.idxmin(), "strike"]))
    return (out[0], out[1]) if out[1] < out[0] else None


def settle(sold: float, bought: float, close: float, overnight: float) -> tuple[float, float, str]:
    """Dollars a share paid out at expiry, the cost of selling assigned shares, and what happened."""
    if close >= sold:
        return 0.0, 0.0, "lapsed"
    if close < bought:
        return sold - bought, 0.0, "full loss"
    return sold - close * (1 + overnight), hedged.SHARE_COST, "assigned"


def packages(symbol: str) -> tuple[list[dict], dict]:
    days, quotes, prices = first.calendar(), first.chains(symbol), real_prices(symbol)
    smiles = pd.read_parquet(hedged.IMPLIED / f"{symbol}.parquet")
    puts = dict(iter(smiles[smiles["right"] == "P"].groupby(["day", "expiry"])))
    index = {v[1]: v[2] for v in INDEXES.values()}[symbol]
    vol = index_closes(index)
    vol.index = vol.index.tz_localize(None).normalize()
    tables: dict = {}

    def look(day, expiry):
        if (day, expiry) not in tables:
            tables[day, expiry] = op.table(quotes[day], expiry)
        return tables[day, expiry]

    out, skipped = [], {}
    for i, day in enumerate(days):
        for n in WEEKS:
            if i + n >= len(days):
                continue
            end = days[i + n]
            # Older monthly options are dated the Saturday after; a Good Friday expiry closes on Thursday.
            expiry = next((e for e in (end, end + pd.Timedelta(days=1)) if (day, e) in puts), None)
            pair = strikes_for(puts[day, expiry]) if expiry is not None else None
            why = "not listed" if expiry is None else "no strikes" if pair is None else None
            if why is None:
                t = look(day, expiry)
                (sb, sa), (bb, ba) = ((t.at[k, ("bid", "P")], t.at[k, ("ask", "P")]) for k in pair)
                if not (sb > 0 and bb > 0 and sa >= sb and ba >= bb and sb >= sa / 2):
                    why = "bad quote"
            if why:
                skipped[n, why] = skipped.get((n, why), 0) + 1
                continue
            sold, bought = pair
            credit, cross = (sb + sa - bb - ba) / 2, (sa - sb + ba - bb) / 2
            legs = [("P", sold, -1), ("P", bought, 1)]
            sale = op.Sale(symbol, day, expiry, end, legs, 0.0, credit, credit - cross)
            rows = puts[day, expiry].set_index("strike")
            f, tilt = float(rows["forward"].iloc[0]), float(rows.at[bought, "delta"] - rows.at[sold, "delta"])
            marks = {}
            for w in days[i + 1:i + n]:
                level = prices.at[w, "close"]
                marks[w] = min(max(op.value(sale, look(w, expiry), level, False)[0], 0.0), sold - bought)
            paid, share_cost, how = settle(sold, bought, prices.at[end, "close"], prices.at[end, "overnight"])
            out.append({"market": symbol, "weeks": n, "day": day, "close": end, "sold": sold, "bought": bought, "spot": f, "credit": credit, "cross": cross,
                        "marks": marks, "paid": paid, "share_cost": share_cost, "how": how, "tilt": tilt, "vol": float(vol[vol.index < day].iloc[-1]),
                        "etf": prices.at[end, "close"] / prices.at[day, "close"] - 1})
    return out, skipped


def outcome(s: dict, fill: float) -> tuple[float, float]:
    """Dollars a share made, and the most that could have been lost."""
    got = s["credit"] - fill * s["cross"] - 2 * op.FEE
    return got - s["paid"] - s["share_cost"], s["sold"] - s["bought"] - got


def simulate(sales: list[dict], weeks: int, fill: float) -> tuple[Result, pd.DataFrame]:
    """Weekly account from $10,000."""
    opened: dict = {}
    for s in sales:
        opened.setdefault(s["day"], []).append(s)
    cash, book, equity, fills, trades = 10_000.0, [], {}, [], []
    for day in first.calendar():
        now = 0.0
        for b in book:
            u = b["units"]
            if day == b["close"]:
                cash -= u * (b["paid"] + b["share_cost"])
                fills.append((b["id"], day, u, b["paid"], u * b["share_cost"], 0.0))
                trades.append({"market": b["market"], "day": b["day"], "how": b["how"], "result": b["made"] / b["risk"]})
            else:
                now += u * b["marks"][day]
        book = [b for b in book if day != b["close"]]
        worth = cash - now
        for s in opened.get(day, []):
            made, risk = outcome(s, fill)
            u = AT_RISK * worth / len(pc.MARKETS) / AT_ONCE[weeks] / risk
            spread, fee = fill * s["cross"], 2 * op.FEE
            cash += u * (s["credit"] - spread - fee)
            now += u * s["credit"]
            name = f"{s['market']} {day:%Y-%m-%d}"
            fills.append((name, day, -u, s["credit"], u * fee, u * spread))
            book.append({**s, "units": u, "id": name, "made": made, "risk": risk})
        equity[day] = cash - now
    curve = pd.Series(equity)
    curve.index = curve.index.tz_localize("UTC") + pc.STAMP
    frame = pd.DataFrame(fills, columns=["market", "time", "quantity", "mid", "fee", "spread"]).assign(slippage=0.0)
    frame["time"] = frame["time"].dt.tz_localize("UTC") + pc.STAMP
    none = pd.DataFrame({"market": pd.Series(dtype=str), "time": pd.Series(dtype="datetime64[ns, UTC]"), "paid": pd.Series(dtype=float)})
    return Result(equity=curve, fills=frame, payments=none, price_moves=cash - 1e4, liquidations=0), pd.DataFrame(trades)


def quarter_range(x: pd.Series, days: pd.Series, draws: int = 4000, seed: int = 0) -> tuple[float, float]:
    """95% range of a mean, drawing whole calendar quarters."""
    g = x.groupby(pd.DatetimeIndex(days).to_period("Q")).agg(["sum", "size"]).to_numpy(dtype=float)
    pick = np.random.default_rng(seed).integers(0, len(g), (draws, len(g)))
    total = g[pick].sum(axis=1)
    return tuple(np.quantile(total[:, 0] / total[:, 1], [0.025, 0.975]))


def by_vol(sales: list[dict]) -> pd.DataFrame:
    """Results by volatility at the time of the trade, each ETF against its own whole period."""
    d = pd.DataFrame([{k: s[k] for k in ("market", "weeks", "day", "vol", "etf", "how")}
                      | {f: outcome(s, x)[0] / outcome(s, x)[1] * 100 for f, x in FILLS.items()}
                      | {"needs": outcome(s, 0.0)[1] / (s["sold"] - s["bought"]) * 100} for s in sales])
    # Added after the first results: shares with the spread's own exposure at the start, held to expiry, per dollar at risk.
    d["shares"] = [s["tilt"] * s["spot"] * s["etf"] / outcome(s, 0.0)[1] * 100 for s in sales]
    d["beyond"] = d["limit"] - d["shares"]
    level = d.drop_duplicates(["market", "day"]).copy()
    level["fifth"] = level.groupby("market")["vol"].transform(lambda v: pd.qcut(v.rank(method="first"), 5, labels=False))
    d = d.merge(level[["market", "day", "fifth"]], on=["market", "day"])
    rows = []
    for (weeks, fifth), g in [*d.groupby(["weeks", "fifth"]), *(((w, -1), g) for w, g in d.groupby("weeks"))]:
        g = g.reset_index(drop=True)
        low, high = quarter_range(g["limit"], g["day"])
        clow, chigh = quarter_range(g["crossing"], g["day"])
        spy = g[g["market"] == "SPY"]["vol"]
        rows.append({"weeks": weeks, "volatility": "all" if fifth < 0 else FIFTHS[int(fifth)], "trades": len(g), "vix_from": spy.min(), "vix_to": spy.max(),
                     "limit": g["limit"].mean(), "limit_low95": low, "limit_high95": high, "halfway": g["halfway"].mean(),
                     "crossing": g["crossing"].mean(), "crossing_low95": clow, "crossing_high95": chigh, "won_pct": (g["limit"] > 0).mean() * 100,
                     "needs_pct": g["needs"].mean(), "assigned_pct": (g["how"] == "assigned").mean() * 100, "full_loss_pct": (g["how"] == "full loss").mean() * 100,
                     "etf_pct": g["etf"].mean() * 100, "same_shares": g["shares"].mean(), "beyond": g["beyond"].mean(),
                     **dict(zip(("beyond_low95", "beyond_high95"), quarter_range(g["beyond"], g["day"])))})
    return pd.DataFrame(rows).sort_values(["weeks", "volatility"], ignore_index=True)


def vol_chart(t: pd.DataFrame, path) -> None:
    """One panel an expiry: average result by volatility, limit order against crossing."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = t[t["volatility"] != "all"]
    blue, orange, _ = tearsheet.SERIES
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9, "text.color": tearsheet.INK, "axes.labelcolor": tearsheet.QUIET,
                         "xtick.color": tearsheet.QUIET, "ytick.color": tearsheet.QUIET}):
        figure, axes = plt.subplots(2, 4, figsize=(12, 6.4), sharey=True, facecolor=tearsheet.SURFACE)
        for ax, n in zip(axes.flat, WEEKS):
            d, x = t[t["weeks"] == n], np.arange(5)
            for shift, key, color, label in ((-0.12, "limit", blue, "Limit order filled at the middle"), (0.12, "crossing", orange, "Crossing the spread")):
                y = d[key].to_numpy()
                ax.vlines(x + shift, d[f"{key}_low95"], d[f"{key}_high95"], color=color, lw=1.6, alpha=0.45)
                ax.plot(x + shift, y, "o", ms=7, color=color, mec=tearsheet.SURFACE, mew=1.2, label=label)
            ax.axhline(0, color="#b0b0b0", lw=1, zorder=0)
            ax.set_title(f"{n} week{'s' if n > 1 else ''}", loc="left", fontsize=10.5, weight="bold", color=tearsheet.INK)
            ax.set_xticks(x, ["Calmest", "2", "3", "4", "Stormiest"])
            ax.grid(axis="y", color=tearsheet.GRID, lw=0.8)
            ax.set_axisbelow(True)
            ax.spines[:].set_visible(False)
            ax.tick_params(length=0)
            ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
        axes.flat[-1].axis("off")
        handles, labels = axes.flat[0].get_legend_handles_labels()
        axes.flat[-1].legend(handles, labels, loc="upper left", frameon=False)
        axes.flat[-1].text(0.03, 0.62, "Average result as a share of the most\nthe spread could lose. Weeks are sorted by\nvolatility at the time of the trade, each ETF\nagainst its own history. Lines are 95% ranges.",
                           transform=axes.flat[-1].transAxes, va="top", color=tearsheet.QUIET)
        figure.suptitle("Selling put spreads: result by volatility at the time of the trade", x=0.01, ha="left", fontsize=13, weight="bold")
        figure.tight_layout(rect=(0, 0, 1, 0.97), h_pad=2)
        figure.savefig(path, dpi=130, facecolor=tearsheet.SURFACE, metadata={"Software": None})
        plt.close(figure)


def build() -> None:
    with ProcessPoolExecutor(3) as pool:
        done = dict(zip(pc.MARKETS, pool.map(packages, pc.MARKETS), strict=True))
    sales = [x for v in done.values() for x in v[0]]
    days = first.calendar()
    mix = pd.DataFrame({m: first.excess(m).reindex(days, method="ffill").pct_change() for m in pc.MARKETS}).mean(axis=1).dropna()
    mix.index = mix.index.tz_localize("UTC") + pc.STAMP
    rows, sheets, gaps = [], [], {}
    for n in WEEKS:
        title = f"{n} week{'s' if n > 1 else ''} to expiry"
        chosen = [x for x in sales if x["weeks"] == n]
        runs = {k: simulate(chosen, n, v) for k, v in FILLS.items()}
        curves = {k: r.equity for k, (r, _) in runs.items()}
        main, trades = runs["limit"]
        begin = min(x["day"] for x in chosen)
        gap = {}
        for k, c in curves.items():
            r = c.pct_change().dropna()
            size, hold = pc.same_risk(r, mix)
            gap[k] = r - hold
            if k == "limit":
                holding, hold_size = pc.grow(hold, c.index[0]), size
        base, other = summary(curves["limit"]), summary(holding)
        cross = summary(curves["crossing"])
        r, g = curves["limit"].pct_change().dropna(), gap["limit"]
        quarter = g.groupby(g.index.tz_localize(None).to_period("Q")).sum()
        slope = np.cov(r, mix[r.index])[0, 1] / mix[r.index].var()
        beyond, gy, gc = pc.yearly(r - slope * mix[r.index]), pc.yearly(g), pc.yearly(gap["crossing"])
        rows.append({"reading": title, "trades": len(trades), "from": begin.date(),
                     **{k: base[k] for k in ("total_return", "return_a_year", "sharpe", "sharpe_low95", "sharpe_high95", "worst_fall")},
                     "halfway_return": curves["halfway"].iloc[-1] / 1e4 - 1, "crossing_return": cross["total_return"], "crossing_sharpe": cross["sharpe"],
                     "crossing_worst_fall": cross["worst_fall"], "volatility": r.std() * np.sqrt(52), "hold_size": hold_size, "hold_return": other["total_return"],
                     "hold_sharpe": other["sharpe"], "hold_worst_fall": other["worst_fall"], "gap_a_year": gy[0], "gap_low95": gy[1], "gap_high95": gy[2],
                     "gap_halfway": gap["halfway"].mean() * 52, "gap_crossing": gc[0], "gap_crossing_low95": gc[1], "gap_crossing_high95": gc[2],
                     "gap_first_half": g[g.index <= first.MIDDLE].sum(), "gap_second_half": g[g.index > first.MIDDLE].sum(),
                     "gap_without_best_quarter": quarter.sum() - quarter.max(), "slope": slope, "beyond_a_year": beyond[0], "beyond_low95": beyond[1],
                     "beyond_high95": beyond[2], "won_pct": (trades["result"] > 0).mean() * 100, "average_on_risk": trades["result"].mean() * 100,
                     "worst_week": r.min(), "worst_week_on": r.idxmin().date(),
                     "crash_2020": part(curves["limit"], *pd.to_datetime(["2020-02-15", "2020-03-21"], utc=True)).pipe(lambda c: c.iloc[-1] / c.iloc[0] - 1)})
        gaps[title] = g
        sheets.append(tearsheet.Reading(title, main, curves["limit"], lines={"Crossing the spread": curves["crossing"], "Holding the ETFs at the same risk": holding}))
    t = pd.DataFrame(rows)
    t["chance_if_no_edge"] = best_of_many(pd.DataFrame(gaps).fillna(0.0), tries=TRIES).to_numpy()
    t["passed"] = ((t["chance_if_no_edge"] < 0.05) & (t["gap_first_half"] > 0) & (t["gap_second_half"] > 0) & (t["gap_halfway"] > 0)
                   & (t["gap_without_best_quarter"] > 0) & (t["total_return"] > 0) & (t["worst_fall"] >= t["hold_worst_fall"]))
    tables = tearsheet.TABLES
    t.round(4).to_csv(tables / f"{NAME}_build.csv", index=False)
    v = by_vol(sales)
    v.round(3).to_csv(tables / f"{NAME}_volatility.csv", index=False)
    quoted = pd.DataFrame([{"market": s["market"], "weeks": s["weeks"], "credit_pct_of_width": s["credit"] / (s["sold"] - s["bought"]) * 100,
                            "crossing_pct_of_credit": s["cross"] / s["credit"] * 100, "fees_pct_of_credit": 2 * op.FEE / s["credit"] * 100,
                            "width_pct_of_price": (s["sold"] - s["bought"]) / s["spot"] * 100, "sold_below_price_pct": (1 - s["sold"] / s["spot"]) * 100}
                           for s in sales]).groupby(["market", "weeks"]).median().reset_index()
    quoted.round(3).to_csv(tables / f"{NAME}_terms.csv", index=False)
    skipped = pd.DataFrame([{"market": m, "weeks": k[0], "why": k[1], "sales": c} for m, x in done.items() for k, c in x[1].items()])
    skipped.to_csv(tables / f"{NAME}_skipped.csv", index=False)
    vol_chart(v, tearsheet.CHARTS / f"{NAME}_volatility.png")
    tearsheet.save(NAME, "Selling put spreads on share ETFs: cumulative P&L, share of starting account", sheets, main="Limit order filled at the middle")
    for x in (t.T, v, quoted, skipped):
        print(x.to_string(), end="\n\n")


if __name__ == "__main__":
    build()
