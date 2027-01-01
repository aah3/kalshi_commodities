import pandas as pd
import pytest

from perps import metals_momentum as mm, strategy_curve_momentum as old, strategy_supply_gap as gap
from tests.test_perps_curve_momentum import market


def book(edge=0.0, start=50):
    return {m: market(start + i, edge) for i, m in enumerate(mm.CYCLES)}


PLAIN = dict.fromkeys(mm.CYCLES, (0.01, 1000))


def test_four_against_four_and_two_times_the_account():
    wanted = mm.targets(mm.load(book()))
    assert (wanted > 0).sum(axis=1).eq(4).all() and (wanted < 0).sum(axis=1).eq(4).all()
    assert wanted.abs().sum(axis=1).round(9).eq(2).all()


def test_same_book_as_the_old_rule_would_pick(monkeypatch):
    monkeypatch.setattr(old.cm, "FEWEST", 8)
    data = mm.load(book())
    pd.testing.assert_frame_equal(mm.targets(data), old.targets(data, "curve", "A"), check_like=True)


def test_planted_edge_is_found_and_noise_is_not():
    data = mm.load(book(edge=0.003))
    assert gap.sharpe_range(mm.simulate(data, mm.targets(data), 0.0, PLAIN).equity, 2.5)[1] > 0
    noise = mm.load(book(start=1000))
    low, high = gap.sharpe_range(mm.simulate(noise, mm.targets(noise), 0.0, PLAIN).equity, 2.5)[1:]
    assert low < 0 < high


def test_last_day_is_the_day_before_the_next_contract_leads():
    span = lambda a, b, s: {"d0": a, "d1": b, "s": s}
    front = {f"{m}.c.0": [] for m in mm.CYCLES}
    front["GC.c.0"] = [span("2013-12-28", "2014-02-27", "7"), span("2014-02-27", "2014-04-29", "8")]
    names = {"front": front, "all_ids": {"GCG4": [span("2012-03-01", "2014-02-27", "7")], "GCJ4": [span("2012-05-01", "2014-04-29", "8")]}}
    got = mm.last_days(names)
    assert got["GC", pd.Period("2014-02", "M")] == pd.Timestamp("2014-02-26")
    assert got["GC", pd.Period("2014-04", "M")] == pd.Timestamp("2014-04-28")
