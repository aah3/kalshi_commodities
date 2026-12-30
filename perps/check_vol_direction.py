"""Calls when volatility falls, put spreads sold when it rises: sizing by regime, and 2024 to 2026.

Rule: docs/perps/rules/check-vol-direction.md. Needs ``python -m perps.strategy_vol_regimes legs``.

python -m perps.check_vol_direction sizing         2013 to 2023, plain against sized by regime
python -m perps.check_vol_direction buy --max 5    the 2024 to 2026 quotes not yet owned; costs money
python -m perps.check_vol_direction build          2024 to 2026
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from io import BytesIO

import numpy as np
import pandas as pd
import pyarrow as pa

from perps import check_put_spreads as before, config, databento, load, options as op, strategy_puts_collars as pc, strategy_vol_direction as vd
from perps import strategy_vol_hedged as hedged, strategy_vol_regimes as vr, strategy_vol_selling as first, tearsheet
from perps.stats import summary

NAME = "check_vol_direction"
RAW, CLEAN = config.DATA_DIR / "raw" / "options_recent", load.CLEAN / "options_recent"
SIZES = {"Plain": (1.0, 1.0), "Sized by regime": (1.2, 0.8)}  # falling, rising
WEEKS = 4
FALLING, RISING = vd.structures(0.30)["Calls when falling, put spread sold when rising"]


def read(path) -> pd.DataFrame:
    rows = pd.read_csv(pa.CompressedInputStream(BytesIO(path.read_bytes()), "zstd"), usecols=["symbol", "bid_px_00", "ask_px_00"])
    rows = op.parse(rows["symbol"]).assign(day=pd.Timestamp(path.name[:10]), bid=rows["bid_px_00"].astype(float), ask=rows["ask_px_00"].astype(float))
    return rows[rows["root"] == path.parent.name].drop(columns="root")


def buy(limit: float) -> None:
    owned = {s: pd.read_parquet(before.CLEAN / f"{s}.parquet") for s in vr.INDEX}
    todo = [(s, d) for s in vr.INDEX for d in before.calendar() if d not in set(owned[s]["day"]) and not (RAW / s / f"{d:%Y-%m-%d}.csv.zst").exists()]
    with ThreadPoolExecutor(12) as pool:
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

        list(pool.map(get, todo))
    CLEAN.mkdir(parents=True, exist_ok=True)
    for symbol in vr.INDEX:
        frame = pd.concat([owned[symbol], *map(read, sorted((RAW / symbol).glob("*.csv.zst")))], ignore_index=True)
        frame.to_parquet(CLEAN / f"{symbol}.parquet", index=False)
        print(symbol, frame["day"].nunique(), "of", len(before.calendar()), "weeks,", len(frame), "quotes")


def legs(symbol: str) -> pd.DataFrame:
    days = before.calendar()
    quotes = pd.read_parquet(CLEAN / f"{symbol}.parquet").astype({"right": str})
    return vr.legs_of(symbol, days, dict(iter(quotes.groupby("day"))), hedged.smile(quotes, days))


def verdict(r: pd.Series) -> str:
    if r["total_return"] <= 0 or r["beyond_a_year"] <= 0:
        return "dropped"
    good = (r["beyond_low95"] > 0 and r["beyond_halfway"] > 0 and r["beyond_without_best_quarter"] > 0
            and r["sharpe"] > r["etf_sharpe"] and r["worst_fall"] >= r["same_risk_worst_fall"])
    return "confirmed" if good else "open"


def report(name: str, book: vr.Book, title: str) -> pd.DataFrame:
    """Both versions over the days of ``book``: table, tearsheet and trades by regime."""
    shares = vr.etf_returns(book.days)
    mix = vr.stamped(shares.mean(axis=1))
    begin = mix.index[0]
    etfs = pc.grow(mix.iloc[1:], begin)
    rows, sheets, curves, by = [], [], {}, []
    for label, size in SIZES.items():
        run = lambda case, **k: vr.simulate(book, FALLING, RISING, WEEKS, case, size=size, **k)  # noqa: B023, E731
        result, trades = run("limit")
        other = {c: run(c)[0].equity for c in ("before", "halfway", "crossing")}
        curve, s = result.equity, summary(result.equity)
        slope, rest = vr.beyond(curve, mix)
        quarter = rest.groupby(rest.index.tz_localize(None).to_period("Q")).sum()
        scale, same = pc.same_risk(curve.pct_change().dropna(), mix)
        same = pc.grow(same, begin)
        _, low, high = pc.yearly(rest)
        rows.append({"version": label, "trades": len(trades), "before_costs": other["before"].iloc[-1] / 1e4 - 1, "total_return": s["total_return"],
                     "crossing": other["crossing"].iloc[-1] / 1e4 - 1, "sharpe": s["sharpe"], "sharpe_low95": s["sharpe_low95"], "sharpe_high95": s["sharpe_high95"],
                     "worst_fall": s["worst_fall"], "volatility": curve.pct_change().std() * np.sqrt(52), "slope": slope, "beyond_a_year": rest.mean() * 52,
                     "beyond_low95": low, "beyond_high95": high, "beyond_halfway": vr.beyond(other["halfway"], mix)[1].mean() * 52,
                     "beyond_without_best_quarter": quarter.sum() - quarter.max(), "same_risk_size": scale, "same_risk_return": same.iloc[-1] / 1e4 - 1,
                     "same_risk_worst_fall": summary(same)["worst_fall"], "etf_return": etfs.iloc[-1] / 1e4 - 1, "etf_sharpe": summary(etfs)["sharpe"],
                     "etf_worst_fall": summary(etfs)["worst_fall"]})
        sheets.append(tearsheet.Reading(label, result, curve, lines={"Crossing the spread": other["crossing"], "Holding the ETFs at the same risk": same}))
        curves[label] = curve
        for m in vr.INDEX:
            one = summary(run("limit", markets=(m,))[0].equity)
            by.append({"version": label, "group": m, **{k: one[k] for k in ("total_return", "sharpe", "worst_fall")}})
        for year, c in curve.groupby(curve.index.year):
            start = curve[: c.index[0]].iloc[-2] if len(curve[: c.index[0]]) > 1 else 1e4
            held = etfs[etfs.index.year == year].iloc[-1] / (etfs[etfs.index.year < year].iloc[-1] if (etfs.index.year < year).any() else 1e4) - 1
            by.append({"version": label, "group": str(year), "total_return": c.iloc[-1] / start - 1, "etf_return": held})
    state = pd.DataFrame({m: pd.Series({d: book.high[m, d] for d in book.days}) for m in vr.INDEX})
    tilted = pc.grow(vr.stamped((shares * state.shift(1).map(lambda x: 0.8 if x == 1 else 1.2)).mean(axis=1)).iloc[1:], begin)
    t = pd.DataFrame(rows)
    t.round(4).to_csv(tearsheet.TABLES / f"{name}_build.csv", index=False)
    pd.DataFrame(by).round(4).to_csv(tearsheet.TABLES / f"{name}_groups.csv", index=False)
    pd.DataFrame({**curves, "ETFs": etfs, "ETFs at 120% and 80%": tilted}).to_parquet(vr.STORE / f"{name}_curves.parquet")
    piece = vr.pieces(book)
    piece[piece["weeks"] == WEEKS].round(4).to_csv(tearsheet.TABLES / f"{name}_pieces.csv", index=False)
    tearsheet.save(name, f"{title}: cumulative P&L, share of starting account", sheets, main="Limit order filled at the middle")
    page = tearsheet.PAGES / f"{name}-statistics.md"
    page.write_text("\n".join(x for x in page.read_text().replace("Time in the market", "Time with options open").split("\n") if not x.startswith(("| Turnover", "| Funding"))))
    tilt = summary(tilted)
    print(t.T.to_string(), pd.DataFrame(by).to_string(), {k: tilt[k] for k in ("total_return", "sharpe", "worst_fall")}, piece[piece["weeks"] == WEEKS].to_string(), sep="\n\n")
    return t


def sizing() -> None:
    report(f"{NAME}_sizing", vr.Book(vr.all_legs(), vd.regimes()[vd.SPAN]), "Calls and put spreads by regime, 2013 to 2023")


def build() -> None:
    with ProcessPoolExecutor(3) as pool:
        found = pd.concat(pool.map(legs, vr.INDEX))
    t = report(NAME, vr.Book(found, vd.regimes()[vd.SPAN], before.calendar()), "Calls and put spreads by regime, 2024 to 2026")
    for _, r in t.iterrows():
        print(r["version"], "VERDICT:", verdict(r))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["sizing", "buy", "build"])
    parser.add_argument("--max", type=float, default=0.0, help="most dollars to spend")
    args = parser.parse_args()
    buy(args.max) if args.step == "buy" else {"sizing": sizing, "build": build}[args.step]()


if __name__ == "__main__":
    main()
