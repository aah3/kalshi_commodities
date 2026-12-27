"""Test of hedged funding on energy. See docs/perps/rules/strategy-energy-hedge.md.

python -m perps.strategy_energy_hedge             both rules, tables, statistics and chart
python -m perps.strategy_energy_hedge --quotes F  the same on futures quotes of the same minute
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from perps import carry, config, energy_hedge, hedged, load, tearsheet
from perps.energy_hedge import COLLATERAL, TERMS, Data
from perps.stats import DAYS_A_YEAR, by_period, summary
from perps.strategy2 import bill_rate, kalshi_rate, total, yearly_range

NAMES = {"KXWTIFUTURE": "WTI", "KXBRENTFUTURE": "Brent", "KXHHGASFUTURE": "gas"}
# December's gap on these days gave the idea, so only days before them are a clean check.
SEEN_FROM = {"KXWTIFUTURE": "2026-12-21", "KXBRENTFUTURE": "2026-12-01", "KXHHGASFUTURE": "2026-11-27"}


def above_bills(result, on: pd.Series) -> pd.Series:
    """Equity less the bill interest given up, plus what Kalshi pays on its half."""
    curve = result.equity
    held = on.reindex(curve.index).ffill().fillna(False).astype(bool).to_numpy()[:-1]
    rate = bill_rate(curve.index[:-1]) - COLLATERAL * kalshi_rate(curve.index[:-1])
    days = np.diff(curve.index) / pd.Timedelta(days=1)
    return curve - np.r_[0.0, np.cumsum(held * rate * days / 365 * curve.to_numpy()[:-1])]


def rules(d: Data) -> dict[str, pd.Series]:
    signal = energy_hedge.expected_bp(d)
    return {"A always": energy_hedge.always(d.mid),
            "B when it pays": hedged.decide(signal, d.mid, energy_hedge.hurdle_bp(d.ticker, d.mid.iloc[0]))}


def evaluate(d: Data, name: str, actions: pd.Series) -> dict:
    on = hedged.held(actions)
    result = energy_hedge.simulate(d, actions)
    curve, p = above_bills(result, on), result.parts()
    costs = p["fees"] + p["spread"]
    days = (curve.index[-1] - curve.index[0]) / pd.Timedelta(days=1)
    held = max(float((np.diff(curve.index[1:]) / pd.Timedelta(days=1) * on.reindex(curve.index[1:-1])).sum()), 1e-9)
    clean = curve[curve.index < pd.Timestamp(SEEN_FROM[d.ticker], tz=config.EASTERN)]
    row = {"ticker": d.ticker, "rule": name, "from": curve.index[1].date(), "to": curve.index[-1].date(),
           "days": days, "days_held": held, "net_total": total(curve)}
    low, high = yearly_range(curve)
    row |= {"net_a_year": total(curve) * DAYS_A_YEAR / days, "low95": low, "high95": high,
            **{k: v for k, v in summary(curve).items() if k.startswith("sharpe") or k == "worst_fall"},
            "price_gap_bp_day": p["price_moves"] / held, "funding_bp_day": -p["funding"] / held,
            "costs_bp_day": -costs / held,
            "interest_bp_day": (total(curve) * 1e4 - p["net"]) / held,
            "net_bp_day": total(curve) * 1e4 / held,
            "gain_over_costs": (p["price_moves"] - p["funding"]) / costs if costs else np.nan}
    months = by_period(curve, "M")
    row["without_best_month"] = (1 + months.drop(months.idxmax())).prod() - 1
    row["net_1.5x_costs"] = total(above_bills(energy_hedge.simulate(d, actions, cost=1.5), on))
    row["reversed_total"] = total(energy_hedge.simulate(d, actions, side=1).equity)
    row["clean_days"] = (clean.index[-1] - clean.index[0]) / pd.Timedelta(days=1) if len(clean) > 1 else 0
    row["clean_total"] = total(clean) if len(clean) > 1 else np.nan
    row["clean_low95"], row["clean_high95"] = yearly_range(clean) if len(clean) > 2 else (np.nan, np.nan)
    checks = {"cost check": row["gain_over_costs"] >= 2, "net return": row["net_total"] > 0, "range": low > 0,
              "1.5x costs": row["net_1.5x_costs"] > 0, "best month": row["without_best_month"] > 0}
    row["fails_on"] = "; ".join(k for k, ok in checks.items() if not ok)
    return row


def index_rises(ticker: str) -> list[dict]:
    """Largest moves since 2010 of the contract nearest 30 days out, against what each side's cash survives."""
    folder, root = load.CLEAN / "databento", carry.ROOTS[ticker]
    spans, last = carry.contract_calendar(json.loads((folder / "symbology.json").read_text()), root)
    daily = pd.read_parquet(folder / "daily.parquet")
    settle = carry.by_contract(pd.read_parquet(folder / "settlements.parquet"), spans, "price")
    high, low = (carry.by_contract(daily, spans, c).reindex(settle.index) for c in ("high", "low"))
    rows = []
    m = load.maintenance(ticker)
    survives = {drift: hedged.survivable_rise(COLLATERAL, m, drift) for drift in (0.0, hedged.RESET_MOVE)}
    for ahead in (1, 2):
        rise, fall = {}, {}
        for i, day in enumerate(settle.index[:-ahead]):
            gap = (last - day).dt.days - energy_hedge.TARGET_DAYS
            c = gap.abs().idxmin()
            now = settle.at[day, c] if c in settle else np.nan
            if not now > 0:
                continue
            rise[day] = high[c].iloc[i + 1:i + 1 + ahead].max() / now - 1
            fall[day] = low[c].iloc[i + 1:i + 1 + ahead].min() / now - 1
        rise, fall = pd.Series(rise).dropna(), pd.Series(fall).dropna()
        rows.append({"ticker": ticker, "trading_days_ahead": ahead, "windows": len(rise), "worst_rise": rise.max(),
                     "rise_on": rise.idxmax().date(), "short_survives": survives[0.0],
                     "over": int((rise >= survives[0.0]).sum()), "short_survives_after_drift": survives[hedged.RESET_MOVE],
                     "over_after_drift": int((rise >= survives[hedged.RESET_MOVE]).sum()),
                     "worst_fall": fall.min(), "fall_on": fall.idxmin().date()})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--quotes", help="parquet with ticker, time, contract, bid, ask")
    args = parser.parse_args()
    quotes = pd.read_parquet(args.quotes) if args.quotes else None
    name = "strategy_energy_hedge" + ("_quotes" if args.quotes else "")
    rows, readings, risks, daily = [], [], [], []
    for ticker in TERMS:
        d = energy_hedge.load_data(ticker, None if quotes is None else quotes[quotes["ticker"] == ticker])
        daily.append(pd.DataFrame({"ticker": ticker, "perp": d.mid, "index": (d.futures * d.weights).sum(axis=1),
                                   "slide_bp": d.slide}))
        for rule, actions in rules(d).items():
            if hedged.held(actions).any():
                rows.append(evaluate(d, rule, actions))
                result = energy_hedge.simulate(d, actions)
                readings.append(tearsheet.Reading(
                    f"{NAMES[ticker]}, {rule}", result, above_bills(result, hedged.held(actions)), paired=True,
                    lines={"Before giving up interest": result.equity,
                           "The other way round": energy_hedge.simulate(d, actions, side=1).equity}))
            else:
                rows.append({"ticker": ticker, "rule": rule, "fails_on": "never entered"})
        risks += index_rises(ticker)
    for suffix, table in (("", pd.DataFrame(rows)), ("_moves", pd.DataFrame(risks)),
                          ("_days", pd.concat(daily).reset_index(names="time"))):
        table.round(dict.fromkeys(table.select_dtypes("number"), 5)).to_csv(tearsheet.TABLES / f"{name}{suffix}.csv", index=False)
        if suffix != "_days":
            print(table.round(4).T.to_string())
    stats = tearsheet.save(name, "Hedged funding on energy: cumulative P&L, share of starting account", readings,
                           main="Net, above Treasury bills")
    print(tearsheet.markdown(stats))


if __name__ == "__main__":
    main()
