"""Does the news score of Jung and Kim (2025) forecast WTI? Design: docs/perps/rules/study-sentiment-paper.md.

python -m perps.study_sentiment paper     trained on 2014-2016, judged on 2017-2019, as in the paper
python -m perps.study_sentiment later     the same recipe trained on 2014-2019, judged on 2020-2023
python -m perps.study_sentiment explain   after the fact: other ways to read the same articles
python -m perps.study_sentiment report    statistics and charts of what was already run
"""

from __future__ import annotations

import argparse
import json
from functools import cache

import numpy as np
import pandas as pd
import statsmodels.api as sm

from perps import carry, config, load, sestm, tearsheet
from perps.backtest import Config, Market, Result, bars_from_prices, run
from perps.stats import count_weeks, daily_returns, few_weeks_range, summary

NAME = "study_sentiment"
TABLES = config.REPORT_DIR / "tables"
NEWS = load.CLEAN / "oil_news"
TICKER = "KXWTIFUTURE"
# Name: training from, to, settings chosen on articles from, judged to.
WINDOWS = {"paper": ("2014-01-01", "2016-12-31", "2016-01-01", "2019-12-31"),
           "later": ("2014-01-01", "2019-12-31", "2018-07-01", "2023-12-31")}
SCORES = {"SESTM": "Learned from returns (SESTM)", "HIV": "Harvard dictionary", "LM": "Loughran-McDonald dictionary",
          "VADER": "VADER"}
CLAIMED_A_DAY, CLAIMED_WEEKLY_LINK = 0.008, 0.44
DAYS_LEFT = 5  # hold the first contract with at least this many trading days to go
CONTROLS = ["VIX", "Gold", "SP500", "NASDAQ", "Dollar", "Gas"]
ABOUT_CRUDE = r"\b(?:[Cc]rude|CRUDE|WTI)\b"  # leaves out share news that never mentions the oil price
DRAWS = 5000


# Prices

@cache
def days() -> pd.DataFrame:
    """A row per trading day D, every return inside one contract.

    same: settlement before D to settlement on D, the day the article is dated.
    next: settlement on D to settlement on the next trading day.
    after: first open after day D is over (8 PM New York, 7 in winter, Sunday evening for a Friday) to the same moment
    one trading day later. This is the first one that can be traded, whatever the hour of the article.
    morning: the same but from 9:30 AM the next trading day, on the fund USO, less Treasury bills.
    """
    folder = load.CLEAN / "databento"
    spans, last_day = carry.contract_calendar(json.loads((folder / "symbology.json").read_text()), "CL")
    settle = carry.by_contract(pd.read_parquet(folder / "settlements.parquet"), spans, "price").dropna(how="all")
    opens = carry.by_contract(pd.read_parquet(folder / "daily.parquet"), spans, "open").dropna(how="all")
    settle = settle["2013-06-01":"2024-02-28"]
    dates = settle.index
    held = []
    for i, day in enumerate(dates):
        far = dates[min(i + DAYS_LEFT, len(dates) - 1)]
        held.append(int(last_day[last_day >= far].index.min()))
    rows = []
    for i, day in enumerate(dates):
        old, now = held[i - 1] if i else held[i], held[i]
        row = {"day": day, "contract": now}
        if i:
            row["same"] = settle.at[day, old] / settle.at[dates[i - 1], old] - 1
        if i + 2 < len(dates):
            row["next"] = settle.at[dates[i + 1], now] / settle.at[day, now] - 1
            enter, leave = (opens.loc[(opens.index > a) & (opens.index <= b), now].dropna()
                            for a, b in ((day, dates[i + 1]), (dates[i + 1], dates[i + 2])))
            if len(enter) and len(leave):
                row["after"] = leave.iloc[0] / enter.iloc[0] - 1
        rows.append(row)
    table = pd.DataFrame(rows).set_index("day")
    fund = pd.read_parquet(load.CLEAN / "funds" / "USO.parquet").set_index("date")
    bill = pd.read_parquet(load.CLEAN / "funds" / "IRX.parquet").set_index("date")["close"] / 100
    start = fund["open"].reindex(dates)
    gap = pd.Series(dates, dates).diff().dt.days.shift(-2)
    interest = bill.reindex(dates).ffill() * gap / 365
    table["morning"] = start.shift(-2) / start.shift(-1) - 1 - interest
    return table


# News and scores

@cache
def articles() -> pd.DataFrame:
    """Articles dated on a trading day, with word counts. The paper also leaves out other days."""
    news = pd.read_parquet(NEWS / "news.parquet")
    news = news[news["date"].isin(days().index) & (news["date"] >= "2014-01-01")].reset_index(drop=True)
    news["text"] = news["title"] + ". " + news["article"]
    news = news[news["text"].str.contains(ABOUT_CRUDE)].reset_index(drop=True)
    news["bag"] = [sestm.words(t) for t in news["text"]]
    news["same"] = days()["same"].reindex(news["date"]).to_numpy()
    return news


def learned(window: str) -> tuple[pd.DataFrame, sestm.Model, dict]:
    """The score for every article, from a model that saw only the training years."""
    first, last, check, end = WINDOWS[window]
    news = articles()
    use = news["date"].between(first, last)
    training = news[use]
    model, chosen = sestm.train(list(training["bag"]), training["same"].to_numpy(), (training["date"] >= check).to_numpy())
    out = news[news["date"].between(first, end)].copy()
    out["SESTM"] = model.score(list(out["bag"]))
    out["trained_on"] = out["date"] <= last
    return out, model, {**chosen, "articles": int(use.sum())}


@cache
def dictionaries() -> pd.DataFrame:
    """Scores that need no training, by article. Centered later on their training-years average."""
    from concurrent.futures import ProcessPoolExecutor

    path = NEWS / "dictionary_scores.parquet"
    if not path.exists():
        text = list(articles()["text"])
        with ProcessPoolExecutor(4) as pool:
            rows = [r for part in pool.map(_dictionary, [text[i:i + 500] for i in range(0, len(text), 500)]) for r in part]
        pd.DataFrame(rows, columns=["HIV", "LM", "VADER"]).assign(url=articles()["url"]).to_parquet(path)
    return pd.read_parquet(path).set_index("url")


def _dictionary(texts: list[str]) -> list[tuple]:
    import pysentiment2
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

    hiv, lm, vader = pysentiment2.HIV4(), pysentiment2.LM(), SentimentIntensityAnalyzer()
    return [(hiv.get_score(hiv.tokenize(t))["Polarity"], lm.get_score(lm.tokenize(t))["Polarity"],
             vader.polarity_scores(t[:5000])["compound"]) for t in texts]


def daily_scores(window: str) -> tuple[pd.DataFrame, sestm.Model, dict]:
    """Average article score each day. 0.5 is neutral for SESTM; the others are shifted so zero is their
    training-years average, which is kinder to them than the paper's use of the raw sign."""
    scored, model, chosen = learned(window)
    scored = scored.join(dictionaries(), on="url")
    table = scored.groupby("date").agg(**{s: (s, "mean") for s in SCORES}, articles=("url", "size"),
                                       trained_on=("trained_on", "first"))
    table["SESTM"] -= 0.5
    for s in ("HIV", "LM", "VADER"):
        table[s] -= table.loc[table["trained_on"], s].mean()
    return table.join(days()), model, chosen


# Ranges

def draw_weeks(index: pd.DatetimeIndex, columns: np.ndarray, measure, seed: int = 0) -> tuple[float, float, float]:
    """A measure of column sums, with its 95% range from drawing whole weeks."""
    sums = pd.DataFrame(columns).groupby(np.asarray(index.to_period("W"))).sum().to_numpy()
    picks = np.random.default_rng(seed).integers(0, len(sums), (DRAWS, len(sums)))
    point = float(measure(columns.sum(0)))
    return point, *few_weeks_range(measure(sums[picks].sum(1).T), point, count_weeks(index))


def link(score: pd.Series, outcome: pd.Series) -> tuple[float, float, float]:
    """Correlation with its range."""
    both = pd.concat([score, outcome], axis=1).dropna()
    x, y = both.to_numpy().T

    def correlation(s):
        n, a, b, aa, bb, ab = s
        return (ab / n - a * b / n**2) / np.sqrt((aa / n - (a / n)**2) * (bb / n - (b / n)**2))

    return draw_weeks(both.index, np.column_stack([np.ones_like(x), x, y, x * x, y * y, x * y]), correlation)


def rule(table: pd.DataFrame, score: str, outcome: str) -> dict:
    """The paper's trade: long above neutral, short below, one day. Before costs."""
    side = np.sign(table[score])
    made = (side * table[outcome])[side != 0].dropna()
    mean, low, high = draw_weeks(made.index, np.column_stack([made, np.ones(len(made))]), lambda s: s[0] / s[1])
    return {"days": len(made), "mean_bp": 1e4 * mean, "low95_bp": 1e4 * low, "high95_bp": 1e4 * high,
            "t": mean / (made.std() / np.sqrt(len(made))), "days_right": (made > 0).mean()}


# The tradable test with Kalshi's costs

def backtest(table: pd.DataFrame, score: str, outcome: str = "after", cost: float = 1.0) -> Result:
    """The whole account long or short from the first open after the article's day. Flat on days without news.

    Each row's candle runs from one entry to the next; an unchanged side trades nothing and pays nothing.
    """
    every = days()[table.index[0]:table.index[-1]]
    moves = every[outcome].fillna(0.0)
    close = (1 + moves).cumprod()
    start = pd.DatetimeIndex(every.index).tz_localize("UTC") + pd.Timedelta(days=1)
    opened = close.shift(1).fillna(1.0)
    bars = pd.DataFrame({"start": start, "end": start + pd.Timedelta(hours=23), "open": opened.to_numpy(),
                         "close": close.to_numpy()})
    bars["low"], bars["high"] = bars[["open", "close"]].min(axis=1), bars[["open", "close"]].max(axis=1)
    side = np.sign(table[score]).reindex(every.index).fillna(0.0)
    side = side.where(every[outcome].notna(), 0.0)
    side.index = start
    targets = side[side.ne(side.shift(fill_value=0.0))].to_frame(TICKER)
    market = Market(bars_from_prices(bars, load.assumed_spread_bp(TICKER)), config.TAKER_FEE_BP["energy"],
                    load.maintenance(TICKER))
    return run({TICKER: market}, targets, Config(cost_multiplier=cost))


def money(table: pd.DataFrame, score: str, outcome: str) -> dict:
    result = backtest(table, score, outcome)
    s, p = summary(result.equity), result.parts()
    r = daily_returns(result.equity)
    _, low, high = draw_weeks(r.index.tz_localize(None), np.column_stack([r, np.ones(len(r))]), lambda v: v[0] / v[1])
    return {"net_return": s["total_return"], "net_a_year": s["return_a_year"], "yearly_mean_low95": 365.25 * low,
            "yearly_mean_high95": 365.25 * high, "sharpe": s["sharpe"], "sharpe_low95": s["sharpe_low95"],
            "sharpe_high95": s["sharpe_high95"], "worst_fall": s["worst_fall"], "costs": p["fees"] + p["spread"],
            "gain_before_costs": p["price_moves"], "net_return_1.5x": summary(backtest(table, score, outcome, 1.5).equity)["total_return"]}


# Weekly tables, as in the paper

def weekly(table: pd.DataFrame) -> pd.DataFrame:
    """Weeks run from one CFTC count (Tuesday) to the next, so scores, returns and positions cover the same days."""
    held = pd.read_parquet(NEWS / "positions.parquet").set_index("date")
    held = held[(held.index >= table.index[0]) & (held.index <= table.index[-1])]
    before = held["open_interest"].shift(1)
    out = pd.DataFrame({"commercial": (held["commercial_long"] - held["commercial_short"]).diff() / before,
                        "other": (held["other_long"] - held["other_short"]).diff() / before})

    def week(index):
        return held.index[np.minimum(held.index.searchsorted(index), len(held) - 1)]

    inside = table[table.index <= held.index[-1]]
    out = out.join(inside.groupby(week(inside.index))[list(SCORES)].mean())
    every = days()["same"][table.index[0]:held.index[-1]]
    out["WTI"] = (1 + every).groupby(week(every.index)).prod() - 1
    prices = pd.read_parquet(NEWS / "markets.parquet").ffill().reindex(held.index, method="ffill")
    out = out.join(prices.pct_change())
    out["next_WTI"], out["next_commercial"], out["next_other"] = (out[c].shift(-1) for c in ("WTI", "commercial", "other"))
    return out.iloc[1:]


def regress(frame: pd.DataFrame, outcome: str, score: str, others: list[str], label: str) -> dict:
    """Least squares with a level for each month, as in the paper. ``t_plain`` is the paper's kind of t."""
    use = frame[[outcome, score, *others]].dropna()
    use = use.assign(**{score: use[score] / use[score].std()})
    x = pd.get_dummies(use.index.to_period("M").astype(str), dtype=float).set_index(use.index)
    x = pd.concat([use[[score, *others]], x], axis=1)
    plain = sm.OLS(use[outcome], x).fit()
    robust = plain.get_robustcov_results("HAC", maxlags=4, use_correction=True)
    return {"question": label, "score": score, "weeks": len(use), "effect_of_one_sd": plain.params[score],
            "t_plain": plain.tvalues[score], "t": robust.tvalues[0], "p": robust.pvalues[0], "adjusted_r2": plain.rsquared_adj}


def regressions(week: pd.DataFrame) -> pd.DataFrame:
    asset = ["US10", "US30", *CONTROLS, "PXE"]
    rows = []
    for s in SCORES:
        rows += [regress(week, "WTI", s, [], "Same week's return"),
                 regress(week, "WTI", s, asset, "Same week's return, with other markets"),
                 regress(week, "next_WTI", s, [], "Next week's return"),
                 regress(week, "commercial", s, CONTROLS, "Commercial traders, same week"),
                 regress(week, "other", s, CONTROLS, "Non-commercial traders, same week")]
    rows += [regress(week, "commercial", "SESTM", [*CONTROLS, "WTI"], "Commercial, same week, oil's return known"),
             regress(week, "other", "SESTM", [*CONTROLS, "WTI"], "Non-commercial, same week, oil's return known"),
             regress(week, "next_commercial", "SESTM", [*CONTROLS, "WTI"], "Commercial, next week, oil's return known"),
             regress(week, "next_other", "SESTM", [*CONTROLS, "WTI"], "Non-commercial, next week, oil's return known")]
    return pd.DataFrame(rows)


def machine_learning(week: pd.DataFrame, splits: int = 100) -> pd.DataFrame:
    """The paper's Table 9: R-squared on 30% of the weeks picked at random, with and without the score.

    Averaged over many random picks, since one pick of about 45 weeks is mostly luck. Then the same for the next week.
    """
    from lightgbm import LGBMRegressor
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression

    base = ["US10", "US30", "VIX", "SP500", "NASDAQ", "Dollar", "Gas", "PXE", "HIV", "LM", "VADER"]
    models = {"Linear regression": LinearRegression, "Random forest": lambda: RandomForestRegressor(200, n_jobs=4, random_state=0),
              "LightGBM": lambda: LGBMRegressor(n_estimators=100, learning_rate=0.05, min_child_samples=10, n_jobs=4, verbose=-1)}
    rows = []
    for outcome in ("WTI", "next_WTI"):
        use = week[[outcome, *base, "SESTM"]].dropna()
        for name, build in models.items():
            for features, label in ((base, "without"), ([*base, "SESTM"], "with")):
                got = []
                for seed in range(splits):
                    order = np.random.default_rng(seed).permutation(len(use))
                    cut = int(0.7 * len(use))
                    train, test = use.iloc[order[:cut]], use.iloc[order[cut:]]
                    guess = build().fit(train[features].to_numpy(), train[outcome]).predict(test[features].to_numpy())
                    got.append(1 - ((test[outcome] - guess)**2).sum() / ((test[outcome] - train[outcome].mean())**2).sum())
                rows.append({"outcome": outcome, "model": name, "score": label, "r2": np.mean(got), "r2_sd": np.std(got)})
    return pd.DataFrame(rows)


def leads_and_lags(table: pd.DataFrame, score: str = "SESTM", reach: int = 5) -> pd.DataFrame:
    """Link of day D's score with the return of day D + k. Negative k is the past."""
    moves = days()["same"]
    rows = []
    for k in range(-reach, reach + 1):
        point, low, high = link(table[score], moves.shift(-k).reindex(table.index))
        rows.append({"score": score, "days_after_news": k, "correlation": point, "low95": low, "high95": high})
    return pd.DataFrame(rows)


# Running

def go(window: str) -> None:
    table, model, chosen = daily_scores(window)
    seen, new = table[table["trained_on"]], table[~table["trained_on"]]
    rows = []
    for s in SCORES:
        for outcome in ("same", "next", "after", "morning"):
            rows.append({"score": s, "judged": "new years", "return": outcome, **rule(new, s, outcome)})
    for outcome in ("same", "after"):
        rows.append({"score": "SESTM", "judged": "training years", "return": outcome, **rule(seen, "SESTM", outcome)})
    rows = pd.DataFrame(rows)
    cash = pd.DataFrame([{"score": s, "return": o, **money(new, s, o)} for s in SCORES for o in ("after", "morning")])
    week = weekly(new)
    tables = {"rule": rows, "money": cash, "weekly": regressions(week), "lags": leads_and_lags(new), "ml": machine_learning(week)}
    weight = pd.DataFrame({"word": model.kept, "tone": (model.positive - model.negative) / (model.positive + model.negative),
                           "share_up": model.share_up}).sort_values("tone")
    tables["words"] = weight
    point, low, high = link(week["SESTM"], week["WTI"])
    facts = {"window": window, **chosen, "new_articles": int(new["articles"].sum()), "new_days": len(new),
             "neutral_days": int((new["SESTM"] == 0).sum()), "weeks": len(week), "weekly_link": point,
             "weekly_link_low95": low, "weekly_link_high95": high}
    tables["facts"] = pd.DataFrame([facts])
    for name, t in tables.items():
        t.round(5).to_csv(TABLES / f"{NAME}_{window}_{name}.csv", index=False)
        print(f"\n{name}\n{t.round(4).to_string()}")


# After the fact, to understand a failed control. Nothing here can pass or fail anything.

UP = (r"\b(?:ris(?:e|es|ing)|rose|jump(?:s|ed)?|gain(?:s|ed)?|surg(?:e|es|ed|ing)|"
      r"climb(?:s|ed)?|rall(?:y|ies|ied)|higher|soar(?:s|ed|ing)?|rebound(?:s|ed)?|recover(?:s|ed)?)\b")
DOWN = (r"\b(?:fall(?:s|ing)?|fell|drop(?:s|ped)?|slump(?:s|ed)?|slid(?:e|es)?|lower|"
        r"sink(?:s|ing)?|plung(?:e|es|ed|ing)|declin(?:e|es|ed|ing)|tumbl(?:e|es|ed)|weak(?:er|ens)?)\b")


def explain() -> None:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression

    rows, news = [], articles()

    def judge(name, frame, value):
        table = frame.assign(value=value).groupby("date").agg(value=("value", "mean")).join(days())
        for outcome in ("same", "next", "after", "morning"):
            rows.append({"signal": name, "return": outcome, **rule(table, "value", outcome)})

    for window, (first, last, _, end) in WINDOWS.items():
        old, new = news[news["date"].between(first, last)], news[(news["date"] > last) & (news["date"] <= end)]
        words = TfidfVectorizer(min_df=5, ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
        model = LogisticRegression(max_iter=2000).fit(words.fit_transform(old["text"]), old["same"] > 0)
        judge(f"logistic regression, {window}", new, model.predict_proba(words.transform(new["text"]))[:, 1] - (old["same"] > 0).mean())
        up, down = (new["title"].str.contains(w, case=False).astype(int) for w in (UP, DOWN))
        judge(f"headline says up or down, {window}", new, up - down)
    table = pd.DataFrame(rows)
    moves = days()["same"]["2016-04-27":"2019-12-31"]
    limit = pd.DataFrame([{"days": len(moves), "average_move_bp": 1e4 * moves.abs().mean(), "claimed_bp": 1e4 * CLAIMED_A_DAY,
                           "claimed_share_of_perfect_foresight": CLAIMED_A_DAY / moves.abs().mean()}])
    for name, t in (("explain", table), ("limit", limit)):
        t.round(4).to_csv(TABLES / f"{NAME}_{name}.csv", index=False)
        print(t.round(3).to_string())


def report() -> None:
    from perps import sentiment_charts

    sentiment_charts.draw()
    sheet = []
    for window, title in (("paper", "The paper's years, 2017 to 2019"), ("later", "Later years, 2020 to 2023")):
        table, _, _ = daily_scores(window)
        new = table[~table["trained_on"]]
        sheet.append(tearsheet.Reading(title, backtest(new, "SESTM"), lines={
            "Before costs": backtest(new, "SESTM", cost=1e-9).equity}))
    print(tearsheet.markdown(tearsheet.save("study_sentiment", "News score traded after the article's day: cumulative P&L, "
                                            "share of starting account", sheet, main="Net of all costs")))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=[*WINDOWS, "explain", "report"])
    what = parser.parse_args().what
    {"report": report, "explain": explain}.get(what, lambda: go(what))()


if __name__ == "__main__":
    main()
