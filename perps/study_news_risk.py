"""News risk indices against commodity prices. Rules: docs/perps/rules/study-news-risk.md.

python -m perps.study_news_risk quality FACTOR     # is the index sound? Reads no prices
python -m perps.study_news_risk audit FACTOR       # headlines to read by hand
python -m perps.study_news_risk links FACTOR       # regressions, corrected for the number of tries
python -m perps.study_news_risk robust FACTOR      # the same links under other reasonable choices
python -m perps.study_news_risk periods FACTOR     # the same-day link by regime, and what a few days add
python -m perps.study_news_risk shocks FACTOR      # what prices did around jumps in the index
python -m perps.study_news_risk trade FACTOR STAGE # trading rules: build, check, final
python -m perps.study_news_risk report FACTOR      # index series, charts and statistics of what was run
"""

from __future__ import annotations

import argparse
import gzip
import io

import numpy as np
import pandas as pd

from perps import config, news_index, news_markets, news_tests, tearsheet, trend
from perps.backtest import Config, Result, run
from perps.news_factors import FACTORS, Factor
from perps.stats import by_period, daily_returns, part, summary, weekly_range
from perps.strategy1 import CHECK_FROM, FINAL_FROM, STAGE_END, without_best_month

TABLES = config.REPORT_DIR / "tables"
CHOSEN = {"mideast_war_escalation": "attention"}  # which index each factor uses: set from `quality`, before any price is read
# Dated shocks written down from general knowledge before the index was built. They test the index, never a price.
KNOWN = {"mideast_war_escalation": {
    "2016-01-04": "Saudi Arabia cuts ties with Iran", "2017-04-07": "US missiles strike Syria",
    "2017-06-05": "Gulf states blockade Qatar", "2018-04-14": "US, UK and France strike Syria",
    "2018-05-08": "US leaves the Iran nuclear deal", "2019-06-13": "Tankers attacked in the Gulf of Oman",
    "2019-09-14": "Abqaiq oil plant attacked", "2020-01-03": "Soleimani killed", "2021-05-10": "Gaza war",
    "2022-01-17": "Houthis strike Abu Dhabi", "2023-10-07": "Hamas attacks Israel", "2024-01-12": "US and UK strike Yemen",
    "2024-04-13": "Iran fires at Israel", "2024-10-01": "Iran fires at Israel again", "2025-06-13": "Israel strikes Iran",
    "2026-02-28": "Iran shock"}}
SIMPLEST_FIRST = ["mean", "attention", "surprise", "shocks", "moments", "component"]
MARKS = {"rewordings": 0.9, "models": 0.7, "halves": 0.6, "published": 0.3, "all_news": 0.3, "shocks": 0.7}
MAIN_FIVE = ["wti", "brent", "brent_wti", "wti_calendar", "gold"]
LAGGED_HOURS = (2, 8, 14, 20)  # every other file, to compare the index with itself


def save(table: pd.DataFrame, factor: Factor, name: str, show: bool = True, index: bool = False) -> pd.DataFrame:
    number = table.select_dtypes("number").columns
    table = table.assign(**{k: table[k].round(4) for k in number}) if table.columns.is_unique else table
    table.to_csv(TABLES / f"study_news_{factor.name}_{name}.csv", index=index)
    if show:
        print(f"\n{name}\n{table.to_string()}")
    return table


# Is the index sound? No prices here

def published() -> pd.Series:
    """Daily geopolitical risk index of Caldara and Iacoviello: the share of ten newspapers' articles about such risk."""
    newest = max((config.DATA_DIR / "raw" / "gpr").glob("*.gz"))
    sheet = pd.read_excel(io.BytesIO(gzip.decompress(newest.read_bytes())))
    return sheet.set_index("date")["GPRD"]


def weekly_mean(series: pd.Series) -> pd.Series:
    return series.groupby(series.index.to_period("W-FRI")).mean()


def spotted(level: pd.Series, days: pd.DatetimeIndex, reach: int = 3, mark: float = 2.0) -> pd.Series:
    """Highest index from each day's own session to ``reach`` sessions later."""
    out = {}
    for d in days:
        i = level.index.searchsorted(d)
        out[d] = level.iloc[i:i + reach + 1].max() if level.iloc[i:i + reach + 1].notna().any() else np.nan
    return pd.Series(out)


def quality(factor: Factor) -> None:
    days = news_markets.sessions()
    table, cover = news_index.scored(factor, days), news_index.coverage(days)

    def build(column="score", rows=None, cover=cover, **options):
        return news_index.index(factor, days, column, table=table if rows is None else rows, cover=cover, **options)

    main = build()
    others = {f"reworded_{k}": build(f"reworded_{k}") for k in range(1, len(factor.rewordings) + 1)}
    models = {m: build(f"score_{m}") for m in news_index.MODELS if m != news_index.MAIN_MODEL}
    hour = table["seen"].dt.tz_convert(config.EASTERN).dt.hour
    halves = [build(rows=table[hour.isin(LAGGED_HOURS) == side]) for side in (True, False)]
    risk = news_index.standard(np.log(published().reindex(days)))
    pages = news_index.standard(np.log(cover["pages"].where(cover["pages"] > 0)))
    known = pd.DatetimeIndex(list(KNOWN.get(factor.name, {})))
    rows, seen = [], {}
    for c in SIMPLEST_FIRST:
        z = main[f"z_{c}"]
        now = weekly_mean(z)
        then = weekly_mean(risk).reindex(now.index)
        old = now.index <= pd.Period("2023-12-29", "W-FRI")
        got = spotted(z, known)
        seen[c] = got
        chance = (z.rolling(4).max() >= 2).sum() / z.notna().sum()
        rows.append({
            "index": c, "rewordings": min(z.corr(o[f"z_{c}"]) for o in others.values()),
            "models": min(z.corr(o[f"z_{c}"]) for o in models.values()),
            "halves": halves[0][f"z_{c}"].corr(halves[1][f"z_{c}"]),
            "published": now[old].corr(then[old]), "published_since_2024": now[~old].corr(then[~old]),
            "all_news": abs(z.corr(pages)), "shocks": (got.dropna() >= 2).mean(), "shocks_by_chance": chance,
            "change_rewordings": min(z.diff().corr(o[f"z_{c}"].diff()) for o in others.values()),
            "change_models": min(z.diff().corr(o[f"z_{c}"].diff()) for o in models.values()),
            "change_halves": halves[0][f"z_{c}"].diff().corr(halves[1][f"z_{c}"].diff()),
            "memory_1_day": z.autocorr(1), "memory_20_days": z.autocorr(20)})
    result = pd.DataFrame(rows)
    result["passes"] = np.logical_and.reduce([result[k] >= v if k != "all_news" else result[k] <= v for k, v in MARKS.items()])
    save(result, factor, "quality")
    good = result[result["passes"]]
    if len(good):
        best = good["published"].max()
        print("chosen:", good[good["published"] >= best - 0.05]["index"].iloc[0])
    names = pd.Series(KNOWN.get(factor.name, {}))
    names.index = pd.DatetimeIndex(names.index)
    save(pd.DataFrame(seen).assign(event=names).rename_axis("day").reset_index(), factor, "known_shocks")
    year = main.index.year
    log = news_index.headlines.log()
    kept = table.groupby(table["session"].dt.year).size()
    out = pd.DataFrame({"pages_in_sample": cover["pages"].groupby(cover.index.year).sum(), "passed_filter": kept,
                        "sessions": main.groupby(year).size(), "missing_sessions": main["missing"].groupby(year).sum(),
                        "few_headlines": (main["few"] & ~main["missing"]).groupby(year).sum(),
                        "headlines_a_day": main["count"].groupby(year).median(),
                        "files_missing": (log["status"] != 200).groupby(log["seen"].dt.year).sum()})
    out["share"] = out["passed_filter"] / out["pages_in_sample"]
    save(out.rename_axis("year").reset_index(), factor, "retention")


def audit(factor: Factor, each: int = 100) -> None:
    """Random headlines above and below the strong mark, all years, to be read by hand."""
    table = news_index.scored(factor, news_markets.sessions()).drop_duplicates("headline")
    mark = news_index.strong_mark(table, "score")
    for name, rows in (("strong", table[table["score"] >= mark]), ("weak", table[table["score"] < mark])):
        for r in rows.sample(each, random_state=0).sort_values("score", ascending=False).itertuples():
            print(name, f"{r.session:%Y-%m-%d}", f"{r.score:.2f}", f"{r.direction:+.2f}", r.headline[:150], sep="\t")


# Against prices

def level(factor: Factor, **options) -> pd.Series:
    built = news_index.index(factor, news_markets.sessions(), **options)
    return built[f"z_{CHOSEN[factor.name]}"]


def links(factor: Factor) -> None:
    """All tests before 2024; then only what survived, plus oil's same-day link, on later years."""
    r, c, z = news_markets.returns(), news_markets.controls(), level(factor)
    first = news_tests.correct(news_tests.links(r, z, c, "build"))
    save(first, factor, "links_build", show=False)
    save(news_tests.tally(first), factor, "links_tally")
    print(first[first["kept"] | (first["p"] < 0.05)].sort_values("p").round(4).to_string())
    alive = first[first["kept"]]
    oil = first[first["instrument"].isin(["wti", "brent"]) & (first["lag"] == 0) & (first["frequency"] == "daily")]
    later = [news_tests.links(r, z, c, p, pd.concat([alive, oil]).drop_duplicates(["instrument", "frequency", "lag"]))
             for p in ("check", "final")]
    save(pd.concat(later), factor, "links_later")
    rows = []
    for name in r:
        for f, start in (("daily", news_tests.FORECAST_START), ("weekly", 100)):
            both = news_tests.by_frequency(pd.DataFrame({"r": r[name], "m": news_tests.change(z)}), f)
            table = news_tests.forecasts(both["r"], both["m"], start)
            for period, (a, b) in news_tests.PERIODS.items():
                if len(table[a:b]) >= 20:
                    rows.append({"instrument": name, "frequency": f, "period": period, **news_tests.forecast_skill(table[a:b])})
    save(pd.DataFrame(rows), factor, "forecasts", show=False)
    t = pd.DataFrame(rows)
    print("\nforecasts better than the plain average (Clark-West t above 1.64):",
          t.assign(good=t["clark_west_t"] > 1.64).groupby(["frequency", "period"])["good"].agg(["sum", "size"]).to_string())


def choices(factor: Factor) -> dict[str, dict]:
    """The index under every other reasonable choice, one change at a time."""
    grid = {"as chosen": {}, "average of the best premise": {"column": "score_max"}, "distance, not angle": {"column": "nearness"}}
    grid |= {f"wording {k}": {"column": f"reworded_{k}"} for k in range(1, len(factor.rewordings) + 1)}
    grid |= {f"model {m}": {"column": f"score_{m}"} for m in news_index.MODELS if m != news_index.MAIN_MODEL}
    grid |= {f"{n}-day window": {"window": n} for n in (60, 250)}
    return grid | {"fading average": {"ewma": True}, "stricter strong mark": {"strong": 0.9}}


def robust(factor: Factor) -> None:
    """Before 2024 and 2024 on, main five instruments, same day and next day, daily and weekly."""
    r, c, days = news_markets.returns()[MAIN_FIVE], news_markets.controls(), news_markets.sessions()
    table, cover = news_index.scored(factor, days), news_index.coverage(days)
    built = {name: news_index.index(factor, days, table=table, cover=cover, **o) for name, o in choices(factor).items()}
    chosen = CHOSEN[factor.name]
    series = {name: b[f"z_{chosen}"] for name, b in built.items()}
    series |= {f"statistic: {s}": built["as chosen"][f"z_{s}"] for s in SIMPLEST_FIRST if s != chosen}
    # Escalating headlines count for, easing ones against.
    signed = table.assign(signed=np.sign(table["direction"]) * (table["score"] - news_index.strong_mark(table, "score")).clip(lower=0))
    net = 1e4 * signed.groupby("session")["signed"].sum().reindex(days) / cover["pages"].where(cover["files"] >= news_index.FEWEST_FILES)
    series["escalation less easing"] = news_index.standard(net)
    rows = []
    for name, z in series.items():
        for period in news_tests.PERIODS:
            got = news_tests.links(r, z, c, period, frequencies=("daily", "weekly"), lags=(0, 1))
            rows.append(got.assign(choice=name))
    for period in news_tests.PERIODS:
        got = news_tests.links(r, series["as chosen"], c, period, frequencies=("daily", "weekly"), lags=(0,),
                               held=[*news_tests.CONTROLS, "commodities"])
        rows.append(got.assign(choice="broad commodity index also held fixed"))
    out = pd.concat(rows)
    save(out, factor, "robust", show=False)
    # A link is fragile if a reasonable choice turns its sign or takes away its significance.
    base = out[out["choice"] == "as chosen"].set_index(["period", "instrument", "frequency", "lag"])
    summary_rows = []
    for key, g in out.groupby(["period", "instrument", "frequency", "lag"], sort=False):
        b = base.loc[key]
        summary_rows.append({**dict(zip(["period", "instrument", "frequency", "lag"], key, strict=True)), "effect_bp": b["effect_bp"], "t": b["t"],
                             "lowest_bp": g["effect_bp"].min(), "highest_bp": g["effect_bp"].max(),
                             "same_sign": (np.sign(g["effect_bp"]) == np.sign(b["effect_bp"])).mean(), "significant": (g["p"] < 0.05).mean()})
    save(pd.DataFrame(summary_rows), factor, "robust_summary")


def periods(factor: Factor) -> None:
    """Information only: oil's and gold's same-day link by regime, and without the days that dominate it."""
    r, z, c = news_markets.returns(), level(factor), news_markets.controls()[news_tests.CONTROLS]
    move, rows = news_tests.change(z), []
    spans = {"2016 to 2021": ("2016", "2021"), "2022 to 2026": ("2022", "2026"), "2024 to 2026": ("2024", "2026"), "all years": ("2016", "2026")}
    for name in ("wti", "brent", "gold"):
        for label, (a, b) in spans.items():
            rows.append({"instrument": name, "days": label, **news_tests.link(r[name].loc[a:b], move.loc[a:b], c.loc[a:b], "daily", 0)})
        both = pd.concat([r[name], move], axis=1).dropna()
        for n in (1, 10):
            weight = (both.iloc[:, 0] * both.iloc[:, 1]).abs().nlargest(n).index
            rows.append({"instrument": name, "days": f"all years without the {n} most influential",
                         **news_tests.link(r[name].drop(weight), move.drop(weight), c.drop(weight), "daily", 0)})
    save(pd.DataFrame(rows), factor, "periods")
    other = pd.DataFrame({"vix": c["vix"], "shares": c["shares"], "dollar": c["dollar"],
                          "published risk index": np.log(published().reindex(move.index)).diff()})
    save(other.corrwith(move).rename("correlation").rename_axis("daily change in").reset_index(), factor, "correlations")


def shock_study(factor: Factor) -> None:
    r, z = news_markets.returns(), level(factor)
    use = z.dropna().index
    days = news_tests.shocks(z)
    out = []
    for name, (a, b) in {"before 2024": (None, "2023-12-31"), "2024 to 2026": ("2024-01-01", None)}.items():
        some = days[(days >= (pd.Timestamp(a) if a else days[0])) & (days <= (pd.Timestamp(b) if b else days[-1]))]
        got = news_tests.shock_table(r.loc[use[0]:][a:b], some)
        out.append(got.assign(period=name))
    save(pd.concat(out), factor, "shocks", show=False)
    print(pd.concat(out).pivot_table(index="instrument", columns=["period", "from", "to"], values=["average_bp", "p"], sort=False).round(2).to_string())
    save(pd.DataFrame({"day": days, "index": z[days].to_numpy()}), factor, "shock_days")


# Trading rules

LEGS = 2  # markets bought and sold in the exposure book
HOLD, JUMP = 5, 1.0
RULES = {"P": "Hold what gains when tension rises, against what loses", "T": "The same, turned round when tension fell last week",
         "O": "Oil for a week after a one-day jump or drop in the index"}


def exposures(z: pd.Series) -> pd.DataFrame:
    """Each Kalshi market's slope on the index, per unit of its own volatility, from the past 250 sessions."""
    legs = {t: news_markets._leg(leg) for t, leg in news_markets.TRADED.items()}
    c, move = news_markets.controls()[news_tests.CONTROLS], news_tests.change(z)
    vol = pd.DataFrame(legs).rolling(trend.VOL_DAYS).std()
    out = pd.DataFrame({t: news_tests.rolling_effect(r, move, c, every=1) for t, r in legs.items()})
    return out / vol.reindex(out.index)


def sizes() -> pd.DataFrame:
    legs = pd.DataFrame({t: news_markets._leg(leg) for t, leg in news_markets.TRADED.items()})
    return trend.RISK / (legs.rolling(trend.VOL_DAYS).std() * np.sqrt(252))


def targets(rule: str, z: pd.Series, legs: int = LEGS) -> pd.DataFrame:
    """Account shares, stamped after the settlement and before the next open."""
    size = sizes()
    if rule == "O":
        move = news_tests.change(z)
        side = pd.Series(np.where(move >= JUMP, 1.0, np.where(move <= -JUMP, -1.0, np.nan)), z.index).ffill(limit=HOLD - 1).fillna(0.0)
        table = pd.DataFrame({t: side * size[t] / 2 for t in ("KXWTIFUTURE", "KXBRENTFUTURE")})
        turned = side.ne(side.shift(fill_value=0.0))
        table = table.reindex(side.index)[turned]
    else:
        slope = exposures(z)
        week = slope.index.to_period("W-FRI")
        slope = slope[np.r_[week[1:] != week[:-1], False]].dropna()
        rank = slope.rank(axis=1)
        side = (rank > rank.shape[1] - legs).astype(float) - (rank <= legs).astype(float)
        if rule == "T":
            side = side.mul(np.sign(z.diff(HOLD)).reindex(side.index).fillna(0.0), axis=0)
        table = side * size.reindex(side.index) / (2 * legs)
    table = table.dropna(how="any")
    table.index = table.index.tz_localize("UTC") + pd.Timedelta(hours=23)
    return table


def simulate(table: pd.DataFrame, stage: str, cost: float = 1.0) -> Result:
    last = STAGE_END[stage].tz_localize(None) - pd.Timedelta(days=2) if stage != "final" else None
    first = table.index[0].tz_localize(None).normalize()
    markets = {t: news_markets.market(t, first, last) for t in table}
    return run(markets, table[table.index < STAGE_END[stage]], Config(cost_multiplier=cost))


def trade(factor: Factor, stage: str, rules: list[str]) -> None:
    z, rows, years = level(factor), [], []
    start = None if stage == "build" else CHECK_FROM
    for rule in rules:
        table = targets(rule, z)
        result = simulate(table, stage)
        s, p = summary(part(result.equity, start)), result.parts()
        r = daily_returns(part(result.equity, start))
        low, high = weekly_range(pd.DataFrame({"when": r.index, "r": r.to_numpy()}), "when", "r")
        costs = p["fees"] + p["spread"]
        row = {"rule": rule, "stage": stage, "net": s["total_return"], "net_a_year": s["return_a_year"], "sharpe": s["sharpe"],
               "sharpe_low95": s["sharpe_low95"], "sharpe_high95": s["sharpe_high95"], "mean_low95": 365.25 * low, "mean_high95": 365.25 * high,
               "worst_fall": s["worst_fall"], "gain_before_costs": p["price_moves"], "costs": costs, "gain_over_costs": p["price_moves"] / costs,
               "net_1.5x": summary(part(simulate(table, stage, 1.5).equity, start))["total_return"],
               "without_best_month": without_best_month(part(result.equity, start))}
        if stage == "final":
            row["net_2026"] = summary(part(result.equity, FINAL_FROM))["total_return"]
        if rule != "O":
            row |= {f"net_{n}_legs": summary(part(simulate(targets(rule, z, n), stage).equity, start))["total_return"] for n in (1, 3)}
        rows.append(row)
        years += [{"rule": rule, "year": str(k), "net": v} for k, v in by_period(result.equity, "Y").items()]
    save(pd.DataFrame(rows), factor, f"trade_{stage}")
    save(pd.DataFrame(years).pivot(index="rule", columns="year", values="net").reset_index(), factor, f"trade_{stage}_years")


def report(factor: Factor, stages: dict[str, str]) -> None:
    from perps import news_charts

    news_charts.draw(factor)
    built = news_index.index(factor, news_markets.sessions())
    built["index"] = built[f"z_{CHOSEN[factor.name]}"]
    save(built.rename_axis("day").reset_index(), factor, "index", show=False)
    z, sheet = level(factor), []
    for rule, stage in stages.items():
        table = targets(rule, z)
        sheet.append(tearsheet.Reading(RULES[rule], simulate(table, stage), start=None if stage == "build" else CHECK_FROM,
                                       lines={"Before costs": simulate(table, stage, 1e-9).equity}))
    print(tearsheet.markdown(tearsheet.save(f"study_news_{factor.name}", f"{factor.title} index, trading rules: cumulative P&L, "
                                            "share of starting account", sheet, main="Net of all costs")))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["quality", "audit", "links", "robust", "periods", "shocks", "trade", "report"])
    parser.add_argument("factor", choices=list(FACTORS))
    parser.add_argument("stage", nargs="?", choices=list(STAGE_END), default="build")
    parser.add_argument("--rules", nargs="+", choices=list(RULES), default=list(RULES), help="rules still alive")
    parser.add_argument("--reached", nargs="+", default=[f"{r}=build" for r in RULES], help="for report: last stage opened, as P=check")
    args = parser.parse_args()
    factor = FACTORS[args.factor]
    if args.what == "trade":
        trade(factor, args.stage, args.rules)
    elif args.what == "report":
        report(factor, dict(r.split("=") for r in args.reached))
    else:
        {"quality": quality, "audit": audit, "links": links, "robust": robust, "shocks": shock_study, "periods": periods}[args.what](factor)


if __name__ == "__main__":
    main()
