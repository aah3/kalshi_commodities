"""Order book log. No network."""

import pandas as pd
import pytest

from perps.depth_log import save, summarize


def look(minute, ticker="KXGOLDPERP", is_open=True, ask="1.01"):
    return {"time": f"2026-12-30T19:2{minute}:00+00:00", "ticker": ticker, "open": is_open,
            "orderbook": {"bids": [["0.99", "5000"]], "asks": [[ask, "50000"]]}}


def test_median_over_looks_in_eastern_time():
    row = summarize([look(0), look(1), look(2, ask="1.03")]).iloc[0]
    assert row["time_et"] == "2026-12-30 14:20"
    assert row["open_looks"] == 3
    assert row["spread_bp"] == pytest.approx(200)


def test_a_closed_market_shows_no_depth():
    frame = summarize([look(0), look(0, "KXWTIFUTURE", is_open=False)]).set_index("ticker")
    assert frame.loc["KXWTIFUTURE", "open_looks"] == 0
    assert pd.isna(frame.loc["KXWTIFUTURE", "spread_bp"])


def test_each_run_adds_rows_and_keeps_the_raw_books(tmp_path):
    save([look(0)], tmp_path)
    save([look(5)], tmp_path)
    assert len(pd.read_csv(tmp_path / "depth.csv")) == 2
    assert len(list(tmp_path.glob("books-*.json.gz"))) == 2
