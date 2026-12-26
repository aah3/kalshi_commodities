"""Test of strategy 5, the Sunday oil reopen. See docs/perps/rules/strategy-5-sunday-reopen.md."""

from __future__ import annotations

import numpy as np
import pandas as pd

from perps import config, load, reopen, tearsheet
from perps.backtest import Config, Market, Result, bars_from_prices, run
from perps.stats import trade_table, weekly_range

TABLES = config.REPORT_DIR / "tables"
FIRST, LAST = "2026-04-05", "2026-12-20"
KALSHI_FROM = {"KXWTIFUTURE": "2026-10-18", "KXBRENTFUTURE": "2026-11-22"}
AFTER_PAPER = pd.Timestamp("2026-11-01")
SPREAD_BP = {"KXWTIFUTURE": (8.5, 3.67), "KXBRENTFUTURE": (9.0, 6.4)}  # stand-in entry, exit
NAMES = {"KXWTIFUTURE": "WTI", "KXBRENTFUTURE": "Brent"}
DRAWS = 10_000
PATH_MINUTES = (1, 5, 15, 30, 45, 60)


def reopen_hours(bars: pd.DataFrame) -> pd.DataFrame:
    """Only 6 to 9 PM ET on Sundays: nothing is held outside them."""
    local = bars["start"].dt.tz_convert(config.EASTERN)
    return bars[(local.dt.dayofweek == 6) & local.dt.hour.between(18, 20)].reset_index(drop=True)


def binance(ticker: str) -> pd.DataFrame:
    prices = pd.read_parquet(load.CLEAN / "binance" / f"{reopen.SOURCES[ticker]}_minutes.parquet")
    prices.insert(0, "start", prices["end"] - reopen.MINUTE)
    return prices


def stand_in(ticker: str, prices: pd.DataFrame) -> Market:
    """Binance prices with Kalshi's fee, and a dearer spread in the reopen's first half hour."""
    prices = reopen_hours(prices)
    local = prices["start"].dt.tz_convert(config.EASTERN)
    entry, later = SPREAD_BP[ticker]
    early = (local.dt.hour == 18) & (local.dt.minute <= 30)
    spread = pd.Series(np.where(early, entry, later), index=prices.index)
    return Market(bars_from_prices(prices, spread), config.TAKER_FEE_BP["energy"], load.maintenance(ticker))


def kalshi(ticker: str) -> Market:
    market = load.kalshi_market(ticker, 1)
    market.bars = reopen_hours(market.bars)
    return market


class Test:
    """One market: stand-in weekends, then Kalshi's own."""

    def __init__(self, ticker: str):
        self.ticker, prices = ticker, binance(ticker)
        self.moves = reopen.weekend_moves(prices, reopen.sundays(FIRST, LAST))
        own = self.moves["sunday"] >= KALSHI_FROM[ticker]
        self.sources = {"stand-in": (stand_in(ticker, prices), self.moves[~own]),
                        "kalshi": (kalshi(ticker), self.moves[own])}

    def results(self, cost: float = 1.0, side=lambda m: np.sign(m["move"])) -> dict[str, Result]:
        out = {}
        for name, (market, moves) in self.sources.items():
            wanted = reopen.targets(self.ticker, market.bars, moves, side(moves))
            days = moves["decided"].dt.date
            keep = market.bars["start"].dt.tz_convert(config.EASTERN).dt.date.isin(set(days))
            piece = Market(market.bars[keep].reset_index(drop=True), market.taker_bp, market.maintenance,
                           market.funding, market.funding_tick)
            out[name] = run({self.ticker: piece}, wanted, Config(cost_multiplier=cost))
        return out

    def trades(self, **options) -> pd.DataFrame:
        parts = [trade_table(r).assign(source=name) for name, r in self.results(**options).items()]
        table = pd.concat(parts, ignore_index=True)
        local = table["opened"].dt.tz_convert(config.EASTERN)
        table.insert(0, "sunday", local.dt.normalize().dt.tz_localize(None))
        table.insert(1, "entry_et", local.dt.strftime("%H:%M"))
        return table.merge(self.moves[["sunday", "move", "friday_price", "sunday_price"]], on="sunday")

    def held_at_entry(self, trades: pd.DataFrame) -> pd.Series:
        """Kalshi's entry mid against its own Friday close, in bp."""
        bars = load.kalshi_bars(self.ticker, 1).dropna(subset=["close"]).set_index("end")["close"]
        opens = kalshi(self.ticker).bars.set_index("start")
        middle = (opens["bid_open"] + opens["ask_open"]) / 2
        out = {}
        for t in trades[trades["source"] == "kalshi"].itertuples():
            friday = reopen.eastern(t.sunday - pd.Timedelta(days=2), 17)
            before = bars[bars.index <= friday].iloc[-1]
            out[t.Index] = (middle[t.opened] / before - 1) * 1e4
        return pd.Series(out)

    def path(self, trades: pd.DataFrame) -> pd.DataFrame:
        """Mid price move in our favor, by minutes since entry."""
        rows = []
        for t in trades.itertuples():
            bars = self.sources[t.source][0].bars.set_index("end")
            first = bars.set_index("start").loc[t.opened]
            start = (first["bid_open"] + first["ask_open"]) / 2
            rows.append({m: t.side * (bars["close"].asof(t.opened + m * reopen.MINUTE) / start - 1) * 1e4
                         for m in PATH_MINUTES})
        return pd.DataFrame(rows, index=trades.index)


def describe(trades: pd.DataFrame) -> dict:
    net = trades["net_bp"]
    low, high = weekly_range(trades, "opened", "net_bp")
    return {"weekends": len(trades), "gross_bp": trades["gross_bp"].mean(), "cost_bp": trades["cost_bp"].mean(),
            "net_bp": net.mean(), "low95": low, "high95": high, "win_rate": (net > 0).mean(),
            "net_total_pct": net.sum() / 100, "best_bp": net.max(), "worst_bp": net.min()}


def random_sides(trades: pd.DataFrame, seed: int = 0) -> float:
    """Share of coin-flip versions of the same trades that this rule beats."""
    flips = np.random.default_rng(seed).choice([-1.0, 1.0], (DRAWS, len(trades)))
    return float((flips @ trades["gross_bp"].to_numpy() < trades["gross_bp"].sum()).mean())


def periods(trades: pd.DataFrame) -> dict[str, pd.DataFrame]:
    own = trades["source"] == "kalshi"
    quarter = trades["sunday"].dt.to_period("Q").astype(str)
    return {"stand-in": trades[~own], "kalshi": trades[own], "after paper": trades[trades["sunday"] >= AFTER_PAPER],
            "all": trades, **{q: trades[quarter == q] for q in sorted(quarter.unique())}}


def joined(results: dict[str, Result]) -> Result:
    """Stand-in weekends, then Kalshi's, as one account restarted at $10,000 a source."""
    first, second = results["stand-in"], results["kalshi"]
    scale = first.equity.iloc[-1] / second.equity.iloc[0]
    fills = second.fills.assign(**{c: second.fills[c] * scale for c in ("quantity", "fee", "spread", "slippage")})
    paid = second.payments.assign(paid=second.payments["paid"] * scale)
    keep = [p for p in (first.payments, paid) if len(p)] or [first.payments]
    return Result(pd.concat([first.equity, second.equity.iloc[1:] * scale]),
                  pd.concat([first.fills, fills], ignore_index=True), pd.concat(keep, ignore_index=True),
                  first.price_moves + second.price_moves * scale, first.liquidations + second.liquidations,
                  first.markets)


def main() -> None:
    tests = {t: Test(t) for t in reopen.SOURCES}
    rows, verdicts, listing, readings = [], [], [], []
    base = {t: test.trades() for t, test in tests.items()}
    for ticker, test in tests.items():
        trades, name = base[ticker], NAMES[ticker]
        trades["held_at_entry_bp"] = test.held_at_entry(trades)
        path = test.path(trades)
        dear = test.trades(cost=1.5)
        long = test.trades(side=lambda m: np.ones(len(m)))
        against = test.trades(side=lambda m: -np.sign(m["move"]))
        for period, piece in periods(trades).items():
            rows.append({"market": name, "period": period, **describe(piece),
                         "always_long_net_bp": long.loc[piece.index, "net_bp"].mean(),
                         "opposite_net_bp": against.loc[piece.index, "net_bp"].mean(),
                         "random_beaten_pct": random_sides(piece) * 100,
                         **{f"after_{m}_min_bp": path.loc[piece.index, m].mean() for m in PATH_MINUTES}})
        by = {r["period"]: r for r in rows if r["market"] == name}
        other = base[next(t for t in tests if t != ticker)]
        checks = {
            "gain_over_cost": by["stand-in"]["gross_bp"] / by["stand-in"]["cost_bp"],
            "kalshi_net_bp": by["kalshi"]["net_bp"], "after_paper_net_bp": by["after paper"]["net_bp"],
            "all_low95": by["all"]["low95"], "all_1.5x_costs_bp": dear["net_bp"].mean(),
            "all_without_best_bp": trades["net_bp"].drop(trades["net_bp"].idxmax()).mean(),
            "other_market_bp": other["net_bp"].mean(),
        }
        passed = checks["gain_over_cost"] >= 2 and all(v > 0 for k, v in checks.items() if k != "gain_over_cost")
        verdicts.append({"market": name, **checks, "passed": passed})
        listing.append(trades.assign(market=name))
        free = joined(test.results(cost=1e-9))
        long_run = joined(test.results(side=lambda m: np.ones(len(m))))
        readings.append(tearsheet.Reading(
            f"{name}: Binance stand-in, then Kalshi's quotes", joined(test.results()),
            lines={"Before fees and spread": free.equity, "Always long": long_run.equity}))
    table = pd.DataFrame(rows)
    table.round(3).to_csv(TABLES / "strategy5.csv", index=False)
    pd.DataFrame(verdicts).round(3).to_csv(TABLES / "strategy5_verdicts.csv", index=False)
    pd.concat(listing).to_csv(TABLES / "strategy5_trades.csv", index=False, float_format="%.5f")
    stats = tearsheet.save("strategy5", "Strategy 5, Sunday oil reopen: cumulative P&L, share of starting account",
                           readings, main="Net of all costs")
    print(table.round(2).T.to_string(), pd.DataFrame(verdicts).round(2).T.to_string(),
          tearsheet.markdown(stats), sep="\n\n")


if __name__ == "__main__":
    main()
