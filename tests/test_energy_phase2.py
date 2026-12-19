"""Phase 2 costed research tests. No network."""

from __future__ import annotations

from decimal import Decimal

from energy.research.backtest import bars_from_rows, run_sleeve
from energy.research.costs import CostModel
from energy.research.loaders import load_fixture_phase2_inputs
from energy.research.phase2 import run_phase2_study
from energy.research.sleeves import funding_target, momentum_target, spread_target
from energy.research.walkforward import walk_forward


def _trend_rows(start: str = "2026-01-05") -> list[dict]:
    # 30 weekday-like sessions with a steady rise, including Fridays.
    dates = [
        "2026-01-05",
        "2026-01-06",
        "2026-01-07",
        "2026-01-08",
        "2026-01-09",
        "2026-01-12",
        "2026-01-13",
        "2026-01-14",
        "2026-01-15",
        "2026-01-16",
        "2026-01-20",
        "2026-01-21",
        "2026-01-22",
        "2026-01-23",
        "2026-01-26",
        "2026-01-27",
        "2026-01-28",
        "2026-01-29",
        "2026-01-30",
        "2026-02-02",
        "2026-02-03",
        "2026-02-04",
        "2026-02-05",
        "2026-02-06",
        "2026-02-09",
        "2026-02-10",
        "2026-02-11",
        "2026-02-12",
        "2026-02-13",
        "2026-02-16",
    ]
    return [{"date": date, "value": 70 + i * 0.4} for i, date in enumerate(dates)]


def test_trade_cost_uses_decimal_fee_and_spread():
    costs = CostModel()
    cost = costs.trade_cost(Decimal("10"), Decimal("80"))
    assert cost == Decimal("0.464000")


def test_friday_flatten_and_weekend_gap():
    bars = bars_from_rows(_trend_rows())
    held = run_sleeve("buy_and_hold", bars, friday_flatten=False)
    flat = run_sleeve("buy_and_hold", bars, friday_flatten=True)
    assert held.weekend_gaps
    assert flat.weekend_gaps == []
    friday = next(row for row in flat.daily if row["key"] == "2026-01-09")
    assert friday["position"] == "0"
    assert friday["reason"] == "friday_flatten"


def test_shock_momentum_requires_confirmation():
    closes = [Decimal(str(70 + i)) for i in range(21)]
    target, reason = momentum_target(closes, unit=Decimal("10"), shock=False)
    assert target == Decimal("0")
    assert reason == "quiet_flat"
    confirmed, confirmed_reason = momentum_target(
        closes, unit=Decimal("10"), shock=False, spread=Decimal("9")
    )
    assert confirmed == Decimal("10")
    assert confirmed_reason == "spread_confirmed_momentum"
    shock_closes = closes[:-1] + [closes[-1] - Decimal("4")]
    target, reason = momentum_target(shock_closes, unit=Decimal("10"), shock=True)
    assert target == Decimal("0")
    assert reason == "shock_confirmation_only"


def test_spread_halt_after_structural_break():
    brent = [Decimal("80")] * 21
    wti = [Decimal("75")] * 21
    target, reason, halt = spread_target(brent, wti, unit=Decimal("10"), halt_remaining=3)
    assert target == Decimal("0")
    assert reason == "structural_break_halt"
    bars = bars_from_rows(
        [{"date": row["date"], "value": 80 + (8 if i == 25 else 0)} for i, row in enumerate(_trend_rows() + [{"date": "2026-02-17", "value": 82}])],
        [{"date": row["date"], "value": 75} for row in _trend_rows()] + [{"date": "2026-02-17", "value": 75}],
    )
    # Use a dedicated break path: 21 quiet days then a $8 Brent jump.
    brent_rows = [{"date": f"2026-03-{day:02d}", "value": 80.0} for day in range(2, 23)]
    wti_rows = [{"date": f"2026-03-{day:02d}", "value": 76.0} for day in range(2, 23)]
    brent_rows.append({"date": "2026-03-23", "value": 88.0})
    wti_rows.append({"date": "2026-03-23", "value": 76.0})
    result = run_sleeve("brent_wti_spread", bars_from_rows(brent_rows, wti_rows), friday_flatten=False)
    last = result.daily[-1]
    assert last["reason"] == "structural_break_halt"
    assert last["position"] == "0"


def test_funding_requires_cost_multiple():
    costs = CostModel()
    target, reason = funding_target(Decimal("0.0002"), Decimal("80"), unit=Decimal("10"), costs=costs)
    assert target == Decimal("0")
    assert reason == "funding_below_cost_multiple"
    target, reason = funding_target(Decimal("0.0100"), Decimal("80"), unit=Decimal("10"), costs=costs)
    assert target == Decimal("-10")
    assert reason == "funding_short_receive"


def test_phase2_fixture_walk_forward_has_baselines():
    inputs = load_fixture_phase2_inputs()
    report = run_phase2_study(
        brent_rows=inputs["brent_rows"],
        wti_rows=inputs["wti_rows"],
        funding_rows=inputs.get("funding_rows") or [],
        hourly_brent_rows=inputs.get("hourly_brent_rows") or [],
    )
    assert Decimal(report["sleeves"]["flat"]["net_pnl"]) == Decimal("0")
    assert report["sleeves"]["brent_wti_spread"]["trades"] >= 1
    assert "buy_and_hold" in report["sleeves"]
    assert "slow_momentum" in report["sleeves"]
    assert "brent_wti_spread" in report["sleeves"]
    assert report["weekend_gaps"]["buy_and_hold_count"] >= 1
    assert report["sleeves"]["curve_carry"]["notes"]
    assert "stay_in_research" in report


def test_hourly_momentum_runs_on_hourly_fixture():
    inputs = load_fixture_phase2_inputs()
    bars = bars_from_rows(inputs["hourly_brent_rows"])
    assert bars[0].hour == 8
    result = walk_forward(bars_from_rows(inputs["brent_rows"], inputs["wti_rows"]), hourly_bars=bars)
    assert result["sleeves"]["hourly_momentum"]["n_bars"] == len(bars)
    assert result["sleeves"]["hourly_momentum"]["trades"] == 0
    shocked_rows = []
    for i in range(30):
        shocked_rows.append(
            {
                "date": "2026-12-11",
                "hour": 8 + (i % 8),
                "ts": f"2026-12-11T{i:02d}",
                "value": 80 + i * 0.2 + (4 if i == 24 else 0),
            }
        )
    shocked_result = run_sleeve("hourly_momentum", bars_from_rows(shocked_rows), friday_flatten=False)
    assert shocked_result.trades >= 1
