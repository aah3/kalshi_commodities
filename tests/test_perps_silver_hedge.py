import numpy as np
import pandas as pd
import pytest

from perps import hedged, strategy2, strategy_silver_hedge as silver
from perps.backtest import Market
from tests.test_perps_hedged import made_up


def made_setup(rate, monkeypatch):
    monkeypatch.setattr(strategy2, "bill_rate", lambda times: np.full(len(times), 0.04))
    parts = made_up(days=60, rate=rate)
    fund = silver.TERMS.fund
    funding = parts["P"].funding
    times = pd.date_range("2026-01-20 14:30", "2026-02-27 14:30", freq="D", tz="UTC")
    marks = parts["P"].bars.set_index("start")["bid_open"]
    markets = {silver.TICKER: parts["P"], fund: Market(parts["F"].bars, 0.0, 0.0)}
    return hedged.Setup(silver.TICKER, silver.TERMS, markets, hedged.average_daily_funding(funding, times), marks.reindex(times))


def test_rich_funding_passes_and_the_sum_checks_by_hand(monkeypatch):
    row, curve, _ = silver.judge(made_setup(0.0005, monkeypatch))
    # 5 bp a day on two thirds of the account, less bills on all of it.
    days = (curve.index[-1] - curve.index[0]).days
    by_hand = days * (0.0005 * 2 / 3 - 0.04 / 365) + days * strategy2.kalshi_rate(curve.index[:1])[0] / 3 / 365
    assert row["net_total"] == pytest.approx(by_hand, rel=0.06)
    assert "net return" not in row["fails_on"] and "range" not in row["fails_on"]


def test_thin_or_no_funding_fails(monkeypatch):
    thin, _, _ = silver.judge(made_setup(0.00005, monkeypatch))
    none, _, _ = silver.judge(made_setup(0.0, monkeypatch))
    assert "net return" in thin["fails_on"] and "net return" in none["fails_on"]
    assert none["share_of_days_in"] == 0


def test_sealed_until_the_check_day(monkeypatch):
    monkeypatch.setattr(silver, "NOT_BEFORE", pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1))
    with pytest.raises(SystemExit, match="Sealed"):
        silver.main()
