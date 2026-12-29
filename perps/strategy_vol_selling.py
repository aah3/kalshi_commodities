"""Backtest of selling straddles and iron condors on ETFs. Rule: docs/perps/rules/strategy-vol-selling.md.

python -m perps.study_vol_shock download          prices and volatility indexes, first
python -m perps.strategy_vol_selling buy --max 20 option quotes from Databento; costs money, about $16
python -m perps.strategy_vol_selling build        2013 to 2023; tables, statistics and chart
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from io import BytesIO

import numpy as np
import pandas as pd
import pyarrow as pa

from perps import config, databento, load, options as op, tearsheet, trend, vol_shock
from perps.backtest import Result
from perps.stats import best_of_many, by_period, daily_returns, part, summary, weekly_range
from perps.study_vol_shock import index_closes

NAME = "strategy_vol_selling"
GROUPS = {"shares": ["SPY", "QQQ", "IWM"], "metals": ["GLD", "SLV"], "oil": ["USO"]}
INDEX = {"GLD": "GVZ", "SLV": "VXSLV"}
KINDS = {"straddle": 1.0, "condor": 2.0}  # target size, times the account
READINGS = [(k, g, h) for k in KINDS for g, h in (("shares", False), ("metals", False), ("oil", False), ("metals", True))]
START, END, MIDDLE = pd.Timestamp("2013-04-01"), pd.Timestamp("2024-01-01"), pd.Timestamp("2018-08-15", tz="UTC")
SPLIT = pd.Timestamp("2020-04-28")
RAW, CLEAN = config.DATA_DIR / "raw" / "options", load.CLEAN / "options"
RECORD_BYTES, DOLLARS_A_GB = 80, 2.0


def calendar() -> pd.DatetimeIndex:
    """Last trading day of each week."""
    days = pd.DatetimeIndex(pd.read_parquet(load.CLEAN / "funds" / "SPY.parquet")["date"])
    days = days[(days >= START) & (days < END)].sort_values()
    week = days.to_period("W")
    return days[np.r_[week[1:] != week[:-1], True]]


def moment(day: pd.Timestamp) -> pd.Timestamp:
    """3:45 PM ET, or 12:45 on days that close at 1 PM."""
    thanksgiving = day.month == 11 and 23 <= day.day <= 29 and day.dayofweek == 4
    short = thanksgiving or (day.month, day.day) in ((7, 3), (12, 24))
    return (day + pd.Timedelta(hours=12 if short else 15, minutes=45)).tz_localize(config.EASTERN).tz_convert("UTC")


def request(symbol: str, day: pd.Timestamp) -> dict:
    at = moment(day)
    return {"dataset": "OPRA.PILLAR", "symbols": f"{symbol}.OPT", "stype_in": "parent", "schema": "cbbo-1m",
            "start": at.isoformat(), "end": (at + pd.Timedelta(minutes=1)).isoformat()}


def buy(limit: float) -> None:
    wanted = [(s, d) for g in GROUPS.values() for s in g for d in calendar()]
    wanted += [("USO1", d) for d in calendar() if SPLIT <= d < SPLIT + pd.Timedelta(days=50)]
    todo = [(s, d) for s, d in wanted if not (RAW / s / f"{d:%Y-%m-%d}.csv.zst").exists()]

    def cost(job):
        return float(databento.call("GET", "metadata.get_cost", params=request(*job)).text)

    sample = todo[:: max(len(todo) // 250, 1)]
    with ThreadPoolExecutor(40) as pool:
        guess = np.mean(list(pool.map(cost, sample))) * len(todo) if todo else 0.0
    print(f"{len(todo)} requests, about ${guess:.2f}")
    if guess > limit * 0.95:
        raise SystemExit("over the limit; nothing bought")

    def get(job):
        symbol, day = job
        body = databento.call("POST", "timeseries.get_range", data={
            **request(symbol, day), "stype_out": "instrument_id", "encoding": "csv", "compression": "zstd",
            "pretty_px": "true", "pretty_ts": "true", "map_symbols": "true"}).content
        path = RAW / symbol / f"{day:%Y-%m-%d}.csv.zst"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)

    with ThreadPoolExecutor(40) as pool:
        for i, _ in enumerate(pool.map(get, todo), 1):
            if i % 500 == 0:
                print(i, flush=True)


def clean() -> None:
    CLEAN.mkdir(parents=True, exist_ok=True)
    total = 0
    for symbol in [s for g in GROUPS.values() for s in g] + ["USO1"]:
        frames = []
        for path in sorted((RAW / symbol).glob("*.csv.zst")):
            body = path.read_bytes()
            if not body:
                continue
            rows = pd.read_csv(pa.CompressedInputStream(BytesIO(body), "zstd"), usecols=["symbol", "bid_px_00", "ask_px_00"])
            total += len(rows)
            if rows.empty:
                continue
            name = op.parse(rows["symbol"])
            rows = name.assign(day=pd.Timestamp(path.name[:10]), bid=rows["bid_px_00"].astype("float32"),
                               ask=rows["ask_px_00"].astype("float32"))
            frames.append(rows[rows["root"] == symbol].drop(columns="root"))
        frame = pd.concat(frames, ignore_index=True)
        frame["right"] = frame["right"].astype("category")
        frame.to_parquet(CLEAN / f"{symbol}.parquet", index=False)
        print(symbol, frame["day"].nunique(), "days", len(frame), "quotes")
    print(f"about ${total * RECORD_BYTES / 1e9 * DOLLARS_A_GB:.2f} by size")


def chains(symbol: str) -> dict[pd.Timestamp, pd.DataFrame]:
    rows = pd.read_parquet(CLEAN / f"{symbol}.parquet").astype({"right": str, "bid": float, "ask": float})
    return dict(iter(rows.groupby("day")))


def excess(symbol: str) -> pd.Series:
    """The ETF's index of returns above bills, by date."""
    d = trend.above_bills(symbol).set_index("end")["close"]
    d.index = (d.index - pd.Timedelta(hours=trend.DAY_END)).tz_localize(None)
    return d


def packages(job: tuple[str, str]) -> tuple[list[dict], dict]:
    """Every sale of one kind in one market, with its value each week until it closes. Per share of the ETF."""
    kind, symbol = job
    days, quotes = calendar(), chains(symbol)
    old = chains("USO1") if symbol == "USO" else {}
    index, out, skipped = excess(symbol), [], {}
    for day in days:
        sale = op.sell(kind, symbol, day, quotes[day], days) if day in quotes else "no data"
        if isinstance(sale, str):
            skipped[sale] = skipped.get(sale, 0) + 1
            continue
        marks, replaced, spot, last = [], 0, sale.spot, day
        for later in days[(days > day) & (days <= sale.close)]:
            split = symbol == "USO" and day < SPLIT <= later
            chain = (old if split else quotes).get(later)
            t = op.table(chain, sale.expiry) if chain is not None else pd.DataFrame()
            # With no strike quoted on both sides, carry the last price along. Downloaded prices are dividend-adjusted.
            seen = op.forward(t)
            spot, last = seen if seen == seen else spot * index[later] / index[last], later
            mid, paid, bad = op.value(sale, t, spot, later == sale.close)
            replaced += bad
            marks.append({"day": later, "mid": mid, "paid": paid})
        out.append({"market": symbol, "day": day, "close": sale.close, "days": (sale.expiry - day).days, "spot": sale.spot,
                    "legs": sale.legs, "credit_mid": sale.mid, "credit": sale.credit, "marks": marks, "replaced": replaced})
    return out, skipped


def high(symbol: str) -> pd.Series:
    """True on days after volatility closed above its past-year median."""
    v = index_closes(INDEX[symbol])
    v.index = (v.index - pd.Timedelta(hours=trend.DAY_END)).tz_localize(None)
    v = v[v.index < END]
    known = v.rolling(vol_shock.YEAR).median()
    return (v > known).where(known.notna(), False).astype(bool).shift(1, fill_value=False)


def simulate(kind: str, sales: list[dict], markets: int, costs: float = 1.0) -> tuple[Result, pd.DataFrame]:
    """Weekly account from $10,000. ``costs`` multiplies the distance from mid prices and the fees."""
    legs = 2 if kind == "straddle" else 4
    start, equity, book, opened = 10_000.0, {}, [], {}
    for s in sales:
        opened.setdefault(s["day"], []).append(s)
    cash, fills, trades = start, [], []
    for day in calendar():
        now = 0.0
        for b in book:
            m = b["marks"][day]
            if day == b["close"]:
                spread, fee = (m["paid"] - m["mid"]) * costs, legs * op.FEE * costs
                cash -= b["units"] * (m["mid"] + spread + fee)
                fills.append((b["id"], day, b["units"], m["mid"], b["units"] * fee, b["units"] * spread))
                trades.append({"market": b["market"], "opened": b["day"], "closed": day,
                               "result_pct": (b["got"] - m["mid"] - spread - fee) / b["spot"] * 100})
            else:
                now += b["units"] * m["mid"]
        book = [b for b in book if day != b["close"]]
        worth = cash - now
        for s in opened.get(day, []):
            units = KINDS[kind] * worth / markets / op.WEEKS_OPEN / s["spot"]
            spread, fee = (s["credit_mid"] - s["credit"]) * costs, legs * op.FEE * costs
            got = s["credit_mid"] - spread - fee
            cash += units * got
            now += units * s["credit_mid"]
            name = f"{s['market']} {s['day']:%Y-%m-%d}"
            fills.append((name, day, -units, s["credit_mid"], units * fee, units * spread))
            book.append({**s, "units": units, "got": got, "id": name, "marks": {m["day"]: m for m in s["marks"]}})
        equity[day] = cash - now
    stamp = pd.Timedelta(hours=20)
    curve = pd.Series(equity)
    curve.index = curve.index.tz_localize("UTC") + stamp
    frame = pd.DataFrame(fills, columns=["market", "time", "quantity", "mid", "fee", "spread"]).assign(slippage=0.0)
    frame["time"] = frame["time"].dt.tz_localize("UTC") + stamp
    none = pd.DataFrame({"market": pd.Series(dtype=str), "time": pd.Series(dtype="datetime64[ns, UTC]"), "paid": pd.Series(dtype=float)})
    return Result(equity=curve, fills=frame, payments=none, price_moves=cash - start, liquidations=0), pd.DataFrame(trades)


def weekly(x: pd.Series) -> pd.Series:
    return x.pct_change().dropna()


def asset(group: str) -> pd.Series:
    """Weekly return above bills of what the group's options are on."""
    names = {"shares": ["SPY"], "metals": ["GLD", "SLV"], "oil": ["USO"]}[group]
    days = calendar().tz_localize("UTC") + pd.Timedelta(hours=trend.DAY_END)
    r = pd.DataFrame({n: trend.above_bills(n).set_index("end")["close"].reindex(days, method="ffill").pct_change() for n in names})
    out = r.mean(axis=1)
    out.index = out.index - pd.Timedelta(hours=1)
    return out.dropna()


def beyond_asset(r: pd.Series, group: str) -> dict:
    """What is left after the ETF's own move that week."""
    both = pd.DataFrame({"r": r, "x": asset(group)}).dropna()
    slope = np.cov(both["r"], both["x"])[0, 1] / both["x"].var()
    left = (both["r"] - slope * both["x"]).rename("left").rename_axis("time").reset_index()
    low, high_ = weekly_range(left, "time", "left")
    return {"slope": slope, "beyond_a_year": left["left"].mean() * 52, "beyond_low95": low * 52, "beyond_high95": high_ * 52}


def title(r: tuple) -> str:
    kind, group, only_high = r
    return f"{'Straddles' if kind == 'straddle' else 'Iron condors'}, {group}{', high volatility only' if only_high else ''}"


def build() -> None:
    jobs = [(k, s) for k in KINDS for g in GROUPS.values() for s in g]
    with ProcessPoolExecutor(4) as pool:
        done = dict(zip(jobs, pool.map(packages, jobs), strict=True))
    skipped = pd.DataFrame([{"kind": k, "market": s, "sold": len(v[0]), "quotes_replaced": sum(x["replaced"] for x in v[0]), **v[1]}
                            for (k, s), v in done.items()]).fillna(0)
    rows, sheets, returns, every = [], [], {}, []
    for reading in READINGS:
        kind, group, only_high = reading
        markets = GROUPS[group]
        sales = [x for m in markets for x in done[kind, m][0]
                 if x["close"] < END and (not only_high or high(m).get(x["day"], False))]
        (main, trades), (dear, _), (free, _) = (simulate(kind, sales, len(markets), c) for c in (1.0, 1.5, 0.0))
        first = main.fills["time"].min()
        curve = part(main.equity, first)
        r = weekly(curve)
        quarters = by_period(curve, "Q")
        base = summary(curve)
        rows.append({"reading": title(reading), "sales": len(trades), "from": first.date(), "to": curve.index[-1].date(),
                     **{k: base[k] for k in ("total_return", "return_a_year", "sharpe", "sharpe_low95", "sharpe_high95", "worst_fall")},
                     "first_half": part(curve, None, MIDDLE).iloc[-1] / curve.iloc[0] - 1,
                     "second_half": curve.iloc[-1] / part(curve, None, MIDDLE).iloc[-1] - 1,
                     "return_1.5x_costs": part(dear.equity, first).iloc[-1] / 1e4 - 1, "return_no_costs": part(free.equity, first).iloc[-1] / 1e4 - 1,
                     "without_best_quarter": (1 + base["total_return"]) / (1 + quarters.max()) - 1, "worst_week": r.min(), "worst_week_on": r.idxmin().date(),
                     **beyond_asset(r, group), "won_pct": (trades["result_pct"] > 0).mean() * 100, "average_pct": trades["result_pct"].mean(),
                     "worst_pct": trades["result_pct"].min()})
        returns[title(reading)] = daily_returns(curve)
        every.append(trades.assign(reading=title(reading)))
        sheets.append(tearsheet.Reading(title(reading), main, curve, lines={"Before spread and fees": part(free.equity, first)}))
    t = pd.DataFrame(rows)
    t["chance_if_no_edge"] = best_of_many(pd.DataFrame(returns).fillna(0.0), tries=len(READINGS)).to_numpy()
    t["passed"] = ((t["chance_if_no_edge"] < 0.05) & (t["first_half"] > 0) & (t["second_half"] > 0) & (t["return_1.5x_costs"] > 0)
                   & (t["without_best_quarter"] > 0) & (t["beyond_low95"] > 0) & (t["worst_fall"] > -0.5))
    t.round(4).to_csv(tearsheet.TABLES / f"{NAME}_build.csv", index=False)
    skipped.to_csv(tearsheet.TABLES / f"{NAME}_skipped.csv", index=False)
    trades = pd.concat(every)
    by = trades.groupby(["reading", "market"])["result_pct"].agg(["size", "mean", "min"]).reset_index()
    by.round(4).to_csv(tearsheet.TABLES / f"{NAME}_markets.csv", index=False)
    tearsheet.save(NAME, "Selling volatility on ETFs: cumulative P&L, share of starting account", sheets, main="Net of all costs")
    print(t.T.to_string(), skipped.to_string(), by.to_string(), sep="\n\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["buy", "clean", "build"])
    parser.add_argument("--max", type=float, default=0.0, help="most dollars to spend")
    args = parser.parse_args()
    if args.step == "buy":
        buy(args.max)
        clean()
    else:
        {"clean": clean, "build": build}[args.step]()


if __name__ == "__main__":
    main()
