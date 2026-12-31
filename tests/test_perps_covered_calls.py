"""Covered calls on made-up quotes. No network."""

import pandas as pd
import pytest

from perps import strategy_covered_calls as cc

DAYS = pd.date_range("2020-01-03", periods=6, freq="7D")


def call(day, marks, mid=2.0, bid=1.9):
    return {"day": DAYS[day], "mid": mid, "bid": bid, "end": marks[-1][0], "marks": marks}


def test_premium_less_payout_and_costs():
    book = {DAYS[0]: call(0, [(DAYS[1], 1.0), (DAYS[2], 5.0)])}
    spot = pd.Series(100.0, DAYS)
    free, taken = cc.path(book, DAYS, spot, 0, "mid")
    paid, _ = cc.path(book, DAYS, spot, 0, "bid")
    assert free.tolist() == pytest.approx([0.01, -0.04, 0, 0, 0]) and len(taken) == 1
    assert paid.sum() == pytest.approx((1.9 - 0.0068 - 5.0 - 0.02) / 100)


def test_one_contract_at_a_time():
    book = {d: call(i, [(DAYS[i + 1], 1.0), (DAYS[i + 2], 0.0)]) for i, d in enumerate(DAYS[:4])}
    spot = pd.Series(100.0, DAYS)
    assert [x["day"] for x in cc.path(book, DAYS, spot, 0, "mid")[1]] == [DAYS[0], DAYS[2]]
    assert [x["day"] for x in cc.path(book, DAYS, spot, 1, "mid")[1]] == [DAYS[1], DAYS[3]]


def test_early_exercise_only_when_the_dividend_is_worth_it():
    index = pd.bdate_range("2020-03-13", "2020-03-20")
    px = pd.DataFrame({"open": 109.0, "close": 110.0, "dividend": 0.0, "bill": 0.0}, index=index)
    px.loc["2020-03-20", "dividend"] = 1.0
    hit = cc.exercised(px, 100.0, index[0], index[-1], index[-1], 0.2)
    assert hit == (index[-1], pytest.approx(109 + 1 - 100))
    assert cc.exercised(px, 109.9, index[0], index[-1], index[-1], 0.9) is None  # the put is worth more than the dividend
    assert cc.exercised(px, 111.0, index[0], index[-1], index[-1], 0.2) is None  # out of the money
    assert cc.exercised(px, 100.0, index[0], index[-2], index[-1], 0.2) is None  # not yet


def test_expiry_ends_on_a_weekly_date():
    listed = [pd.Timestamp("2020-01-29"), pd.Timestamp("2020-01-31"), pd.Timestamp("2020-02-01")]
    assert cc.expiry_for(DAYS[0], listed, DAYS, 4) == (DAYS[4], DAYS[4])
    assert cc.expiry_for(DAYS[0], listed[:1], DAYS, 4) is None
    assert cc.expiry_for(DAYS[0], listed[2:], DAYS, 4) == (listed[2], DAYS[4])
