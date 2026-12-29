"""Put spreads sold only when volatility is high, on 2024 to 2026. Rule: docs/perps/rules/check-put-spreads-high-vol.md.

python -m perps.check_put_spreads buy --max 2    option quotes from Databento; costs money, about $1
python -m perps.check_put_spreads build          tables, statistics and chart
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import numpy as np
import pandas as pd
import pyarrow as pa

from perps import config, databento, load, options as op, strategy_put_spreads as ps, strategy_puts_collars as pc, strategy_vol_hedged as hedged
from perps import strategy_vol_selling as first, tearsheet
from perps.backtest import Result
from perps.stats import summary

NAME = "check_put_spreads"
CUTS = {"SPY": ("VIX", 22.33), "QQQ": ("VXN", 27.04), "IWM": ("RVX", 27.55)}
WEEKS = (4, 5, 6)
START, LAST = pd.Timestamp("2024-01-01"), pd.Timestamp("2026-12-24")
RAW, CLEAN = config.DATA_DIR / "raw" / "options_check", load.CLEAN / "options_check"


def calendar() -> pd.DatetimeIndex:
    """Last trading day of each week."""
    days = pd.DatetimeIndex(pd.read_parquet(load.CLEAN / "funds" / "SPY.parquet")["date"])
    days = days[(days >= START) & (days <= LAST)].sort_values()
    week = days.to_period("W")
    return days[np.r_[week[1:] != week[:-1], True]]


def stormy(symbol: str) -> pd.Series:
    """Index level the day before, for the weeks at or above the cut."""
    name, cut = CUTS[symbol]
    v = ps.index_closes(name)
    v.index = v.index.tz_localize(None).normalize()
    level = pd.Series({d: float(v[v.index < d].iloc[-1]) for d in calendar()})
    return level[level >= cut]


def wanted() -> list[tuple[str, pd.Timestamp]]:
    days = calendar()
    return [(s, d) for s in CUTS for d in stormy(s).index if days.get_loc(d) + min(WEEKS) < len(days)]


def buy(limit: float) -> None:
    todo = [(s, d) for s, d in wanted() if not (RAW / s / f"{d:%Y-%m-%d}.csv.zst").exists()]
    with ThreadPoolExecutor(10) as pool:
        price = sum(pool.map(lambda j: float(databento.call("GET", "metadata.get_cost", params=first.request(*j)).text), todo))
    print(f"{len(todo)} requests, ${price:.2f}")
    if price > limit:
        raise SystemExit("over the limit; nothing bought")

    def get(job):
        symbol, day = job
        body = databento.call("POST", "timeseries.get_range", data={
            **first.request(symbol, day), "stype_out": "instrument_id", "encoding": "csv", "compression": "zstd",
            "pretty_px": "true", "pretty_ts": "true", "map_symbols": "true"}).content
        path = RAW / symbol / f"{day:%Y-%m-%d}.csv.zst"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)

    with ThreadPoolExecutor(10) as pool:
        list(pool.map(get, todo))
    CLEAN.mkdir(parents=True, exist_ok=True)
    for symbol in CUTS:
        frames = []
        for path in sorted((RAW / symbol).glob("*.csv.zst")):
            rows = pd.read_csv(pa.CompressedInputStream(BytesIO(path.read_bytes()), "zstd"), usecols=["symbol", "bid_px_00", "ask_px_00"])
            name = op.parse(rows["symbol"])
            rows = name.assign(day=pd.Timestamp(path.name[:10]), bid=rows["bid_px_00"].astype(float), ask=rows["ask_px_00"].astype(float))
            frames.append(rows[rows["root"] == symbol].drop(columns="root"))
        frame = pd.concat(frames, ignore_index=True)
        frame.to_parquet(CLEAN / f"{symbol}.parquet", index=False)
        print(symbol, frame["day"].nunique(), "days", len(frame), "quotes")


def one_sale(symbol: str, day: pd.Timestamp, end: pd.Timestamp, weeks: int, puts: pd.DataFrame, prices: pd.DataFrame) -> dict | str:
    """A put spread from the puts out of the money at one expiry, or why there was none."""
    pair = ps.strikes_for(puts)
    if pair is None:
        return "no strikes"
    sold, bought = (puts.set_index("strike").loc[k] for k in pair)
    if not (bought["bid"] > 0 and sold["bid"] >= sold["ask"] / 2):
        return "bad quote"
    paid, share_cost, how = ps.settle(*pair, prices.at[end, "close"], prices.at[end, "overnight"])
    spot = float(sold["forward"])
    marks, shares = {}, {}
    for w in prices.index[(prices.index > day) & (prices.index < end)]:
        f, left = spot * prices.at[w, "close"] / prices.at[day, "close"], np.sqrt((end - w).days / 365)
        value = op.black(f, np.array(pair), np.array([sold["iv"], bought["iv"]]) * left, np.array([False, False]))[0]
        marks[w], shares[w] = float(value[0] - value[1]), f - spot
    etf = prices.at[end, "close"] / prices.at[day, "close"] - 1
    return {"market": symbol, "weeks": weeks, "day": day, "close": end, "sold": pair[0], "bought": pair[1], "spot": spot,
            "credit": (sold["bid"] + sold["ask"] - bought["bid"] - bought["ask"]) / 2, "cross": (sold["ask"] - sold["bid"] + bought["ask"] - bought["bid"]) / 2,
            "marks": marks, "share_moves": shares | {end: spot * etf}, "paid": paid, "share_cost": share_cost, "how": how,
            "tilt": float(bought["delta"] - sold["delta"]), "etf": etf}


def packages() -> tuple[list[dict], dict]:
    days, out, skipped = calendar(), [], {}
    for symbol in CUTS:
        smiles = hedged.smile(pd.read_parquet(CLEAN / f"{symbol}.parquet"), days)
        puts = dict(iter(smiles[smiles["right"] == "P"].groupby(["day", "expiry"])))
        prices, level = ps.real_prices(symbol), stormy(symbol)
        for day in level.index:
            for n in WEEKS:
                i = days.get_loc(day) + n
                if i >= len(days):
                    skipped["expires after the data"] = skipped.get("expires after the data", 0) + 1
                    continue
                expiry = next((e for e in (days[i], days[i] + pd.Timedelta(days=1)) if (day, e) in puts), None)
                s = one_sale(symbol, day, days[i], n, puts[day, expiry], prices) if expiry is not None else "not listed"
                if isinstance(s, str):
                    skipped[s] = skipped.get(s, 0) + 1
                else:
                    out.append(s | {"vol": level[day]})
    return out, skipped


def simulate(sales: list[dict], fill: float) -> tuple[Result, pd.Series]:
    """Daily account from $10,000, and one that holds shares with the same exposure instead."""
    opened: dict = {}
    for s in sales:
        opened.setdefault(s["day"], []).append(s)
    days = pd.DatetimeIndex(pd.read_parquet(load.CLEAN / "funds" / "SPY.parquet")["date"])
    days = days[(days >= min(opened)) & (days <= LAST)]
    cash, shares, book, equity, other, fills = 1e4, 1e4, [], {}, {}, []
    for day in days:
        now = moved = 0.0
        for b in book:
            u = b["units"]
            if day == b["close"]:
                cash -= u * (b["paid"] + b["share_cost"])
                shares += u * b["tilt"] * b["share_moves"][day]
                fills.append((b["id"], day, u, b["paid"], u * b["share_cost"], 0.0))
            else:
                now += u * b["marks"][day]
                moved += u * b["tilt"] * b["share_moves"][day]
        book = [b for b in book if day != b["close"]]
        worth = cash - now
        for s in opened.get(day, []):
            u = ps.AT_RISK * worth / len(CUTS) / len(WEEKS) / s["weeks"] / ps.outcome(s, fill)[1]
            spread, fee, name = fill * s["cross"], 2 * op.FEE, f"{s['market']} {s['weeks']} {day:%Y-%m-%d}"
            cash += u * (s["credit"] - spread - fee)
            now += u * s["credit"]
            fills.append((name, day, -u, s["credit"], u * fee, u * spread))
            book.append({**s, "units": u, "id": name})
        equity[day], other[day] = cash - now, shares + moved
    curve, held = pd.Series(equity), pd.Series(other)
    for x in (curve, held):
        x.index = x.index.tz_localize("UTC") + pc.STAMP
    frame = pd.DataFrame(fills, columns=["market", "time", "quantity", "mid", "fee", "spread"]).assign(slippage=0.0)
    frame["time"] = frame["time"].dt.tz_localize("UTC") + pc.STAMP
    none = pd.DataFrame({"market": pd.Series(dtype=str), "time": pd.Series(dtype="datetime64[ns, UTC]"), "paid": pd.Series(dtype=float)})
    return Result(equity=curve, fills=frame, payments=none, price_moves=cash - 1e4, liquidations=0), held


def verdict(result: float, beyond: float, low: float, halfway: float, without_best: float) -> str:
    if result <= 0 or beyond <= 0:
        return "dropped"
    return "confirmed" if low > 0 and halfway > 0 and without_best > 0 else "open"


def build() -> None:
    sales, skipped = packages()
    d = pd.DataFrame([{k: s[k] for k in ("market", "weeks", "day", "close", "vol", "sold", "bought", "how", "etf")}
                      | {f: ps.outcome(s, x)[0] / ps.outcome(s, x)[1] * 100 for f, x in ps.FILLS.items()}
                      | {f"shares_{f}": s["tilt"] * s["spot"] * s["etf"] / ps.outcome(s, x)[1] * 100 for f, x in ps.FILLS.items()} for s in sales])
    for f in ps.FILLS:
        d[f"beyond_{f}"] = d[f] - d[f"shares_{f}"]
    d.to_csv(tearsheet.TABLES / f"{NAME}_trades.csv", index=False, float_format="%.4f")
    rows = []
    groups = [("all", d), *((f"{n} weeks", g) for n, g in d.groupby("weeks")), *d.groupby("market"), *((str(y), g) for y, g in d.groupby(d["day"].dt.year))]
    for name, g in groups:
        g = g.reset_index(drop=True)
        quarter = pd.DatetimeIndex(g["day"]).to_period("Q")
        best = g.groupby(quarter)["beyond_limit"].sum().idxmax()
        rest = g[quarter != best]["beyond_limit"]
        low, high = ps.quarter_range(g["limit"], g["day"])
        blow, bhigh = ps.quarter_range(g["beyond_limit"], g["day"])
        rows.append({"group": name, "spreads": len(g), "weeks_traded": g["day"].nunique(), "quarters": quarter.nunique(), "result": g["limit"].mean(),
                     "result_low95": low, "result_high95": high, "halfway": g["halfway"].mean(), "crossing": g["crossing"].mean(),
                     "same_shares": g["shares_limit"].mean(), "beyond": g["beyond_limit"].mean(), "beyond_low95": blow, "beyond_high95": bhigh,
                     "beyond_halfway": g["beyond_halfway"].mean(), "beyond_crossing": g["beyond_crossing"].mean(),
                     "beyond_without_best_quarter": rest.mean() if len(rest) else np.nan, "won_pct": (g["limit"] > 0).mean() * 100,
                     "full_loss_pct": (g["how"] == "full loss").mean() * 100, "etf_pct": g["etf"].mean() * 100})
    t = pd.DataFrame(rows)
    a = t.iloc[0]
    print("VERDICT:", verdict(a["result"], a["beyond"], a["beyond_low95"], a["beyond_halfway"], a["beyond_without_best_quarter"]))
    t.round(4).to_csv(tearsheet.TABLES / f"{NAME}_build.csv", index=False)
    (main, held), (cross, _) = simulate(sales, 0.0), simulate(sales, 1.0)
    tearsheet.save(NAME, "Put spreads sold only in high volatility, 2024 to 2026: cumulative P&L, share of starting account",
                   [tearsheet.Reading("4, 5 and 6 weeks to expiry, SPY, QQQ and IWM", main, lines={"Crossing the spread": cross.equity, "Shares with the same exposure": held})],
                   main="Limit order filled at the middle")
    print(t.T.to_string(), skipped, summary(main.equity), summary(cross.equity), summary(held), sep="\n\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["buy", "build"])
    parser.add_argument("--max", type=float, default=0.0, help="most dollars to spend")
    args = parser.parse_args()
    buy(args.max) if args.step == "buy" else build()


if __name__ == "__main__":
    main()
