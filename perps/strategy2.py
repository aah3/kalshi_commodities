"""Test of strategy 2. See docs/perps/rules/strategy-2-hedged-funding.md."""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from perps import config, hedged, load, tearsheet
from perps.backtest import Config, Result, run
from perps.stats import DAYS_A_YEAR, by_period, daily_returns, summary, weekly_range

TABLES = config.REPORT_DIR / "tables"
KALSHI_INTEREST = 0.0365  # quoted on perps cash, 2026-12-25; variable


# Rate on perps cash and positions, from the first day a public page was seen quoting it.
# None was found before 2026-08-05, when Kalshi perps were two months old.
SEEN_INTEREST = {"2026-08-05": 0.0325, "2026-10-20": 0.0350, "2026-12-24": 0.0365}


def kalshi_rate(times: pd.DatetimeIndex) -> np.ndarray:
    """Interest Kalshi is known to have quoted at each time; zero before the first sighting."""
    seen = pd.DatetimeIndex(SEEN_INTEREST).tz_localize(config.EASTERN).tz_convert("UTC")
    return np.r_[0.0, list(SEEN_INTEREST.values())][seen.searchsorted(times, "right")]


def bill_rate(times: pd.DatetimeIndex) -> np.ndarray:
    """Latest daily 13-week bill rate from before each day."""
    bills = pd.read_parquet(load.CLEAN / "funds" / "IRX.parquet")
    days = times.tz_convert(config.EASTERN).tz_localize(None).normalize()
    return bills["close"].to_numpy()[bills["date"].searchsorted(days) - 1] / 100


def above_bills(s: hedged.Setup, result: Result, on: pd.Series, kalshi_pays: float | np.ndarray = 0.0) -> pd.Series:
    """Equity at each decision, less the interest given up while in the trade."""
    times = on.index.append(result.equity.index[-1:])
    curve = result.equity.reindex(times)
    share = 1 - s.terms.weight  # of the account, sitting on Kalshi
    lost = on.to_numpy() * (bill_rate(on.index) - kalshi_pays * share)
    days = np.diff(times) / pd.Timedelta(days=1)
    return curve - np.r_[0.0, np.cumsum(lost * days / 365 * curve.to_numpy()[:-1])]


def thinnest_margin(s: hedged.Setup, actions: pd.Series) -> float:
    """Lowest ratio of the short's own collateral to maintenance, 1.0 is liquidation.

    Funding received is left out, which makes this slightly worse than it was.
    """
    perp, m = s.markets[s.ticker].bars, s.markets[s.ticker].maintenance
    lowest, moves = np.inf, actions.dropna()
    ends = [*moves.index[1:], perp["end"].iloc[-1]]
    for (start, action), end in zip(moves.items(), ends, strict=True):
        if action:
            top = perp.loc[(perp["start"] >= start) & (perp["end"] <= end), "high"].max() / s.price[start]
            lowest = min(lowest, (1 + s.terms.collateral - top) / top / m)
    return lowest


def total(curve: pd.Series) -> float:
    return curve.iloc[-1] / curve.iloc[0] - 1


def yearly_range(curve: pd.Series) -> tuple[float, float]:
    """95% range of the mean return, scaled to a year."""
    returns = daily_returns(curve)
    low, high = weekly_range(pd.DataFrame({"day": returns.index, "r": returns.to_numpy()}), "day", "r")
    return low * DAYS_A_YEAR, high * DAYS_A_YEAR


def evaluate(ticker: str) -> tuple[dict, pd.Series]:
    s = hedged.setup(ticker)
    actions = hedged.decide(s.average, s.price, s.terms.hurdle_bp)
    on = hedged.held(actions)
    orders = hedged.targets(s, actions)
    result = run(s.markets, orders, Config())
    late = result.fills[(result.fills["reason"] == "target") & ~result.fills["time"].isin(actions.dropna().index)]
    if len(late) or result.liquidations:
        raise ValueError(f"{ticker}: a leg traded late or was liquidated; the hedge is not a hedge")
    curve = above_bills(s, result, on)
    p, stats = result.parts(), summary(curve)
    years = (curve.index[-1] - curve.index[0]) / pd.Timedelta(days=DAYS_A_YEAR)
    low, high = yearly_range(curve)
    # Added after the first run: the range for the case that pays interest on collateral.
    paid = above_bills(s, result, on, KALSHI_INTEREST)
    paid_low, paid_high = yearly_range(paid)
    months = by_period(curve, "M")
    trading = p["fees"] + p["spread"]
    yearly = lambda dollars: dollars / Config().capital / years  # noqa: E731
    moves = actions.dropna()
    row = {
        "ticker": ticker, "from": curve.index[0].date(), "to": curve.index[-1].date(),
        "days": years * DAYS_A_YEAR, "share_of_days_in": on.mean(),
        "entries": int((on & ~on.shift(fill_value=False)).sum()), "resets": int(moves.sum() - (on & ~on.shift(fill_value=False)).sum()),
        "exits": int((moves == 0).sum()),
        "net_a_year": yearly(curve.iloc[-1] - curve.iloc[0]),
        "mean_low95": low, "mean_high95": high,
        "sharpe": stats["sharpe"], "sharpe_low95": stats["sharpe_low95"], "sharpe_high95": stats["sharpe_high95"],
        "worst_fall": stats["worst_fall"],
        "funding_a_year": yearly(-p["funding"]), "price_gap_a_year": yearly(p["price_moves"]),
        "trading_costs_a_year": -yearly(trading),
        "interest_a_year": yearly(curve.iloc[-1] - curve.iloc[0] - p["net"]),
        "funding_over_costs": -p["funding"] / trading if trading else np.nan,
        "net_total": total(curve),
        "net_total_without_best_month": (1 + months.drop(months.idxmax())).prod() - 1,
    }
    dearer = run(s.markets, orders, Config(cost_multiplier=1.5))
    row["net_total_1.5x_costs"] = total(above_bills(s, dearer, on))
    row["net_total_kalshi_pays_3.65"] = total(paid)
    row["net_a_year_kalshi_pays_3.65"] = yearly(paid.iloc[-1] - paid.iloc[0])
    row["low95_kalshi_pays_3.65"], row["high95_kalshi_pays_3.65"] = paid_low, paid_high
    always = pd.Series(np.nan, index=actions.index)
    always.iloc[0] = 1.0
    since = s.price.iloc[0]
    for time, price in s.price.iloc[1:].items():
        if abs(price / since - 1) >= hedged.RESET_MOVE:
            always[time], since = 1.0, price
    row["always_in_total"] = total(above_bills(s, run(s.markets, hedged.targets(s, always)), hedged.held(always)))
    row["reversed_total"] = total(run(s.markets, hedged.targets(s, actions, side=1)).equity)
    fund = s.markets[s.terms.fund].bars
    row["fund_alone_total"] = fund["close"].iloc[-1] / fund.loc[fund["start"] == actions.index[0], "ask_open"].iloc[0] - 1
    row["thinnest_margin"] = thinnest_margin(s, actions)
    reasons = {"cost check": row["funding_over_costs"] >= 2, "net return": row["net_a_year"] > 0,
               "range": low > 0, "1.5x costs": row["net_total_1.5x_costs"] > 0,
               "best month": row["net_total_without_best_month"] > 0}
    row["fails_on"] = "; ".join(k for k, ok in reasons.items() if not ok)
    return row, months


def liquidation_check(ticker: str) -> list[dict]:
    """How often history rose further than the collateral can take."""
    terms, m = hedged.TERMS[ticker], load.maintenance(ticker)
    gld = pd.read_parquet(load.CLEAN / "funds" / "GLD.parquet")
    days = pd.DatetimeIndex(gld["date"])  # the fund's own trading days
    name = config.BY_TICKER[ticker].binance
    sources = {f"Binance {name}": pd.read_parquet(load.CLEAN / "binance" / f"{name}_klines.parquet")}
    rises = {(label, n): hedged.window_rises(prices, days, n) for label, prices in sources.items() for n in (1, 2)}
    if ticker == "KXGOLDPERP":
        for n in (1, 2):
            top = gld["high"].rolling(n).max().shift(-n)
            rises["GLD daily", n] = pd.Series((top / gld["close"] - 1).to_numpy(), index=days).dropna()
    rows = []
    for (label, n), rise in rises.items():
        fresh, drifted = (hedged.survivable_rise(terms.collateral, m, d) for d in (0.0, hedged.RESET_MOVE))
        rows.append({"ticker": ticker, "source": label, "trading_days_ahead": n, "from": rise.index[0].date(),
                     "windows": len(rise), "worst_rise": rise.max(), "worst_on": rise.idxmax().date(),
                     "survives_fresh": fresh, "over_fresh": int((rise >= fresh).sum()),
                     "survives_after_drift": drifted, "over_after_drift": int((rise >= drifted).sum()),
                     "last_over_after_drift": str(rise[rise >= drifted].index.max())[:10]})
    return rows


def interest_table() -> pd.DataFrame:
    """The frozen rule beside two readings of the interest Kalshi pays. Changes no verdict."""
    rows = []
    for ticker in hedged.TERMS:
        s = hedged.setup(ticker)
        actions = hedged.decide(s.average, s.price, s.terms.hurdle_bp)
        orders, on = hedged.targets(s, actions), hedged.held(actions)
        result, dearer = (run(s.markets, orders, Config(cost_multiplier=k)) for k in (1.0, 1.5))
        for name, rate in (("none (frozen rule)", 0.0), ("rates seen quoted", kalshi_rate(on.index)),
                           ("3.65% throughout", KALSHI_INTEREST)):
            curve = above_bills(s, result, on, rate)
            low, high = yearly_range(curve)
            months = by_period(curve, "M")
            years = (curve.index[-1] - curve.index[0]) / pd.Timedelta(days=DAYS_A_YEAR)
            rows.append({"ticker": ticker, "kalshi_interest": name, "net_dollars": curve.iloc[-1] - curve.iloc[0],
                         "net_a_year": total(curve) / years, "low95": low, "high95": high,
                         "total_1.5x_costs": total(above_bills(s, dearer, on, rate)),
                         "total_without_best_month": (1 + months.drop(months.idxmax())).prod() - 1})
    return pd.DataFrame(rows)


def report() -> pd.DataFrame:
    """Statistics and chart for the frozen rule, above Treasury bills."""
    readings = []
    for ticker, name in (("KXGOLDPERP", "gold"), ("KXBTCPERP", "BTC"), ("KXXRPPERP", "XRP")):
        s = hedged.setup(ticker)
        actions = hedged.decide(s.average, s.price, s.terms.hurdle_bp)
        result, on = run(s.markets, hedged.targets(s, actions), Config()), hedged.held(actions)
        times = on.index.append(result.equity.index[-1:])
        readings.append(tearsheet.Reading(
            f"Hedged funding, {name}", result, above_bills(s, result, on), paired=True,
            lines={"Before giving up interest": result.equity.reindex(times),
                   "If Kalshi paid 3.65% on collateral": above_bills(s, result, on, KALSHI_INTEREST)}))
    return tearsheet.save("strategy2", "Strategy 2, hedged funding: cumulative P&L, share of starting account",
                          readings, main="Net, above Treasury bills")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="only the statistics and the chart")
    parser.add_argument("--interest", action="store_true", help="only what Kalshi's interest changes")
    args = parser.parse_args()
    if args.interest:
        table = interest_table()
        table.round(5).to_csv(TABLES / "strategy2_interest.csv", index=False)
        print(table.round(4).to_string())
        return
    if args.report:
        print(tearsheet.markdown(report()))
        return
    rows, periods, checks = [], [], []
    for ticker in hedged.TERMS:
        row, months = evaluate(ticker)
        rows.append(row)
        periods += [{"ticker": ticker, "month": str(k), "net_above_bills": v} for k, v in months.items()]
        checks += liquidation_check(ticker)
    for name, table in (("strategy2", rows), ("strategy2_months", periods), ("strategy2_liquidation", checks)):
        frame = pd.DataFrame(table)
        frame.round(4).to_csv(TABLES / f"{name}.csv", index=False)
        print(frame.round(4).T.to_string() if name == "strategy2" else frame.round(4).to_string())


if __name__ == "__main__":
    main()
