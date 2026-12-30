"""Options by volatility regime. Rule: docs/perps/rules/strategy-vol-regimes.md.

Needs the option quotes and ``python -m perps.strategy_vol_hedged implied``. Nothing is downloaded.

python -m perps.strategy_vol_regimes legs     regimes and every option leg, saved for the next step
python -m perps.strategy_vol_regimes build    tables, statistics and the tearsheet
python -m perps.strategy_vol_regimes charts   regimes and P&L of every kind of position
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from perps import load, options as op, strategy_put_spreads as ps, strategy_puts_collars as pc, strategy_vol_hedged as hedged
from perps import strategy_vol_selling as first, tearsheet, vol_regime
from perps.backtest import Result
from perps.stats import best_of_many, summary

NAME = "strategy_vol_regimes"
INDEX = {"SPY": "VIX", "QQQ": "VXN", "IWM": "RVX"}
WEEKS, LONG = (2, 4, 6), (0.20, 0.30, 0.40)
PAIRS = ((0.25, 0.10), (0.30, 0.15), (0.40, 0.20), (0.40, 0.10))
GOALS = {"P": (0.10, 0.15, 0.20, 0.25, 0.30, 0.40), "C": LONG}
MISS, TRIES = 0.05, 92
CASES = {"before": (0.0, 0.0), "limit": (0.0, 1.0), "halfway": (0.5, 1.0), "crossing": (1.0, 1.0)}  # share of the spread paid, fees
STORE = load.CLEAN / "options" / "regimes"
SELL_SPREAD = [("P", 0.25, -1), ("P", 0.10, 1)]
STYLE = {"font.family": "DejaVu Sans", "font.size": 9, "text.color": tearsheet.INK, "axes.labelcolor": tearsheet.QUIET, "xtick.color": tearsheet.QUIET, "ytick.color": tearsheet.QUIET}
Legs = list[tuple[str, float, int]]


def structures(d: float) -> dict[str, tuple[Legs, Legs]]:
    """Legs in the low and in the high regime, with bought options at delta ``d``."""
    call, put = [("C", d, 1)], [("P", d, 1)]
    return {"Regime options": (call, put),
            "Put spread plus regime options": (SELL_SPREAD + call, SELL_SPREAD + put),
            "Same, closed when the regime changes": (SELL_SPREAD + call, SELL_SPREAD + put),
            "Own volatility when low, sell when high": (call, SELL_SPREAD),
            "Paid-for call, cheaper put": (SELL_SPREAD + call, put + [("P", 0.10, -1)]),
            "Shares, insured when high": ([], put)}


def legs_of(symbol: str, days: pd.DatetimeIndex | None = None, quotes: dict | None = None, smiles: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row for each option, entry week and later week: quotes at entry and worth since."""
    if days is None:
        days, quotes, smiles = first.calendar(), first.chains(symbol), pd.read_parquet(hedged.IMPLIED / f"{symbol}.parquet")
    prices, smiles = ps.real_prices(symbol)["close"], dict(iter(smiles.groupby(["day", "expiry"])))
    tables, rows = {}, []
    for i, day in enumerate(days):
        for n in WEEKS:
            if i + n >= len(days):
                continue
            end = days[i + n]
            expiry = next((e for e in (end, end + pd.Timedelta(days=1)) if (day, e) in smiles), None)
            if expiry is None:
                continue
            s = smiles[day, expiry]
            for right, goals in GOALS.items():
                side = s[s["right"] == right]
                if side.empty:
                    continue
                for goal in goals:
                    miss = (side["delta"].abs() - goal).abs()
                    if miss.min() > MISS:
                        continue
                    o = side.loc[miss.idxmin()]
                    k = float(o["strike"])
                    base = {"market": symbol, "day": day, "weeks": n, "right": right, "goal": goal, "strike": k, "spot": float(o["forward"]),
                            "delta": float(o["delta"]), "end": end}
                    rows.append({**base, "at": day, "mid": (o["bid"] + o["ask"]) / 2, "half": (o["ask"] - o["bid"]) / 2, "bid": o["bid"], "ask": o["ask"]})
                    for w in days[i + 1:i + n]:
                        if (w, expiry) not in tables:
                            tables[w, expiry] = op.table(quotes[w], expiry)
                        t, real = tables[w, expiry], op.worth(right, k, prices[w])
                        bid, ask = (t.at[k, (x, right)] if k in t.index and (x, right) in t.columns else np.nan for x in ("bid", "ask"))
                        bid = bid if bid > 0 else 0.0
                        if not ask > 0 or ask < bid or ask > real + max(3 * bid, op.OUT_OF_LINE * prices[w]) + 1:
                            bid, ask = max(real - op.PENALTY * prices[w], 0.0), real + op.PENALTY * prices[w]
                        rows.append({**base, "at": w, "mid": max((bid + ask) / 2, real), "half": (ask - bid) / 2, "bid": bid, "ask": ask})
                    real = op.worth(right, k, prices[end])
                    rows.append({**base, "at": end, "mid": real, "half": 0.0, "bid": real, "ask": real})
    return pd.DataFrame(rows)


def save_legs(symbol: str) -> str:
    STORE.mkdir(parents=True, exist_ok=True)
    vol_regime.regime(INDEX[symbol]).to_parquet(STORE / f"{INDEX[symbol]}.parquet")
    d = legs_of(symbol)
    d.to_parquet(STORE / f"legs_{symbol}.parquet", index=False)
    return f"{symbol}: {len(d):,} rows"


def before(regime: pd.DataFrame, day: pd.Timestamp) -> int:
    """The regime at the last close before ``day``."""
    return int(regime["high"].to_numpy()[regime.index.searchsorted(day) - 1])


class Book:
    """All legs and regimes, looked up by entry."""

    def __init__(self, legs: pd.DataFrame, regimes: dict[str, pd.DataFrame], days: pd.DatetimeIndex | None = None):
        self.days = first.calendar() if days is None else days
        self.high = {(m, d): before(r, d) for m, r in regimes.items() for d in self.days}
        self.legs: dict = {}
        legs = legs.sort_values(["market", "day", "weeks", "right", "goal", "at"])
        for key, g in legs.groupby(["market", "day", "weeks", "right", "goal"], sort=False):
            self.legs[key] = {"strike": g["strike"].iloc[0], "spot": g["spot"].iloc[0], "delta": g["delta"].iloc[0], "bid": g["bid"].iloc[0], "ask": g["ask"].iloc[0],
                              "at": list(g["at"]), "mid": g["mid"].to_numpy(), "half": g["half"].to_numpy()}
        self.packs: dict = {}

    def package(self, market: str, day: pd.Timestamp, weeks: int, wanted: Legs) -> dict | None:
        """Net legs as one position: worth and half-spread at each weekly date. None if a leg cannot be had."""
        key = (market, day, weeks, tuple(wanted))
        if key not in self.packs:
            self.packs[key] = self._package(market, day, weeks, wanted)
        return self.packs[key]

    def _package(self, market, day, weeks, wanted):
        net: dict = {}
        for right, goal, side in wanted:
            leg = self.legs.get((market, day, weeks, right, goal))
            if leg is None:
                return None
            held = net.setdefault((right, leg["strike"]), [leg, 0])
            held[1] += side
        net = {k: v for k, v in net.items() if v[1]}
        if not net or any(v["bid"] <= 0 or (s < 0 and v["bid"] < v["ask"] / 2) for v, s in net.values()):
            return None
        some = next(iter(net.values()))[0]
        return {"market": market, "day": day, "at": some["at"], "spot": some["spot"], "count": sum(abs(s) for _, s in net.values()),
                "mid": sum(s * v["mid"] for v, s in net.values()), "half": sum(abs(s) * v["half"] for v, s in net.values()),
                "tilt": sum(s * v["delta"] for v, s in net.values()), "settled": sum(abs(s) for v, s in net.values() if v["mid"][-1] > 0)}


def simulate(book: Book, low: Legs, high: Legs, weeks: int, case: str = "limit", switch: bool = False, shares: pd.DataFrame | None = None,
             markets: tuple = tuple(INDEX), size: tuple[float, float] = (1.0, 1.0)) -> tuple[Result, pd.DataFrame]:
    """Weekly account from $10,000. ``shares``: weekly ETF returns, if the ETFs are held as well. ``size``: in regime 0 and in 1."""
    cross, fees = CASES[case]
    cash, held, equity, fills, trades, flows = 1e4, [], {}, [], [], []
    worth, invested = 1e4, 0.0
    for day in book.days:
        if shares is not None and invested:
            gain = float(sum(invested / len(markets) * shares.at[day, m] for m in markets))
            cash += gain
            flows.append(("ETFs", day, -gain))
        now, keep = 0.0, []
        for p, u, start, paid in held:
            j = p["at"].index(day)
            last = j == len(p["at"]) - 1
            if last or (switch and book.high[p["market"], day] != start):
                spread = cross * p["half"][j]
                fee = fees * (0.01 * p["settled"] if last else op.FEE * p["count"])
                cash += u * (p["mid"][j] - spread - fee)
                fills.append((p["id"], day, -u, p["mid"][j], u * fee, u * spread))
                trades.append({"market": p["market"], "day": p["day"], "high": start, "result_pct": (p["mid"][j] - spread - fee - paid) / p["spot"] * 100})
            else:
                now += u * p["mid"][j]
                keep.append((p, u, start, paid))
        held, worth = keep, cash + now
        for m in markets:
            state = book.high[m, day]
            legs = high if state else low
            p = book.package(m, day, weeks, legs) if legs else None
            if p is None:
                continue
            u = size[state] * worth / len(markets) / weeks / p["spot"]
            spread, fee = cross * p["half"][0], fees * op.FEE * p["count"]
            cash -= u * (p["mid"][0] + spread + fee)
            now += u * p["mid"][0]
            p = {**p, "id": f"{m} {day:%Y-%m-%d}"}
            fills.append((p["id"], day, u, p["mid"][0], u * fee, u * spread))
            held.append((p, u, state, p["mid"][0] + spread + fee))
        equity[day] = cash + now
        invested = equity[day] if shares is not None else 0.0
    curve = pd.Series(equity)
    curve.index = curve.index.tz_localize("UTC") + pc.STAMP
    frame = pd.DataFrame(fills, columns=["market", "time", "quantity", "mid", "fee", "spread"]).assign(slippage=0.0)
    paid_ = pd.DataFrame(flows, columns=["market", "time", "paid"]).astype({"time": "datetime64[ns]", "paid": float})
    for x in (frame, paid_):
        x["time"] = x["time"].dt.tz_localize("UTC") + pc.STAMP
    return Result(equity=curve, fills=frame, payments=paid_, price_moves=cash - 1e4, liquidations=0), pd.DataFrame(trades)


def etf_returns(days: pd.DatetimeIndex | None = None) -> pd.DataFrame:
    r = pd.DataFrame({m: first.excess(m).reindex(first.calendar() if days is None else days, method="ffill").pct_change() for m in INDEX}).fillna(0.0)
    return r


def stamped(x: pd.Series) -> pd.Series:
    return x.set_axis(x.index.tz_localize("UTC") + pc.STAMP)


def beyond(curve: pd.Series, mix: pd.Series) -> tuple[float, pd.Series]:
    """Slope on the ETFs and the weekly return left after it."""
    r = curve.pct_change().dropna()
    x = mix[r.index]
    slope = float(np.cov(r, x)[0, 1] / x.var())
    return slope, r - slope * x


def combinations() -> list[dict]:
    out = [{"name": "Put spread, always", "deltas": f"{a:.2f}/{b:.2f}", "weeks": n, "low": [("P", a, -1), ("P", b, 1)], "high": [("P", a, -1), ("P", b, 1)],
            "main": (a, b, n) == (0.25, 0.10, 4)} for a, b in PAIRS for n in WEEKS]
    for d in LONG:
        for name, (low, high) in structures(d).items():
            out += [{"name": name, "deltas": f"{d:.2f}", "weeks": n, "low": low, "high": high, "main": (d, n) == (0.30, 4)} for n in WEEKS]
    return out


def run_case(job) -> tuple[Result, pd.DataFrame]:
    book, c, case, shares, markets = job
    return simulate(book, c["low"], c["high"], c["weeks"], case, c["name"].startswith("Same"), shares if c["name"].startswith("Shares") else None, markets)


def pieces(book: Book) -> pd.DataFrame:
    """Each option on its own by regime at purchase or sale, % of the ETF's price, limit order; and next to shares of the same exposure."""
    kinds = {**{f"buy call {d:.2f}": [("C", d, 1)] for d in LONG}, **{f"buy put {d:.2f}": [("P", d, 1)] for d in LONG}, "sell put spread 0.25/0.10": SELL_SPREAD}
    closes = {m: ps.real_prices(m)["close"] for m in INDEX}
    rows = []
    for n in WEEKS:
        for kind, legs in kinds.items():
            d = []
            for m in INDEX:
                for day in book.days:
                    p = book.package(m, day, n, legs)
                    if p is None:
                        continue
                    made = (p["mid"][-1] - p["mid"][0] - op.FEE * p["count"] - 0.01 * p["settled"]) / p["spot"] * 100
                    move = (closes[m][p["at"][-1]] / closes[m][day] - 1) * 100
                    d.append((day, book.high[m, day], made, made - p["tilt"] * move, move))
            d = pd.DataFrame(d, columns=["day", "high", "made", "left", "move"])
            for state, g in d.groupby("high"):
                g = g.reset_index(drop=True)
                low, high = ps.quarter_range(g["made"], g["day"])
                llow, lhigh = ps.quarter_range(g["left"], g["day"])
                rows.append({"weeks": n, "option": kind, "regime": "high" if state else "low", "trades": len(g), "made_pct": g["made"].mean(), "low95": low, "high95": high,
                             "won_pct": (g["made"] > 0).mean() * 100, "beyond_shares_pct": g["left"].mean(), "beyond_low95": llow, "beyond_high95": lhigh, "etf_move_pct": g["move"].mean()})
    return pd.DataFrame(rows)


def all_legs() -> pd.DataFrame:
    return pd.concat([pd.read_parquet(STORE / f"legs_{m}.parquet") for m in INDEX])


def build(name_: str = NAME, book: Book | None = None, combos: list[dict] | None = None, tries: int = TRIES,
          title: str = "Options by volatility regime", calm_name: str = "ETFs, only in the low regime") -> pd.DataFrame:
    """Tables, statistics and tearsheet under ``name_``. Combinations may carry their own ``book``."""
    regimes = {m: pd.read_parquet(STORE / f"{i}.parquet") for m, i in INDEX.items()}
    book, shares, everything = book or Book(all_legs(), regimes), etf_returns(), tuple(INDEX)
    mix = stamped(shares.mean(axis=1))
    calm = stamped(sum(shares[m] * (1 - pd.Series({d: book.high[m, d] for d in book.days}).shift(1, fill_value=0)) for m in INDEX) / 3)
    begin = mix.index[0]
    etfs, calm_only = pc.grow(mix.iloc[1:], begin), pc.grow(calm.iloc[1:], begin)
    combos = combos or combinations()
    rows, left, mains = [], {}, {}
    for i, c in enumerate(combos):
        curves = {k: run_case((c.get("book", book), c, k, shares, everything))[0].equity for k in (CASES if c["main"] else ("limit", "crossing"))}
        s = summary(curves["limit"])
        slope, rest = beyond(curves["limit"], mix)
        low, high = pc.yearly(rest)[1:]
        left[i] = rest
        rows.append({"structure": c["name"], **({"span": c["span"]} if "span" in c else {}), "deltas": c["deltas"], "weeks": c["weeks"], "main": c["main"], **{k: s[k] for k in ("total_return", "return_a_year", "sharpe", "worst_fall")},
                     "crossing_return": curves["crossing"].iloc[-1] / 1e4 - 1, "slope": slope, "beyond_a_year": rest.mean() * 52, "beyond_low95": low, "beyond_high95": high,
                     "first_half": rest[rest.index <= first.MIDDLE].mean() * 52, "second_half": rest[rest.index > first.MIDDLE].mean() * 52})
        if c["main"]:
            mains[c["name"]] = (c, curves)
    grid = pd.DataFrame(rows)
    grid["chance_if_no_edge"] = best_of_many(pd.DataFrame(left).fillna(0.0), tries=tries).to_numpy()
    grid.round(4).to_csv(tearsheet.TABLES / f"{name_}_grid.csv", index=False)
    hold = summary(etfs)
    out, sheets, by = [], [], []
    for name, (c, curves) in mains.items():
        g = grid[(grid["structure"] == name) & grid["main"]].iloc[0]
        result, trades = run_case((book, c, "limit", shares, everything))
        r = curves["limit"].pct_change().dropna()
        size, same = pc.same_risk(r, mix)
        same_curve = pc.grow(same, begin)
        rest = beyond(curves["limit"], mix)[1]
        quarter = rest.groupby(rest.index.tz_localize(None).to_period("Q")).sum()
        s, half = summary(curves["limit"]), beyond(curves["halfway"], mix)[1].mean() * 52
        part_ = lambda x, a, b: x[:b].iloc[-1] / x[:a].iloc[-1] - 1  # noqa: E731
        out.append({"structure": name, "trades": len(trades), "before_costs": curves["before"].iloc[-1] / 1e4 - 1, "limit": s["total_return"], "crossing": g["crossing_return"],
                    "sharpe": s["sharpe"], "sharpe_low95": s["sharpe_low95"], "sharpe_high95": s["sharpe_high95"], "worst_fall": s["worst_fall"], "volatility": r.std() * np.sqrt(52),
                    "slope": g["slope"], "slope_when_etfs_rise": float(np.polyfit(mix[r.index][mix[r.index] > 0], r[mix[r.index] > 0], 1)[0]),
                    "slope_when_etfs_fall": float(np.polyfit(mix[r.index][mix[r.index] < 0], r[mix[r.index] < 0], 1)[0]),
                    "beyond_a_year": g["beyond_a_year"], "beyond_low95": g["beyond_low95"], "beyond_high95": g["beyond_high95"], "beyond_halfway": half,
                    "first_half": g["first_half"], "second_half": g["second_half"], "without_best_quarter": quarter.sum() - quarter.max(), "chance_if_no_edge": g["chance_if_no_edge"],
                    "same_risk_size": size, "same_risk_return": same_curve.iloc[-1] / 1e4 - 1, "same_risk_worst_fall": summary(same_curve)["worst_fall"],
                    "crash_2020": part_(curves["limit"], "2020-02-15", "2020-03-21"), "fall_2022": part_(curves["limit"], "2022-01-01", "2022-10-15"),
                    "rally_2020_21": part_(curves["limit"], "2020-03-21", "2021-12-31")})
        sheets.append(tearsheet.Reading(name, result, curves["limit"], lines={"Crossing the spread": curves["crossing"], "Holding the ETFs at the same risk": same_curve}))
        for m in INDEX:
            one = run_case((book, c, "limit", shares, (m,)))[0].equity
            x = summary(one)
            by.append({"structure": name, "market": m, **{k: x[k] for k in ("total_return", "sharpe", "worst_fall")}})
    t = pd.DataFrame(out)
    t["passed"] = ((t["chance_if_no_edge"] < 0.05) & (t["first_half"] > 0) & (t["second_half"] > 0) & (t["beyond_halfway"] > 0) & (t["without_best_quarter"] > 0)
                   & (t["sharpe"] > hold["sharpe"]) & (t["worst_fall"] >= t["same_risk_worst_fall"]))
    t.round(4).to_csv(tearsheet.TABLES / f"{name_}_build.csv", index=False)
    pd.DataFrame(by).round(4).to_csv(tearsheet.TABLES / f"{name_}_markets.csv", index=False)
    piece = pieces(book)
    piece.round(4).to_csv(tearsheet.TABLES / f"{name_}_pieces.csv", index=False)
    bench = pd.DataFrame([{"held": n, **summary(c), "crash_2020": c[:"2020-03-21"].iloc[-1] / c[:"2020-02-15"].iloc[-1] - 1,
                           "fall_2022": c[:"2022-10-15"].iloc[-1] / c[:"2022-01-01"].iloc[-1] - 1, "rally_2020_21": c[:"2021-12-31"].iloc[-1] / c[:"2020-03-21"].iloc[-1] - 1}
                          for n, c in (("ETFs", etfs), (calm_name, calm_only))])
    bench.round(4).to_csv(tearsheet.TABLES / f"{name_}_holding.csv", index=False)
    pd.DataFrame({**{n: c["limit"] for n, (_, c) in mains.items()}, "ETFs": etfs, calm_name: calm_only}).to_parquet(STORE / f"{name_}_curves.parquet")
    tearsheet.save(name_, f"{title}: cumulative P&L, share of starting account", sheets, main="Limit order filled at the middle")
    page = tearsheet.PAGES / f"{name_}-statistics.md"
    text = page.read_text().replace("Funding received a year", "Return on the ETFs held a year").replace("Time in the market", "Time with options open")
    page.write_text("\n".join(line for line in text.split("\n") if not line.startswith("| Turnover")))
    for x in (t.T, bench.T, grid, piece, pd.DataFrame(by)):
        print(x.to_string(), end="\n\n")
    return t


def shade(ax, both: pd.Series) -> None:
    """Grey where ``both`` (0 or 1 by date) is 1."""
    ax.fill_between(both.index, 0, 1, where=both.to_numpy() > 0, step="post", transform=ax.get_xaxis_transform(), color="#ececec", lw=0, zorder=0)


def dress(ax, title: str = "", percent: bool = False) -> None:
    ax.set_title(title, loc="left", fontsize=10.5, weight="bold", color=tearsheet.INK)
    ax.grid(axis="y", color=tearsheet.GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)
    if percent:
        ax.axhline(0, color="#b0b0b0", lw=1, zorder=1)
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:+.0f}%" if v else "0%")


def finish(figure, name: str, title: str) -> None:
    import matplotlib.pyplot as plt

    figure.suptitle(title, x=0.01, ha="left", fontsize=13, weight="bold")
    figure.tight_layout(rect=(0, 0, 1, 0.985), h_pad=1.2)
    figure.savefig(tearsheet.CHARTS / f"{name}.png", dpi=130, facecolor=tearsheet.SURFACE, metadata={"Software": None})
    plt.close(figure)


def regime_chart(regimes: dict[str, pd.DataFrame], name: str, title: str, words: tuple[str, str, str]) -> None:
    """Level, chance and 0/1 of each index. ``words``: the state, and what 1 and 0 are called."""
    import matplotlib.pyplot as plt

    blue, orange, _ = tearsheet.SERIES
    figure, axes = plt.subplots(6, 1, figsize=(12, 12), sharex=True, facecolor=tearsheet.SURFACE, height_ratios=(3, 1.3) * 3)
    for (m, r), ax, step in zip(regimes.items(), axes[::2], axes[1::2]):
        shade(ax, r["high"])
        ax.plot(r["level"], color=blue, lw=1.3)
        ax.set_yscale("log")
        ax.set_yticks([10, 15, 20, 30, 50, 80], ["10", "15", "20", "30", "50", "80"])
        ax.minorticks_off()
        changes = int((r["high"].diff().abs() == 1).sum())
        dress(ax, f"{INDEX[m]} (for {m}): {words[1]} on {r['high'].mean():.0%} of days, {changes} changes")
        step.plot(r["chance"], color=orange, lw=1, label=f"Chance of {words[0]}")
        step.step(r.index, r["high"], where="post", color=tearsheet.INK, lw=1.3, label=f"Regime: 1 {words[1]}, 0 {words[2]}")
        step.axhline(0.5, color="#b0b0b0", lw=0.8, ls=":")
        step.set_yticks([0, 0.5, 1])
        step.set_ylim(-0.08, 1.08)
        dress(step)
    axes[1].legend(loc="lower right", bbox_to_anchor=(1.0, 0.98), frameon=False, ncol=2, fontsize=8.5)
    axes[0].set_xlim(next(iter(regimes.values())).index[0], next(iter(regimes.values())).index[-1])
    finish(figure, name, title)


def charts() -> None:
    """Regimes; put spreads by combination; bought options and mixes by delta."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    legs = pd.concat([pd.read_parquet(STORE / f"legs_{m}.parquet") for m in INDEX])
    regimes = {m: pd.read_parquet(STORE / f"{i}.parquet") for m, i in INDEX.items()}
    book, shares = Book(legs, regimes), etf_returns()
    begin, end = book.days[0], book.days[-1]
    regimes = {m: r[begin:end] for m, r in regimes.items()}
    high = (pd.DataFrame({m: r["high"] for m, r in regimes.items()}).ffill().sum(axis=1) >= 2).astype(int)
    percent = lambda c: (c.set_axis(c.index.tz_localize(None)) / 1e4 - 1) * 100  # noqa: E731
    line = lambda low, high_, n, held=False: percent(simulate(book, low, high_, n, shares=shares if held else None)[0].equity)  # noqa: E731
    keep = lambda figure, name, title: finish(figure, f"{NAME}_{name}", title)  # noqa: E731
    with plt.rc_context(STYLE):
        regime_chart(regimes, f"{NAME}_regimes", "Volatility regimes from a Markov switching model (grey: high volatility)", ("high volatility", "high", "low"))

        figure, axes = plt.subplots(2, 2, figsize=(12, 7.4), sharex=True, sharey=True, facecolor=tearsheet.SURFACE)
        for ax, (a, b) in zip(axes.flat, PAIRS):
            shade(ax, high)
            for n, color in zip(WEEKS, tearsheet.SERIES):
                ax.plot(line([("P", a, -1), ("P", b, 1)], [("P", a, -1), ("P", b, 1)], n), color=color, lw=1.6, label=f"{n} weeks to expiry")
            dress(ax, f"Sell {a:.2f} delta, buy {b:.2f} delta", percent=True)
        axes[0, 0].legend(loc="upper left", frameon=False)
        axes[0, 0].set_xlim(begin, end)
        keep(figure, "put_spreads", "Selling put spreads every week: cumulative P&L by expiry and strikes (grey: high volatility)")

        panels = [("Buy calls in low volatility only", lambda d: ([("C", d, 1)], []))]
        panels += [("Buy puts in high volatility only", lambda d: ([], [("P", d, 1)]))]
        panels += [(t, lambda d, n=n: structures(d)[n]) for n, t in (
            ("Regime options", "Calls in low, puts in high"), ("Put spread plus regime options", "Put spread always, plus calls in low, puts in high"),
            ("Own volatility when low, sell when high", "Calls in low, put spread sold in high"), ("Paid-for call, cheaper put", "Put spread and calls in low, put spread bought in high"),
            ("Shares, insured when high", "ETFs held always, plus puts in high"))]
        figure, axes = plt.subplots(4, 2, figsize=(12, 13), sharex=True, facecolor=tearsheet.SURFACE)
        for ax, (title, make) in zip(axes.flat, panels):
            shade(ax, high)
            held = title.startswith("ETFs")
            for d, color in zip(LONG, tearsheet.SERIES):
                ax.plot(line(*make(d), 4, held), color=color, lw=1.6, label=f"{d:.2f} delta options bought")
            if held:
                etf = percent(pc.grow(stamped(shares.mean(axis=1)).iloc[1:], stamped(shares.mean(axis=1)).index[0]))
                ax.plot(etf, color="#8a8a8a", lw=1.4)
                ax.annotate("ETFs alone", (etf.index[-1], etf.iloc[-1]), xytext=(-4, 5), textcoords="offset points", ha="right", color=tearsheet.QUIET, fontsize=8.5)
            else:
                ax.set_ylim(-48, 48)
            dress(ax, title, percent=True)
        last = axes.flat[-1]
        last.step(high.index, high, where="post", color=tearsheet.INK, lw=1.3)
        last.set_yticks([0, 1], ["0 low", "1 high"])
        last.set_ylim(-0.1, 1.1)
        dress(last, "Regime of at least two of the three indexes")
        axes[0, 0].legend(loc="upper left", frameon=False)
        axes[0, 0].set_xlim(begin, end)
        keep(figure, "options", "Options by volatility regime, 4 weeks to expiry: cumulative P&L (grey: high volatility)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["legs", "build", "charts"])
    step = parser.parse_args().step
    if step == "legs":
        with ProcessPoolExecutor(3) as pool:
            print(*pool.map(save_legs, INDEX), sep="\n")
    else:
        {"build": build, "charts": charts}[step]()


if __name__ == "__main__":
    main()
