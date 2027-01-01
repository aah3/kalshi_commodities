"""Hedged funding on silver: one test on data nobody had seen when the rule was written.

The frozen rule is docs/perps/rules/strategy-silver-hedge.md. Refuses to run before 2027-05-27.

python -m perps.strategy_silver_hedge
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import config, hedged, strategy2, tearsheet
from perps.backtest import Config, run
from perps.stats import DAYS_A_YEAR, by_period

NAME, TICKER = "strategy_silver_hedge", "KXSILVERPERP"
TERMS = hedged.Terms(config.HEDGES[TICKER], 2.6, 0.50, 7.5)
SINCE = pd.Timestamp("2027-01-04 14:30", tz=config.EASTERN)
NOT_BEFORE = pd.Timestamp("2027-05-27", tz=config.EASTERN)
TITLE = "Hedged funding, silver"


def judge(s: hedged.Setup) -> tuple[dict, pd.Series, object]:
    """The frozen rule with the interest Kalshi really pays; the no-interest case is shown beside it."""
    actions = hedged.decide(s.average, s.price, s.terms.hurdle_bp)
    on, orders = hedged.held(actions), hedged.targets(s, actions)
    result, dearer = (run(s.markets, orders, Config(cost_multiplier=k)) for k in (1.0, 1.5))
    rate = strategy2.kalshi_rate(on.index)
    curve = strategy2.above_bills(s, result, on, rate)
    parts, months = result.parts(), by_period(curve, "M")
    low, high = strategy2.yearly_range(curve)
    years = (curve.index[-1] - curve.index[0]) / pd.Timedelta(days=DAYS_A_YEAR)
    trading = parts["fees"] + parts["spread"]
    row = {"from": curve.index[0].date(), "to": curve.index[-1].date(), "share_of_days_in": on.mean(),
           "net_total": strategy2.total(curve), "net_a_year": strategy2.total(curve) / years, "low95": low, "high95": high,
           "funding_over_costs": -parts["funding"] / trading if trading else np.nan,
           "net_total_1.5x_costs": strategy2.total(strategy2.above_bills(s, dearer, on, rate)),
           "net_total_without_best_month": (1 + months.drop(months.idxmax())).prod() - 1,
           "net_total_no_interest": strategy2.total(strategy2.above_bills(s, result, on)),
           "thinnest_margin": strategy2.thinnest_margin(s, actions) if on.any() else np.nan, "liquidations": result.liquidations}
    marks = {"cost check": row["funding_over_costs"] >= 2, "net return": row["net_total"] > 0, "range": low > 0,
             "1.5x costs": row["net_total_1.5x_costs"] > 0, "best month": row["net_total_without_best_month"] > 0,
             "liquidated": result.liquidations == 0}
    row["fails_on"] = "; ".join(k for k, ok in marks.items() if not ok)
    return row, curve, result


def main() -> None:
    if pd.Timestamp.now(tz=config.EASTERN) < NOT_BEFORE:
        raise SystemExit("Sealed until 2027-05-27: an early look would spoil the test.")
    row, curve, result = judge(hedged.setup(TICKER, TERMS, SINCE))
    table = pd.DataFrame([row])
    table.round(5).to_csv(tearsheet.TABLES / f"{NAME}.csv", index=False)
    print(table.T.to_string())
    tearsheet.save(NAME, f"{TITLE}: cumulative P&L, share of starting account",
                   [tearsheet.Reading(TITLE, result, curve, paired=True)], main="Net, above Treasury bills")


if __name__ == "__main__":
    main()
