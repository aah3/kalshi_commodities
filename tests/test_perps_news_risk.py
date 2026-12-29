import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from perps import headlines, news_index, news_tests
from perps.news_factors import FACTORS, Factor

DAYS = pd.bdate_range("2015-03-02", "2019-12-31")


def test_headline_from_address():
    assert headlines.headline("https://a.com/world/2019/09/14/drones-hit-saudi-oil-plant-930951.html") == "drones hit saudi oil plant"
    assert headlines.headline("https://a.com/news/article_b864853e-9c7d.html") == ""
    assert headlines.headline("https://a.com/x/oil-falls") == ""  # too short to be a headline


def test_reading_a_file_counts_everything_and_keeps_only_the_net():
    line = "\t".join(["id", "20200101000000", "1", "a.com", "http://a.com/{}", "", "<PAGE_TITLE>Oil &amp; war</PAGE_TITLE>"])
    text = "\n".join([line.format("oil-tanker-attacked-near-hormuz"), line.format("ten-tips-for-better-sleep"), line.format("x1"), "bad line"])
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as z:
        z.writestr("f.csv", text)
    rows, listed, usable = headlines.read(body.getvalue())
    assert rows == [("a.com", "oil tanker attacked near hormuz", "Oil & war")]
    assert (listed, usable) == (3, 2)


def test_news_goes_to_the_next_settlement():
    seen = pd.Series(pd.to_datetime(["2019-09-13 18:00", "2019-09-13 18:01", "2019-09-14 12:00", "2019-09-16 06:00", "2019-01-11 19:00",
                                     "2019-01-11 19:01", "2019-07-03 23:00", "2020-02-01 12:00"], utc=True))
    days = DAYS[DAYS != "2019-07-04"]
    got = news_index.session(seen, days)
    # 2 PM New York is 18:00 UTC in summer and 19:00 in winter. Friday evening and Saturday belong to Monday.
    assert [f"{d:%m-%d}" for d in got[:7]] == ["09-13", "09-16", "09-16", "09-16", "01-11", "01-14", "07-05"]
    assert pd.isna(got[7])  # after the last known session


def made_up(seed=0, days=DAYS):
    rng = np.random.default_rng(seed)
    rows = [pd.DataFrame({"session": d, "headline": [f"{i}-{k}" for k in range(n)], "score": rng.normal(0.3, 0.1, n)})
            for i, (d, n) in enumerate(zip(days, rng.integers(5, 60, len(days)), strict=True))]
    cover = pd.DataFrame({"files": 1.0, "pages": rng.integers(9000, 11000, len(days))}, index=days)
    return pd.concat(rows, ignore_index=True), cover


def test_daily_statistics():
    table, cover = made_up()
    cover.iloc[100, 0] = 0.2
    twice = pd.concat([table, table[table["session"] == DAYS[10]]])
    out = news_index.daily(twice, cover, "score", 0.35)
    day = table.loc[table["session"] == DAYS[10], "score"]
    # Before there is a usual level nothing is pulled; repeats of one wording count once.
    assert out.loc[DAYS[10], "mean"] == pytest.approx(day.mean())
    assert out.loc[DAYS[10], "skew"] == pytest.approx(day.skew())
    assert out.loc[DAYS[10], "count"] == len(day)
    # Attention counts every site that ran the story.
    assert out.loc[DAYS[10], "attention"] == pytest.approx(2e4 * (day - 0.35).clip(lower=0).sum() / cover["pages"].iloc[10])
    assert out.loc[DAYS[100], "missing"] and np.isnan(out.loc[DAYS[100], "mean"])
    # A day with few headlines is flagged and pulled toward the usual.
    few = out.index[(out["count"] < 10) & (out.index > DAYS[200])][0]
    raw, usual = table.loc[table["session"] == few, "score"].mean(), out["mean"].shift(1).rolling(120, min_periods=60).mean()[few]
    assert out.loc[few, "few"] and abs(out.loc[few, "mean"] - usual) < abs(raw - usual)


@pytest.mark.parametrize("ewma", [False, True])
def test_index_never_looks_ahead(ewma):
    table, cover = made_up()
    full = news_index.candidates(news_index.daily(table, cover, "score", 0.35), ewma=ewma)
    for n in (600, 900, 1200):
        early = news_index.candidates(news_index.daily(table[table["session"] <= DAYS[n - 1]], cover.iloc[:n], "score", 0.35), ewma=ewma)
        pd.testing.assert_frame_equal(early, full.iloc[:n])


def test_standard_uses_only_earlier_days():
    s = pd.Series(np.random.default_rng(0).normal(size=300))
    assert news_index.standard(s)[200] == pytest.approx((s[200] - s[80:200].mean()) / s[80:200].std())
    s[200] = 1e6
    assert news_index.standard(s)[200] == news_index.CLIP


def test_index_ignores_total_news():
    table, cover = made_up()
    more = cover.assign(pages=cover["pages"] * 3)
    all_thrice = pd.concat([table] * 3)
    a, b = (news_index.daily(t, c, "score", 0.35)["attention"] for t, c in ((table, cover), (all_thrice, more)))
    pd.testing.assert_series_equal(a, b)


def planted(beta_same=30.0, beta_next=0.0, n=1500, seed=1):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2016-01-04", periods=n)
    level = pd.Series(rng.normal(size=n).cumsum(), days)
    others = pd.DataFrame(rng.normal(0, 0.01, (n, 4)), days, columns=news_tests.CONTROLS)
    move = level.diff()
    y = 1e-4 * (beta_same * move + beta_next * move.shift(1)) + 0.5 * others["shares"] + pd.Series(rng.normal(0, 0.01, n), days)
    return y, level, others


def test_planted_links_are_found_at_the_right_lag():
    y, level, others = planted(150.0, 80.0)
    r = y.to_frame("oil")
    got = news_tests.links(r, level, others, "build", frequencies=("daily",)).set_index("lag")
    assert got.loc[0, "low95_bp"] < 150 < got.loc[0, "high95_bp"]
    assert got.loc[1, "low95_bp"] < 80 < got.loc[1, "high95_bp"]
    assert abs(got.loc[2, "t"]) < 3 and abs(got.loc[3, "t"]) < 3
    slope = news_tests.rolling_effect(y, level.diff(), others)
    assert slope.mean() == pytest.approx(150e-4, rel=0.1)
    assert news_tests.forecast_skill(news_tests.forecasts(y, level.diff()))["clark_west_t"] > 1.64


def test_no_link_gives_chance_results_and_correction_removes_them():
    rng = np.random.default_rng(3)
    _, level, others = planted()
    r = pd.DataFrame(rng.normal(0, 0.01, (len(level), 30)), level.index, columns=[f"m{k}" for k in range(30)])
    got = news_tests.correct(news_tests.links(r, level, others, "build", frequencies=("daily",)))
    assert 0.01 < (got["p"] < 0.05).mean() < 0.12
    assert got["kept"].sum() <= 1
    assert news_tests.tally(got)["tests"].sum() == 120


def test_forecast_uses_only_the_past():
    y, level, _ = planted(0, 100)
    full = news_tests.forecasts(y, level.diff())
    early = news_tests.forecasts(y.iloc[:900], level.diff().iloc[:900])
    pd.testing.assert_frame_equal(early, full.loc[:early.index[-1]])


def test_rolling_effect_uses_only_the_past():
    y, level, others = planted()
    full = news_tests.rolling_effect(y, level.diff(), others, every=1)
    early = news_tests.rolling_effect(y.iloc[:700], level.diff().iloc[:700], others.iloc[:700], every=1)
    pd.testing.assert_series_equal(early, full.loc[:early.index[-1]])


def test_shocks_need_a_quiet_spell():
    level = pd.Series(0.0, pd.bdate_range("2020-01-01", periods=100))
    level.iloc[[30, 35, 80]] = 3.0
    assert list(news_tests.shocks(level)) == list(level.index[[30, 80]])


def test_weeks_with_too_many_missing_days_are_missing():
    daily = pd.DataFrame({"x": 1.0}, pd.bdate_range("2020-01-06", periods=10))
    daily.iloc[5:8] = np.nan
    assert news_tests.by_frequency(daily, "weekly")["x"].tolist()[0] == 5
    assert np.isnan(news_tests.by_frequency(daily, "weekly")["x"].iloc[1])


def test_factor_families():
    parts = {"title": "t", "about": ("x",), "premises": ("p",), "rewordings": (), "easing": ("e",)}
    with pytest.raises(ValueError, match="direction"):
        Factor("a", family="demand", **parts)
    with pytest.raises(ValueError, match="direction"):
        Factor("a", family="supply", bullish=1, **parts)
    f = FACTORS["mideast_war_escalation"]
    text = pd.Series(["houthi missile hits tanker in red sea", "gulf of mexico oil rigs shut", "qatar world cup final tickets"])
    assert news_index.matches(text, f).tolist() == [True, False, False]
