"""Test of gold around Fed and inflation news. See docs/perps/rules/strategy-announcements.md.

python -m perps.strategy_announcements download   # Binance five-minute prices of PAX Gold
python -m perps.strategy_announcements quality    # how well the stand-ins track, no event returns
python -m perps.strategy_announcements build      # then check, final, kalshi, report
"""

from __future__ import annotations

import argparse
import hashlib

import numpy as np
import pandas as pd

from perps import announce, config, load, tearsheet
from perps.announce import GOLD, STEP
from perps.backtest import Config, Market, Result, bars_from_prices, run
from perps.clean import binance_klines
from perps.download import list_s3
from perps.http import Client
from perps.rawstore import RawStore
from perps.stats import by_period, daily_returns, part, summary, trade_table, weekly_range
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END

NAME, SYMBOL = "strategy_announcements", "PAXGUSDT"
TABLES = config.REPORT_DIR / "tables"
KEYS = "binance_spot5m/"
DRAWS = 10_000
KALSHI_FROM = pd.Timestamp("2026-09-10")
FEE_BP = config.TAKER_FEE_BP["metals"]
DAY = pd.Timedelta(days=1)


def download(log=print) -> None:
    client, store, base = Client(), RawStore(config.DATA_DIR / "raw"), "data/spot"
    months = list_s3(client, f"{base}/monthly/klines/{SYMBOL}/5m/")
    newest = max(k[-11:-4] for k in months)
    days = {k: v for k, v in list_s3(client, f"{base}/daily/klines/{SYMBOL}/5m/").items() if k[-14:-7] > newest}
    for key, etag in {**months, **days}.items():
        name = KEYS + key.removeprefix(base + "/")
        if store.has_final(name):
            continue
        body = client.get(f"{config.BINANCE}/{key}").content
        if "-" not in etag and hashlib.md5(body).hexdigest() != etag:
            raise ValueError(f"checksum mismatch for {key}")
        store.save(name, body, f"{config.BINANCE}/{key}", True)
    log(f"{SYMBOL}: {len(months)} months, {len(days)} days of five-minute candles")


def token_prices() -> pd.DataFrame:
    """PAX Gold, a token for one ounce of gold, around the clock. Cached as parquet."""
    path = load.CLEAN / "binance" / f"{SYMBOL}_5m.parquet"
    if not path.exists():
        store = RawStore(config.DATA_DIR / "raw")
        frames = [binance_klines([store.read(k)], 5) for k in store.keys(KEYS)]
        frame = pd.concat(frames).drop_duplicates("end").sort_values("end").reset_index(drop=True)
        frame.insert(0, "start", frame["end"] - STEP)
        frame.to_parquet(path, index=False)
    return pd.read_parquet(path)


def fund_prices() -> pd.DataFrame:
    return announce.close_to_close(pd.read_parquet(load.CLEAN / "funds" / f"{config.FUNDS[GOLD]}.parquet"))


def usual_funding() -> float:
    """What a long paid Kalshi on an average day, since gold was listed."""
    paid = load.kalshi_funding(GOLD)
    return float(paid.groupby(paid["time"].dt.tz_convert(config.EASTERN).dt.date)["rate"].sum().mean())


def funding_table(times: pd.Series, days_covered, mode: str) -> pd.DataFrame | None:
    rate = {"zero": 0.0, "usual": usual_funding(), "stressed": load.stress_rate(GOLD)}[mode]
    return pd.DataFrame({"time": times, "rate": rate * np.asarray(days_covered, dtype=float)}) if rate else None


class Test:
    """One rule on its stand-in prices, up to the end of a stage."""

    def __init__(self, rule: str, stage: str):
        self.rule, end = rule, STAGE_END[stage]
        events = announce.calendar()
        if rule == "F":
            prices = token_prices()
            self.prices = prices[prices["end"] <= end].reset_index(drop=True)
            fed = events.loc[events["event"] == "fomc", "date"]
            inside = [(a, b) for a, b in map(announce.fed_window, fed)
                      if a >= self.prices["start"].iloc[0] and b < self.prices["end"].iloc[-1]]
            self.events = pd.DatetimeIndex([b.tz_convert(config.EASTERN).tz_localize(None).normalize() for _, b in inside])
            self.targets = announce.fed_targets(self.events)
            keep = np.zeros(len(self.prices), dtype=bool)
            for a, b in inside:
                keep |= self.prices["start"].between(a - STEP, b).to_numpy()
            self.bars = self.prices[keep].reset_index(drop=True)
            self.pays = pd.Series([announce.eastern(d, 10) for d in self.events])
            self.covered = np.ones(len(self.pays))
        else:
            days = fund_prices()
            self.bars = days[days["end"] < end].reset_index(drop=True)
            self.events = pd.DatetimeIndex(events["date"].unique())
            self.held = announce.news_days(self.bars, self.events)
            self.targets = announce.day_targets(self.bars["start"], self.held)
            # Every 10 AM between one close and the next, paid at the later close.
            self.pays, self.covered = self.bars["end"], (self.bars["date"] - self.bars["before"]).dt.days

    def market(self, funding: str, times: float = 1.0) -> Market:
        paid = funding_table(self.pays, self.covered * times, funding)
        return Market(bars_from_prices(self.bars, load.assumed_spread_bp(GOLD)), FEE_BP, load.maintenance(GOLD), paid)

    def simulate(self, funding: str = "usual", cost: float = 1.0, targets: pd.DataFrame | None = None) -> Result:
        """``cost`` scales funding as well as fees and spread."""
        return run({GOLD: self.market(funding, cost)}, self.targets if targets is None else targets,
                   Config(cost_multiplier=cost))

    def windows(self) -> pd.DataFrame:
        """Every window of the rule's length, news or not: when it ended and gold's move in bp."""
        if self.rule == "D":
            b = self.bars
            return pd.DataFrame({"day": b["date"], "news": self.held, "move_bp": (b["close"] / b["open"] - 1) * 1e4})
        opens = self.prices.set_index("start")["open"]
        first = opens.index[0].tz_convert(config.EASTERN).tz_localize(None).normalize() + 2 * DAY
        last = opens.index[-1].tz_convert(config.EASTERN).tz_localize(None).normalize() - DAY
        days = [d for d in pd.date_range(first, last) if 1 <= d.dayofweek <= 4]  # Tuesday to Friday, like the news
        edges = [announce.fed_window(d) for d in days]
        moves = opens.reindex([b for _, b in edges]).to_numpy() / opens.reindex([a for a, _ in edges]).to_numpy() - 1
        table = pd.DataFrame({"day": days, "news": pd.DatetimeIndex(days).isin(self.events), "move_bp": moves * 1e4})
        return table.dropna().reset_index(drop=True)


def random_windows(windows: pd.DataFrame, seed: int = 0) -> np.ndarray:
    """Average move of the same number of ordinary windows in each year, many times over."""
    rng, total = np.random.default_rng(seed), np.zeros(DRAWS)
    for _, year in windows.groupby(windows["day"].dt.year):
        n, ordinary = int(year["news"].sum()), year.loc[~year["news"], "move_bp"].to_numpy()
        if n:
            order = np.argpartition(rng.random((DRAWS, len(ordinary))), n - 1, axis=1)[:, :n]
            total += ordinary[order].sum(axis=1)
    return total / windows["news"].sum()


def grown(equity: pd.Series) -> float:
    return equity.iloc[-1] / equity.iloc[0] - 1


def judge(test: Test, start: pd.Timestamp | None, end: pd.Timestamp | None = None) -> dict:
    """Every number the pass mark needs, for trades opened in [start, end)."""
    result = test.simulate()

    def within(frame, column):
        times = frame[column]
        return frame[(times >= start if start is not None else True) & (times < end if end is not None else True)]

    trades = within(trade_table(result), "opened")
    equity = part(result.equity, start, end)
    windows = test.windows()
    windows = windows[windows["day"].ge(start.tz_localize(None) if start is not None else windows["day"].iloc[0])
                      & (windows["day"].lt(end.tz_localize(None)) if end is not None else True)]
    others, news = random_windows(windows), windows.loc[windows["news"], "move_bp"]
    low, high = weekly_range(trades, "opened", "net_bp")
    months, best = by_period(equity, "M"), trades["net_bp"].max() / 1e4
    s = summary(equity)
    alternatives = {name: grown(part(test.simulate(**o).equity, start, end)) for name, o in
                    {"zero_funding": {"funding": "zero"}, "stressed_funding": {"funding": "stressed"},
                     "1.5x_costs": {"cost": 1.5}}.items()}
    return {
        "from": equity.index[0].date(), "to": equity.index[-1].date(), "trades": len(trades),
        "news_windows": len(news), "win_rate": (trades["net_bp"] > 0).mean(), "gross_bp": trades["gross_bp"].mean(),
        "cost_bp": trades["cost_bp"].mean(), "funding_bp": trades["funding_bp"].mean(),
        "gain_over_cost": trades["gross_bp"].mean() / (trades["cost_bp"] + trades["funding_bp"]).mean(),
        "net_bp": trades["net_bp"].mean(), "net_low95": low, "net_high95": high,
        "news_move_bp": news.mean(), "ordinary_move_bp": windows.loc[~windows["news"], "move_bp"].mean(),
        "beats_random_windows_pct": (news.mean() > others).mean() * 100,
        "total_return": s["total_return"], "return_a_year": s["return_a_year"], "sharpe": s["sharpe"],
        "sharpe_low95": s["sharpe_low95"], "sharpe_high95": s["sharpe_high95"], "worst_fall": s["worst_fall"],
        **{f"return_{k}": v for k, v in alternatives.items()},
        "return_without_best_month": (1 + months.drop(months.idxmax())).prod() - 1,
        "return_without_best_trade": (1 + s["total_return"]) / (1 + best) - 1,
        "liquidations": result.liquidations,
    }


def by_event(test: Test, stage: str) -> list[dict]:
    """For information: the news-day move split by kind of news and by year."""
    windows, events = test.windows(), announce.calendar()
    rows = []
    for name in ("fomc", "cpi") if test.rule == "D" else ("fomc",):
        days = events.loc[events["event"] == name, "date"]
        held = announce.news_days(test.bars, days) if test.rule == "D" else windows["news"].to_numpy()
        for year, w in windows[held].groupby(windows["day"].dt.year):
            usual = windows[(windows["day"].dt.year == year) & ~windows["news"]]["move_bp"].mean()
            rows.append({"rule": test.rule, "stage": stage, "event": name, "year": year, "windows": len(w),
                         "move_bp": w["move_bp"].mean(), "ordinary_move_bp": usual, "up_share": (w["move_bp"] > 0).mean()})
    return rows


def stage_run(stage: str, rules: list[str]) -> None:
    rows, split, listing = [], [], []
    for rule in rules:
        test = Test(rule, stage)
        spans = {"build": {"before 2024": (None, None)}, "check": {"2024-2025": (CHECK_FROM, None)},
                 "final": {"2026": (FINAL_FROM, None), "2024-2026": (CHECK_FROM, None)}}[stage]
        rows += [{"rule": rule, "period": name, **judge(test, *span)} for name, span in spans.items()]
        split += by_event(test, stage)
        listing.append(trade_table(test.simulate()).assign(rule=rule))
    table = pd.DataFrame(rows)
    table.round(4).to_csv(TABLES / f"{NAME}_{stage}.csv", index=False)
    pd.DataFrame(split).round(3).to_csv(TABLES / f"{NAME}_{stage}_events.csv", index=False)
    pd.concat(listing).round(3).to_csv(TABLES / f"{NAME}_{stage}_trades.csv", index=False)
    print(table.round(3).T.to_string())
    print(pd.DataFrame(split).round(1).to_string())


def quality() -> None:
    """Does the token follow gold? Daily moves against the fund, on days with no news."""
    token, fund = token_prices().set_index("end")["close"], fund_prices()
    fund = fund[fund["date"] >= "2020-10-01"].reset_index(drop=True)
    fund = fund[~announce.news_days(fund, announce.calendar()["date"].unique())]
    ends = [token.get(announce.eastern(d, 16)) for d in fund["date"]]
    begins = [token.get(announce.eastern(d, 16)) for d in fund["before"]]
    moves = pd.DataFrame({"year": fund["date"].dt.year.to_numpy(), "fund": (fund["close"] / fund["open"] - 1).to_numpy() * 1e4,
                          "token": (np.array(ends, dtype=float) / np.array(begins, dtype=float) - 1) * 1e4}).dropna()
    rows = [{"year": y, "days": len(m), "correlation": m["fund"].corr(m["token"]),
             "difference_std_bp": (m["token"] - m["fund"]).std()} for y, m in moves.groupby("year")]
    table = pd.DataFrame(rows)
    table.round(3).to_csv(TABLES / f"{NAME}_quality.csv", index=False)
    print(table.round(3).to_string())
    test = Test("F", "final")
    expected = len(test.events) * 289
    print(f"{len(test.events)} Fed windows, {expected - len(test.bars)} of {expected} candles missing")


def kalshi_window() -> None:
    """Information only: both rules on Kalshi's own one-minute quotes and funding, beside the stand-ins."""
    events, market = announce.calendar(), load.kalshi_market(GOLD, 1)
    events = events[events["date"] > KALSHI_FROM]
    rows = []
    for rule in announce.RULES:
        if rule == "F":
            targets = announce.fed_targets(events.loc[events["event"] == "fomc", "date"])
        else:
            fund = fund_prices()
            held = fund[announce.news_days(fund, events["date"].unique())]
            edges = [(announce.eastern(a, announce.CLOSE), announce.eastern(b, announce.CLOSE))
                     for a, b in zip(held["before"], held["date"], strict=True)]
            wanted = {b: 0.0 for _, b in edges} | {a: 1.0 for a, _ in edges}
            targets = pd.DataFrame({GOLD: wanted}).sort_index()
        real = trade_table(run({GOLD: market}, targets)).assign(source="kalshi")
        near = trade_table(Test(rule, "final").simulate())
        near = near[near["opened"] >= real["opened"].iloc[0] - DAY].assign(source="stand-in")
        rows.append(pd.concat([real, near]).assign(rule=rule))
    table = pd.concat(rows)
    table.round(3).to_csv(TABLES / f"{NAME}_kalshi.csv", index=False)
    print(table.round(2).to_string())
    print(table.groupby(["rule", "source"])[["gross_bp", "cost_bp", "funding_bp", "net_bp"]].agg(["mean"]).round(2))


def report(reached: dict[str, str]) -> None:
    """Statistics and chart of what was already opened. Runs no new stage."""
    readings = []
    for rule, stage in reached.items():
        test = Test(rule, stage)
        result = test.simulate()
        every = fund_prices().set_index("end")
        every = (every["close"] / every["open"] - 1)[lambda s: (s.index >= result.equity.index[0]) & (s.index <= result.equity.index[-1])]
        share = test.windows()["news"].sum() / len(every)
        always = (1 + every * share).cumprod() * result.equity.iloc[0]
        readings.append(tearsheet.Reading(
            announce.RULES[rule], result, start=None if stage == "build" else CHECK_FROM,
            lines={"Before costs and funding": test.simulate("zero", 1e-9).equity,
                   "Gold held all the time, scaled to the same exposure": always}))
    tearsheet.save(NAME, "Gold around Fed and inflation news: cumulative P&L, share of starting account", readings,
                   main="Net of all costs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["download", "quality", *STAGE_END, "kalshi", "report"])
    parser.add_argument("--rules", nargs="+", choices=list(announce.RULES), default=list(announce.RULES))
    args = parser.parse_args()
    if args.command in STAGE_END:
        stage_run(args.command, args.rules)
    elif args.command == "report":
        report(REACHED)
    else:
        {"download": download, "quality": quality, "kalshi": kalshi_window}[args.command]()


# The last stage each rule reached.
REACHED = {"F": "build", "D": "build"}


if __name__ == "__main__":
    main()
