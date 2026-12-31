"""One call sold, two bought, on made-up prices. No network."""

import pandas as pd
import pytest

from perps import strategy_call_backspread as cb

DAYS = pd.date_range("2020-01-03", periods=7, freq="7D")


def leg(strike, marks, how_paid=None):
    return {"strike": strike, "spot": 100.0, "marks": marks, "closed": marks[-1][0], "paid": marks[-1][1]}


def test_worst_at_the_higher_strike_and_two_for_one_above():
    ends = {}
    for end in (90, 105, 120):
        marks = lambda k: [(DAYS[1], max(end - k, 0.0))]  # noqa: B023, E731
        ends[end] = cb.combine(leg(100.0, marks(100)), leg(105.0, marks(105)), [DAYS[1]], {})["value"][0]
    assert ends == {90: 0.0, 105: -5.0, 120: 10.0}


def test_a_leg_exercised_early_keeps_its_result():
    short, long = leg(100.0, [(DAYS[1], 4.0)]), leg(105.0, [(DAYS[1], 1.0), (DAYS[2], 3.0)])
    out = cb.combine(short, long, [DAYS[1], DAYS[2]], {(DAYS[1], 105.0): 0.05})
    assert out["value"] == [2 * 1.0 - 4.0, 2 * 3.0 - 4.0]
    assert out["close"][0] == pytest.approx(0.02 + 2 * (0.05 + 0.0068))


def book_of(days):
    return {d: {"day": d, "mid": 0.5, "open": 0.1, "spot": 100.0, "dates": list(DAYS[i + 1:i + 5]), "value": [1.0, 2.0, -1.0, -3.0], "close": [0.2] * 4} for i, d in enumerate(days)}


def test_hold_and_half_way():
    spot = pd.Series(100.0, DAYS)
    held, a = cb.path(book_of(DAYS[:2]), DAYS, spot, 0, None, None, True)
    half, b = cb.path(book_of(DAYS[:3]), DAYS, spot, 0, 2, None, True)
    assert held.sum() * 100 == pytest.approx(-3.0 - 0.5 - 0.1 - 0.2) and len(a) == 1
    assert half.sum() * 100 == pytest.approx(2 * (2.0 - 0.5 - 0.1 - 0.2)) and [x["day"] for x in b] == [DAYS[0], DAYS[2]]
    assert sum(x["result"] for x in b) == pytest.approx(half.sum() * 100)


def test_calm_only_waits():
    calm = dict.fromkeys(DAYS, False) | {DAYS[2]: True}
    _, taken = cb.path(book_of(DAYS[:3]), DAYS, pd.Series(100.0, DAYS), 0, 2, calm, False)
    assert [x["day"] for x in taken] == [DAYS[2]]
