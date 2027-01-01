"""Curve momentum again, unchanged, on eight futures markets it has never seen.

The frozen rule is docs/perps/rules/strategy-curve-momentum-new.md.

python -m perps.metals_momentum quote          free
python -m perps.metals_momentum buy --max 2    submit the purchase, if it costs at most this many dollars
python -m perps.metals_momentum clean FILE     the downloaded settlements to one table
python -m perps.metals_momentum build          July 2011 to December 2023
python -m perps.metals_momentum report         statistics table and chart
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.compute as pc

from perps import carry, config, curve_momentum as cm, databento, strategy_curve_momentum as old, strategy_supply_gap as gap, supply_gap as sg, tearsheet

NAME = "strategy_curve_momentum_new"
TABLE = config.DATA_DIR / "clean" / "databento" / "metals_farm_settlements.parquet"
NAMES = config.DATA_DIR / "raw" / "databento" / "metals_names.json"
START, END = "2010-06-06", "2024-01-01"  # nothing later is bought
KNOWN_TO = "2026-12-25"  # contract names and expiries only, no prices
# The delivery months that trade actively; the thin ones in between are left out.
CYCLES = {"GC": "GJMQVZ", "SI": "HKNUZ", "HG": "HKNUZ", "PL": "FJNV", "PA": "HMUZ", "GF": "FHJKQUVX", "ZO": "HKNUZ", "ZR": "FHKNUX"}
METALS = ["GC", "SI", "HG", "PL", "PA"]
# (cost of crossing, in price, each way; dollars for one point of price). Thin markets are charged several ticks.
CONTRACTS = {"GC": (0.1, 100), "SI": (0.005, 5000), "HG": (0.0005, 25000), "PL": (0.5, 50), "PA": (3.0, 100),
             "GF": (0.10, 500), "ZO": (1.0, 50), "ZR": (0.02, 2000)}
TITLE = "Curve momentum, eight new markets"


def resolve(symbols: list[str], kind: str, out: str, end: str) -> dict:
    return databento.call("POST", "symbology.resolve", data={"dataset": "GLBX.MDP3", "symbols": ",".join(symbols), "stype_in": kind,
                                                            "stype_out": out, "start_date": START, "end_date": end}).json()["result"]


def wanted_names() -> list[str]:
    """Every outright contract in the active months, from Databento's free symbology."""
    listed = resolve([f"{m}.FUT" for m in CYCLES], "parent", "instrument_id", END)
    return sorted(s for s in listed if re.fullmatch(r"..[FGHJKMNQUVXZ]\d{1,2}", s) and s[:2] in CYCLES and s[2] in CYCLES[s[:2]])


def order(names: list[str]) -> dict:
    return {"dataset": "GLBX.MDP3", "symbols": ",".join(names), "stype_in": "raw_symbol", "schema": "statistics", "start": START, "end": END}


def quote(names: list[str]) -> float:
    cost = float(databento.call("POST", "metadata.get_cost", data=order(names)).text)
    print(f"{len(names)} contract names, ${cost:.2f}")
    return cost


def buy(limit: float) -> None:
    names = wanted_names()
    cost = quote(names)
    if cost > limit:
        raise SystemExit(f"${cost:.2f} is over the limit of ${limit:.2f}; nothing bought")
    NAMES.parent.mkdir(parents=True, exist_ok=True)
    NAMES.write_text(json.dumps({"ids": resolve(names, "raw_symbol", "instrument_id", END),
                                 "front": resolve([f"{m}.c.0" for m in CYCLES], "continuous", "instrument_id", KNOWN_TO),
                                 "all_ids": resolve(wanted_names(), "raw_symbol", "instrument_id", KNOWN_TO)}))
    job = databento.call("POST", "batch.submit_job", data={**order(names), "stype_out": "instrument_id", "encoding": "csv", "compression": "zstd",
                                                           "pretty_px": "true", "pretty_ts": "true", "split_duration": "none"}).json()
    print(job["id"])


def last_days(names: dict) -> dict[tuple[str, pd.Period], pd.Timestamp]:
    """A contract's last day is the day before the next one becomes first in line."""
    symbol = {}
    for name, spans in names["all_ids"].items():
        for s in spans:
            symbol.setdefault(int(s["s"]), []).append((pd.Timestamp(s["d0"]), pd.Timestamp(s["d1"]), name))
    out = {}
    for market in CYCLES:
        for span in names["front"][f"{market}.c.0"]:
            start, until = pd.Timestamp(span["d0"]), pd.Timestamp(span["d1"])
            found = [n for a, b, n in symbol.get(int(span["s"]), []) if a < until and b > start and n[:2] == market]
            if found and until < pd.Timestamp(KNOWN_TO):
                out[sg.delivery(found[-1], start)] = until - pd.Timedelta(days=1)
    return out


def clean(path: Path) -> None:
    names = json.loads(NAMES.read_text())
    rows = carry.settlements(databento._rows("statistics", ["ts_recv", "ts_ref", "instrument_id", "price", "stat_type", "stat_flags"],
                                             lambda b: b.filter(pc.equal(b["stat_type"], carry.SETTLEMENT)), path))
    spans = pd.DataFrame([(int(s["s"]), n, s["d0"], s["d1"]) for n, found in names["ids"].items() for s in found], columns=["id", "symbol", "from", "until"])
    spans[["from", "until"]] = spans[["from", "until"]].apply(pd.to_datetime)
    rows = rows.merge(spans, on="id")
    rows = rows[(rows["day"] >= rows["from"]) & (rows["day"] < rows["until"]) & (rows["price"] > 0) & (rows["day"] < END)]
    found = [sg.delivery(s, d) for s, d in zip(rows["symbol"], rows["day"])]
    rows["market"], rows["contract"] = [m for m, _ in found], [c for _, c in found]
    last = last_days(names)
    # Listed but not near expiry by the end of 2026: never chosen here, so any late day will do.
    rows["last_day"] = [last.get(k, k[1].end_time.normalize()) if k[1] > pd.Period("2026-06", "M") else last.get(k) for k in found]
    lost = rows[rows["last_day"].isna()]
    if len(lost):
        print("dropped, no last day:", lost.groupby("market")["contract"].unique().to_dict())
    rows = rows.dropna(subset=["last_day"]).drop_duplicates(["market", "contract", "day"], keep="last").sort_values(["market", "contract", "day"])
    rows["contract"] = rows["contract"].astype(str)
    TABLE.parent.mkdir(parents=True, exist_ok=True)
    rows[["market", "contract", "day", "price", "last_day"]].to_parquet(TABLE, index=False)
    print(rows.groupby("market").agg(contracts=("contract", "nunique"), first=("day", "min"), last=("day", "max"), rows=("day", "size"), middle=("price", "median")))


def futures(path: Path = TABLE) -> dict[str, sg.Futures]:
    out = {}
    for market, g in pd.read_parquet(path).groupby("market"):
        g = g.assign(contract=pd.PeriodIndex(g["contract"], freq="M"))
        out[market] = sg.Futures(g.pivot(index="day", columns="contract", values="price").sort_index(),
                                 g.drop_duplicates("contract").set_index("contract")["last_day"])
    return out


def load(book=None) -> old.Data:
    return old.load(book or futures(), old.BUILD_END)


def targets(data: old.Data, score: str = "curve", markets=None) -> pd.DataFrame:
    """The old rule for a small group: the better half against the worse half, which is four against four here."""
    return old.targets(data, score, "A", markets or list(data.scores[score]), old.BUILD_END)


def simulate(data: old.Data, wanted: pd.DataFrame, cost: float = 1.0, contracts=CONTRACTS):
    return gap.simulate(data, wanted.loc[:, wanted.any()], cost, old.BUILD_END, contracts)


def line(name: str, equity: pd.Series) -> dict:
    ratio, low, high = gap.sharpe_range(equity, 2.5)
    return {"book": name, "total_return": equity.iloc[-1] / equity.iloc[0] - 1, "sharpe": ratio, "low_95": low, "high_95": high}


def measure(data: old.Data) -> dict:
    wanted = targets(data)
    main, double = simulate(data, wanted), simulate(data, wanted, 2.0)
    parts = main.parts()
    row = line("Curve momentum, eight new markets", main.equity)
    row |= {"from": main.equity.index[0].date(), "to": main.equity.index[-1].date(), "price_moves": parts["price_moves"] / gap.ACCOUNT,
            "costs": (parts["fees"] + parts["spread"]) / gap.ACCOUNT, "return_double_costs": double.equity.iloc[-1] / gap.ACCOUNT - 1,
            "return_without_best_month": gap.without_best_month(main.equity),
            "worst_fall": (main.equity / main.equity.cummax() - 1).min(), "months": len(wanted)}
    row["passed"] = row["low_95"] > 0 and row["return_double_costs"] > 0
    return row


def beside(data: old.Data) -> pd.DataFrame:
    """Shown, not judged."""
    wanted = targets(data)
    equity = simulate(data, wanted).equity
    month = equity.index.tz_localize(None).to_period("M")
    rows = [line("Before any cost", simulate(data, wanted, 0.0).equity),
            line("Paper's own years, to February 2014", equity[month <= old.PAPER_END]), line("After the paper's data", equity[month > old.PAPER_END])]
    rows += [line(t, simulate(data, targets(data, s)).equity) for s, t in old.SCORES.items()]
    rows.append(line("Metals only", simulate(data, targets(data, markets=METALS)).equity))
    hold = data.scores["curve"].loc[[d.to_period("M") for d in wanted.index]].notna().astype(float).set_axis(wanted.index)
    rows.append(line("Buy and hold every market, one times the account", simulate(data, hold.div(hold.sum(axis=1), axis=0)).equity))
    for name, left in ((f"Without {m}", [n for n in data.scores["curve"] if n != m]) for m in data.scores["curve"]):
        rows.append(line(name, simulate(data, targets(data, markets=left)).equity))
    moves, rng = old.monthly_returns(data, old.BUILD_END), np.random.default_rng(0)
    def ratio(book):
        got = (book * moves.reindex(book.index)[book.columns].fillna(0.0)).sum(axis=1)
        return got.mean() / got.std() * np.sqrt(12)
    drawn = np.array([ratio(old.targets(data, "curve", "A", list(data.scores["curve"]), old.BUILD_END, rng)) for _ in range(old.RANDOM_BOOKS)])
    rows.append({"book": "Share of 200 random rankings beaten, before costs", "sharpe": np.mean(drawn < ratio(wanted))})
    return pd.DataFrame(rows)


def together() -> pd.DataFrame:
    """All 21 markets in one ranking, four against four as in the paper. Thirteen of them were already seen."""
    data = old.load({**gap.futures(), **futures()}, old.BUILD_END)
    wanted = old.targets(data, "curve", "A", until=old.BUILD_END)
    contracts = {**sg.CONTRACTS, **CONTRACTS}
    return pd.DataFrame([line(n, simulate(data, wanted, c, contracts).equity) for n, c in (("All 21 markets", 1.0), ("All 21 markets, before any cost", 0.0))])


def years(data: old.Data) -> pd.DataFrame:
    last = (equity := simulate(data, targets(data)).equity).groupby(equity.index.year).last()
    return pd.DataFrame({"year": last.index, "return": (last / last.shift(fill_value=gap.ACCOUNT) - 1).to_numpy()})


def write(table: pd.DataFrame, part: str) -> None:
    table.round(4).to_csv(tearsheet.TABLES / f"{NAME}_{part}.csv", index=False)
    print(table.round(3).to_string(index=False), "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["quote", "buy", "clean", "build", "report"])
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--max", type=float, default=0.0, help="most dollars to spend")
    args = parser.parse_args()
    if args.step == "quote":
        quote(wanted_names())
    elif args.step == "buy":
        buy(args.max)
    elif args.step == "clean":
        clean(args.file)
    elif args.step == "build":
        data = load()
        write(pd.DataFrame([measure(data)]), "build")
        write(pd.concat([beside(data), together()]), "beside")
        write(years(data), "years")
    else:
        data = load()
        lines = {t: simulate(data, targets(data, s)).equity for s, t in old.SCORES.items()}
        tearsheet.save(NAME, f"{TITLE}: cumulative P&L, share of starting account",
                       [tearsheet.Reading(TITLE, simulate(data, targets(data)), lines=lines)], main="Curve momentum")


if __name__ == "__main__":
    main()
