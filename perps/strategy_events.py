"""Test of trading after major events. See docs/perps/rules/strategy-events.md.

python -m perps.strategy_events download   # S&P 500 daily and Binance five-minute prices
python -m perps.strategy_events map        # reactions before 2024, for information
python -m perps.strategy_events build      # then check, final and report, with --readings
"""

from __future__ import annotations

import argparse
import hashlib
import io
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import announce, config, events, load, tearsheet, trend
from perps.backtest import Config, Market, Result, bars_from_prices, run
from perps.clean import binance_klines, yahoo_frame
from perps.download import _stamp, _ts, fetch, list_s3
from perps.http import Client
from perps.intraday import Quotes
from perps.rawstore import RawStore
from perps.stats import best_of_many, daily_returns, part, summary, trade_table, weekly_range
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END, simulate, without_best_month
from perps.strategy_intraday import trading_days

NAME = "strategy_events"
TABLES = config.REPORT_DIR / "tables"
STEP = announce.STEP
GOLD, WTI = "KXGOLDPERP", "KXWTIFUTURE"
FIVE_MINUTES = {"KXBTCPERP": "BTCUSDT", "KXETHPERP": "ETHUSDT"}
READINGS = {
    **{f"F-{f}-{g}": f"Follow-through, {f}, {g}" for f in events.FAMILIES for g in events.MARKETS},
    **{f"L-{f}": f"Laggards, {f}" for f in events.FAMILIES},
    "I-gold": "Same day, gold", "I-crypto": "Same day, crypto", "I-wti": "Same day, WTI",
}
DRAWS = 2000
GPR = "https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent.xls"
HORIZONS = (1, 3, 5, 10, 20)
SPANS = {"build": {"before 2024": None}, "check": {"2024-2025": CHECK_FROM},
         "final": {"2026": FINAL_FROM, "2024-2026": CHECK_FROM}}


def download(log=print) -> None:
    client, store, now = Client(), RawStore(config.DATA_DIR / "raw"), int(time.time())
    client.session.headers["User-Agent"] = "Mozilla/5.0"
    if not store.keys("yahoo/GSPC/"):
        fetch(client, store, f"yahoo/GSPC/{_stamp(now)}", f"{config.YAHOO}/%5EGSPC",
              {"period1": _ts("2000-01-01"), "period2": now, "interval": "1d", "events": "div,split"})
    yahoo_frame(store.read(store.keys("yahoo/GSPC/")[-1])).to_parquet(load.CLEAN / "funds" / "GSPC.parquet", index=False)
    if not store.keys("gpr/"):
        fetch(client, store, f"gpr/{_stamp(now)}", GPR)
    sheet = pd.read_excel(io.BytesIO(store.read(store.keys("gpr/")[-1])))
    sheet[["date", "GPRD", "event"]].to_parquet(load.CLEAN / "gpr.parquet", index=False)
    client, base = Client(), "data/futures/um"
    for symbol in FIVE_MINUTES.values():
        months = list_s3(client, f"{base}/monthly/klines/{symbol}/5m/")
        newest = max(k[-11:-4] for k in months)
        days = {k: v for k, v in list_s3(client, f"{base}/daily/klines/{symbol}/5m/").items() if k[-14:-7] > newest}
        for key, etag in {**months, **days}.items():
            name = "binance_perp5m/" + key.removeprefix(base + "/")
            if store.has_final(name):
                continue
            body = client.get(f"{config.BINANCE}/{key}").content
            if "-" not in etag and hashlib.md5(body).hexdigest() != etag:
                raise ValueError(f"checksum mismatch for {key}")
            store.save(name, body, f"{config.BINANCE}/{key}", True)
        frames = [binance_klines([store.read(k)], 5) for k in store.keys("binance_perp5m/") if f"/{symbol}/" in k]
        frame = pd.concat(frames).drop_duplicates("end").sort_values("end", ignore_index=True)
        frame.insert(0, "start", frame["end"] - STEP)
        frame.to_parquet(load.CLEAN / "binance" / f"{symbol}_5m.parquet", index=False)
        log(f"{symbol}: {len(frame)} five-minute candles")


WTI_CLOCK = ((8, 25), (9, 0), (9, 55), (10, 30), (13, 55), (14, 30), (16, 0))


def wti_candles(end: pd.Timestamp) -> pd.DataFrame:
    """Flat five-minute candles at the moments rule I needs, from the held contract's quotes.

    Each moment also gets the candle before it, because the backtester sizes an order on the last
    price seen. Prices between these moments are not bought, so a fall inside a trade is not seen.
    """
    oil, news = (Quotes.load(n, "CL", end) for n in ("oil", "oilnews"))
    rows = []
    for day in trading_days("CL", end):
        held = oil.contract(day)
        for clock in WTI_CLOCK:
            time_ = announce.eastern(day, *clock)
            found = (news if clock[0] in (8, 9, 13, 14) and clock != (9, 55) else oil).at(held, time_)
            if found:
                rows += [(time_ - STEP, found[1]), (time_, found[1])]
    out = pd.DataFrame(rows, columns=["start", "open"]).drop_duplicates("start", keep="last")
    out["end"] = out["start"] + STEP
    return out.assign(high=out["open"], low=out["open"], close=out["open"]).sort_values("start", ignore_index=True)


def event_table(family: str) -> pd.DataFrame:
    """Every event of a family, in order. Uses no price of a market under test."""
    if family == "scheduled":
        dates = events.scheduled()
        return dates.assign(since=dates["date"])
    if family == "selloff":
        return events.table(family, events.selloffs(events.shares()))
    index = pd.read_parquet(load.CLEAN / "gpr.parquet").set_index("date")["GPRD"]
    return events.table(family, events.spikes(index))


@dataclass
class Run:
    result: Result
    signals: pd.DataFrame  # market, time, side, move: gain before costs, without the backtester


class Daily:
    """Rules F and L up to the end of a stage."""

    def __init__(self, reading: str, stage: str):
        rule, self.family, *group = reading.split("-")
        self.rule, self.hold = rule, events.FAMILIES[self.family]
        self.markets = events.MARKETS[group[0]] if group else events.ALL
        every, self.calendar = events.data(STAGE_END[stage])
        self.close = events.closes(every, self.calendar)
        self.days = {m: every[m] for m in self.markets}
        table = event_table(self.family)
        self.seen = events.reactions(table[table["since"] >= self.calendar[0].tz_localize(None)], self.close)
        self.signals = (events.follow(self.seen, self.markets) if rule == "F"
                        else events.laggards(self.seen, events.PAST[self.family]))
        self.moves = events.later_moves(self.days, self.calendar, self.hold)

    def simulate(self, cost: float = 1.0, funding: str = "zero", signals=None, markets=None) -> Result:
        markets = markets or self.markets
        wanted = events.targets(self.signals if signals is None else signals, self.days, self.calendar, self.hold,
                                self.markets)
        return simulate({m: self.days[m] for m in markets}, wanted[markets].dropna(how="all"), funding, cost)

    def flipped(self, rng) -> Result:
        return self.simulate(signals=self.signals.assign(side=rng.choice([-1.0, 1.0], len(self.signals))))

    def gains(self, signals: pd.DataFrame) -> pd.DataFrame:
        move = [self.moves[s.market].iloc[s.row] * s.side * 1e4 for s in signals.itertuples()]
        return signals.assign(time=self.calendar[signals["row"].astype(int)], move=move).dropna(subset=["move"])

    def ordinary(self) -> pd.DataFrame:
        """The same rule on every trading day without an event of this family."""
        quiet = np.setdiff1d(np.arange(events.VOL_DAYS + 1, len(self.calendar)), self.seen["row"])
        dates = self.calendar[quiet].tz_localize(None).normalize()
        table = pd.DataFrame({"date": dates, "kind": "ordinary", "since": dates})
        seen = events.reactions(table, self.close)
        if self.rule == "L":
            return self.gains(events.ordinary_laggards(seen, events.PAST[self.family]))
        return self.gains(events.follow(seen, self.markets))


class Intraday:
    """Rule I up to the end of a stage."""

    def __init__(self, reading: str, stage: str):
        name = reading.split("-")[1]
        self.markets = {"gold": [GOLD], "crypto": list(FIVE_MINUTES), "wti": [WTI]}[name]
        table, self.trades, self.quiet, self.bars = events.scheduled(), {}, {}, {}
        for m in self.markets:
            candles = self.candles(m, STAGE_END[stage])
            candles = candles[candles["end"] < STAGE_END[stage]].reset_index(drop=True)
            prices = candles.rename(columns={"start": "time", "open": "price"})
            trades, self.quiet[m] = events.intraday_signals(prices, table)
            keep = np.zeros(len(candles), dtype=bool)
            starts = pd.DatetimeIndex(candles["start"])
            for t in trades.itertuples():
                keep[starts.searchsorted(t.enter - STEP):starts.searchsorted(t.exit, side="right")] = True
            self.trades[m], self.bars[m] = trades, candles[keep].reset_index(drop=True)
        self.signals = self.gains(self.trades)

    @staticmethod
    def candles(market: str, end: pd.Timestamp) -> pd.DataFrame:
        if market == GOLD:
            from perps.strategy_announcements import token_prices
            return token_prices()
        if market == WTI:
            return wti_candles(end)
        return pd.read_parquet(load.CLEAN / "binance" / f"{FIVE_MINUTES[market]}_5m.parquet")

    def gains(self, trades: dict[str, pd.DataFrame]) -> pd.DataFrame:
        rows = [t.assign(market=m, time=t["enter"], move=t["side"] * t["later"] * 1e4)[["market", "time", "side", "move"]]
                for m, t in trades.items()]
        return pd.concat(rows).sort_values("time", ignore_index=True)

    def simulate(self, cost: float = 1.0, funding: str = "zero", sides=None, markets=None) -> Result:
        markets = markets or self.markets
        wanted = {}
        for m in markets:
            t = self.trades[m]
            side = t["side"].to_numpy() if sides is None else sides[m]
            wanted[m] = pd.concat([pd.Series(side / len(self.markets), t["enter"]), pd.Series(0.0, t["exit"])])
        table = pd.DataFrame(wanted).sort_index()
        built = {}
        for m in markets:
            paid = None
            if funding == "stressed":  # every trade is charged a bad day's funding once
                paid = pd.DataFrame({"time": self.trades[m]["exit"], "rate": load.stress_rate(m), "against": True})
            built[m] = Market(bars_from_prices(self.bars[m], load.assumed_spread_bp(m)),
                              config.TAKER_FEE_BP[config.BY_TICKER[m].group], load.maintenance(m), paid)
        return run(built, table, Config(cost_multiplier=cost))

    def flipped(self, rng) -> Result:
        return self.simulate(sides={m: rng.choice([-1.0, 1.0], len(t)) for m, t in self.trades.items()})

    def ordinary(self) -> pd.DataFrame:
        return self.gains(self.quiet)


def make(reading: str, stage: str):
    return (Intraday if reading.startswith("I-") else Daily)(reading, stage)


def grown(equity: pd.Series) -> float:
    return equity.iloc[-1] / equity.iloc[0] - 1


def ordinary_draws(events_: pd.DataFrame, ordinary: pd.DataFrame, seed: int = 0) -> np.ndarray:
    """Average gain when each year's event days are swapped for as many ordinary days. Days move whole."""
    rng = np.random.default_rng(seed)
    total, count = np.zeros(DRAWS), np.zeros(DRAWS)
    day = ordinary["time"].dt.normalize()
    by_day = ordinary.groupby(day)["move"].agg(["sum", "count"])
    needed = events_["time"].dt.normalize().drop_duplicates()
    for year, n in needed.groupby(needed.dt.year).size().items():
        pool = by_day[by_day.index.year == year].to_numpy(dtype=float)
        if len(pool):
            pick = rng.integers(0, len(pool), (DRAWS, n))
            total += pool[pick, 0].sum(axis=1)
            count += pool[pick, 1].sum(axis=1)
    return total / count


def judge(test, start: pd.Timestamp | None) -> dict:
    result = test.simulate()
    trades, equity = trade_table(result), result.equity
    first = trades["opened"].min()
    equity = part(equity, start if start is not None else first)
    if start is not None:
        trades = trades[trades["opened"] >= start]
    low, high = weekly_range(trades, "opened", "net_bp")
    s = summary(equity)
    row = {"from": equity.index[0].date(), "to": equity.index[-1].date(), "trades": len(trades),
           "event_days": trades["opened"].dt.date.nunique(), "win_rate": (trades["net_bp"] > 0).mean(),
           "gross_bp": trades["gross_bp"].mean(), "cost_bp": trades["cost_bp"].mean(),
           "gain_over_cost": trades["gross_bp"].mean() / trades["cost_bp"].mean(),
           "net_bp": trades["net_bp"].mean(), "net_low95": low, "net_high95": high,
           **{k: s[k] for k in ("total_return", "return_a_year", "sharpe", "sharpe_low95", "sharpe_high95", "worst_fall")},
           "liquidations": result.liquidations}
    since = start if start is not None else first
    row["return_1.5x_costs"] = grown(part(test.simulate(cost=1.5).equity, since))
    row["return_stressed_funding"] = grown(part(test.simulate(funding="stressed").equity, since))
    row["return_without_best_month"] = without_best_month(equity)
    if len(test.markets) > 1:
        left = {m: grown(part(test.simulate(markets=[k for k in test.markets if k != m]).equity, since)) for m in test.markets}
        row["worst_left_out"], row["return_worst_left_out"] = min(left, key=left.get), min(left.values())
    rng = np.random.default_rng(0)
    others = [grown(part(test.flipped(rng).equity, since)) for _ in range(100)]
    row["random_side_beaten_pct"] = np.mean([row["total_return"] > o for o in others]) * 100
    signals = test.signals if isinstance(test, Intraday) else test.gains(test.signals)
    signals, ordinary = signals[signals["time"] >= since], test.ordinary()
    ordinary = ordinary[ordinary["time"] >= since]
    draws = ordinary_draws(signals, ordinary)
    row["event_gain_bp"], row["ordinary_gain_bp"] = signals["move"].mean(), ordinary["move"].mean()
    row["beats_ordinary_days_pct"] = (signals["move"].mean() > draws).mean() * 100
    return row


@dataclass(frozen=True)
class Study:
    """A set of readings judged together."""

    name: str
    readings: dict[str, str]
    make: Callable


def one(job: tuple[str, str, Callable]) -> tuple[list[dict], pd.DataFrame, pd.Series]:
    """A reading at one stage: its numbers, its trades and its daily returns."""
    reading, stage, build = job
    test = build(reading, stage)
    result = test.simulate()
    trades = trade_table(result).assign(reading=reading)
    rows = [{"reading": reading, "period": name, **judge(test, start)} for name, start in SPANS[stage].items()]
    since = trades["opened"].min() if stage == "build" else CHECK_FROM
    return rows, trades, daily_returns(part(result.equity, since))


def stage_run(stage: str, readings: list[str], study: Study | None = None) -> None:
    study = study or Study(NAME, READINGS, make)
    with ProcessPoolExecutor() as pool:
        done = dict(zip(readings, pool.map(one, [(r, stage, study.make) for r in readings]), strict=True))
    table = pd.DataFrame([row for rows, _, _ in done.values() for row in rows])
    if stage == "final":
        returns = pd.DataFrame({r: d for r, (_, _, d) in done.items()}).fillna(0.0)
        table["chance_with_no_edge"] = table["reading"].map(best_of_many(returns, len(study.readings)))
    periods = []
    for reading, (_, _, returns) in done.items():
        label = returns.index.tz_localize(None).to_period("Y" if stage == "build" else "Q")
        periods += [{"reading": reading, "period": str(k), "return": v}
                    for k, v in ((1 + returns).groupby(label).prod() - 1).items()]
    merge(table, TABLES / f"{study.name}_{stage}.csv", readings, study.readings)
    merge(pd.DataFrame(periods), TABLES / f"{study.name}_{stage}_periods.csv", readings, study.readings)
    merge(pd.concat([t for _, t, _ in done.values()]), TABLES / f"{study.name}_{stage}_trades.csv", readings, study.readings)
    print(table.round(3).T.to_string())


def merge(frame: pd.DataFrame, path, readings: list[str], every: dict[str, str]) -> None:
    """Rows of readings run now replace their old ones; others stay."""
    if path.exists():
        old = pd.read_csv(path)
        frame = pd.concat([old[~old["reading"].isin(readings)], frame])
    order = {r: i for i, r in enumerate(every)}
    frame.sort_values("reading", key=lambda s: s.map(order), kind="stable").to_csv(path, index=False, float_format="%.4f")


def reaction_map(families: list[str]) -> pd.DataFrame:
    """Before 2024 only: how big the first reaction is and what follows it. Decides nothing."""
    days, calendar = events.data(CHECK_FROM)
    close = events.closes(days, calendar)
    ordinary = np.log(close).diff() / np.log(close).diff().rolling(events.VOL_DAYS).std().shift(1)
    later = {h: events.later_moves(days, calendar, h) for h in HORIZONS}
    rows = []
    for family in families:
        table = event_table(family)
        seen = events.reactions(table[table["since"] >= calendar[0].tz_localize(None)], close)
        for kind, group in seen.groupby("kind", sort=False):
            for m in events.ALL:
                z = group[["row", m]].dropna()
                if len(z) < 5:
                    continue
                at, side = z["row"].to_numpy(dtype=int), np.sign(z[m].to_numpy())
                quiet = ordinary[m].drop(calendar[at], errors="ignore").dropna()
                row = {"family": family, "kind": kind, "market": m, "events": len(z),
                       "size": z[m].abs().mean(), "size_ordinary": quiet.abs().mean(),
                       "up_share": (z[m] > 0).mean(), "average_z": z[m].mean()}
                for h in HORIZONS:
                    raw = later[h][m].to_numpy()[at] * 1e4
                    frame = pd.DataFrame({"time": calendar[at], "v": raw * side}).dropna()
                    row[f"follow_{h}d_bp"] = frame["v"].mean()
                    if h in (5, 10):
                        row[f"follow_{h}d_low95"], row[f"follow_{h}d_high95"] = weekly_range(frame, "time", "v")
                rows.append(row)
    out = pd.DataFrame(rows)
    path = TABLES / f"{NAME}_map.csv"
    if path.exists():
        old = pd.read_csv(path)
        out = pd.concat([old[~old["family"].isin(families)], out])
    out.round(3).to_csv(path, index=False)
    return out


def always_held(test: Daily, result: Result) -> pd.Series:
    """The reading's markets in equal parts, held throughout at the rule's average exposure. No costs."""
    index, fills = result.equity.index, result.fills
    size = pd.DataFrame({m: (f["quantity"].cumsum() * f["mid"]).set_axis(f["time"])[lambda x: ~x.index.duplicated(keep="last")]
                         .reindex(index, method="ffill") for m, f in fills.groupby("market")}).fillna(0.0)
    share = (size.abs().sum(axis=1) / result.equity).mean()
    moves = pd.DataFrame({m: d.set_index("end")["close"].pct_change() for m, d in test.days.items()}).mean(axis=1)
    return (1 + share * moves.reindex(index).fillna(0.0)).cumprod() * result.equity.iloc[0]


def report(families: list[str]) -> None:
    """Statistics and charts of what was already opened. Runs no new stage."""
    for family in families:
        sheet = []
        for reading in READINGS:
            stage = REACHED.get(reading)
            if stage is None or (f"-{family}" not in reading and not (family == "scheduled" and reading[0] == "I")):
                continue
            test = make(reading, stage)
            result = test.simulate()
            began = part(result.equity, trade_table(result)["opened"].min())
            lines = {"Before costs": part(test.simulate(cost=1e-9).equity, began.index[0])}
            if isinstance(test, Daily):
                lines["Markets held all the time, same average exposure"] = part(always_held(test, result), began.index[0])
            sheet.append(tearsheet.Reading(READINGS[reading], result, equity=began,
                                           start=None if stage == "build" else CHECK_FROM, lines=lines))
        tearsheet.save(f"{NAME}_{family}", f"Trading after {TITLES[family]}: cumulative P&L, share of starting account",
                       sheet, main="Net of all costs")


TITLES = {"scheduled": "scheduled news", "geopolitical": "geopolitical shocks", "selloff": "share-market selloffs"}
# The last stage each reading reached.
REACHED = {"F-scheduled-energy": "build", "F-scheduled-metals": "build", "F-scheduled-crypto": "build",
           "L-scheduled": "build", "I-gold": "build", "I-crypto": "build", "I-wti": "build",
           "F-selloff-energy": "check", "F-selloff-metals": "build", "F-selloff-crypto": "build", "L-selloff": "final",
           "F-geopolitical-energy": "check", "F-geopolitical-metals": "check", "F-geopolitical-crypto": "build",
           "L-geopolitical": "check"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["download", "map", *STAGE_END, "report"])
    parser.add_argument("--readings", nargs="+", choices=list(READINGS), default=list(READINGS))
    parser.add_argument("--families", nargs="+", choices=list(events.FAMILIES), default=list(events.FAMILIES))
    args = parser.parse_args()
    if args.command == "download":
        download()
    elif args.command == "map":
        print(reaction_map(args.families).round(2).to_string())
    elif args.command == "report":
        report(args.families)
    else:
        stage_run(args.command, args.readings)


if __name__ == "__main__":
    main()
