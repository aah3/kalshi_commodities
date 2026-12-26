"""Perps downloader and cleaner. No network."""

import json

import pandas as pd
import pytest

from perps import config
from perps.clean import candles_frame, funding_frame
from perps.download import fetch, windows
from perps.http import Client, HttpError
from perps.rawstore import RawStore


class Response:
    def __init__(self, status=200, body=b"{}", headers=None):
        self.status_code, self.content = status, body
        self.text, self.headers, self.url = body.decode(), headers or {}, "https://x/y"


class Session:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        return self.responses.pop(0)


def test_backs_off_on_429_and_honours_retry_after():
    waits = []
    session = Session(Response(429), Response(429, headers={"retry-after": "9"}), Response())
    Client(session, waits.append).get("https://x")
    assert waits == [1.0, 9.0]


def test_does_not_retry_a_bad_request():
    session = Session(Response(400), Response())
    with pytest.raises(HttpError):
        Client(session, lambda s: None).get("https://x")
    assert session.calls == 1


def test_waits_when_the_limit_is_nearly_used():
    waits = []
    low = {"x-ratelimit-remaining": "50", "x-ratelimit-cost": "50", "x-ratelimit-reset": "2"}
    Client(Session(Response(headers=low)), waits.append).get("https://x")
    assert waits == [2.0]


def test_windows_do_not_move_and_never_exceed_the_candle_limit():
    span = config.MAX_CANDLES * 60
    early = list(windows(0, 700_000, 60, span))
    late = list(windows(0, 900_000, 60, span))
    assert early[:2] == late[:2]
    assert all((last - first) // 60 + 1 <= config.MAX_CANDLES for first, last, _ in late)
    assert early[1][0] == early[0][1] + 60  # no gap, no overlap
    assert [final for *_, final in early] == [True, True, False]


def test_finished_windows_are_not_fetched_twice(tmp_path):
    session = Session(Response(body=b"raw \x00 bytes".replace(b"\x00", b"0")))
    client = Client(session, lambda s: None)
    fetch(client, RawStore(tmp_path), "a/b", "https://x", final=True)
    body = fetch(client, RawStore(tmp_path), "a/b", "https://x", final=True)
    assert session.calls == 1 and body == b"raw 0 bytes"


def test_index_survives_a_half_written_line(tmp_path):
    store = RawStore(tmp_path)
    store.save("a", b"1", "u", True)
    with store.index_path.open("a") as handle:
        handle.write('{"key": "b", "ur')
    assert list(RawStore(tmp_path).index) == ["a"]


def candle(end, bid, ask):
    side = lambda v: dict.fromkeys(("open", "high", "low", "close"), v)  # noqa: E731
    return {"end_period_ts": end, "bid": side(bid), "ask": side(ask), "price": side(None),
            "volume": "0.00", "open_interest": "1.00"}


def test_empty_quotes_become_missing_and_gaps_are_not_filled():
    rows = [candle(60, "0.0000", "922337203685477.5807"), candle(600, "1.0", None)]
    frame = candles_frame(rows, 1)
    assert len(frame) == 2
    assert frame.loc[0, ["bid_close", "ask_close"]].isna().all()
    assert frame.loc[1, "bid_close"] == 1.0 and pd.isna(frame.loc[1, "ask_close"])


def test_later_fetch_wins_when_a_candle_is_seen_twice():
    frame = candles_frame([candle(60, "1.0", "1.1"), candle(60, "2.0", "2.1")], 1)
    assert frame["bid_close"].tolist() == [2.0]


def test_eastern_time_follows_daylight_saving():
    rows = [{"funding_time": t, "funding_rate": 0, "mark_price": "1"}
            for t in ("2026-10-30T18:30:00Z", "2026-11-02T19:30:00Z")]
    et = funding_frame(json.loads(json.dumps(rows)))["time_et"]
    assert [t.strftime("%H:%M") for t in et] == ["14:30", "14:30"]


def test_gaps_ignore_normal_closures_but_find_a_holiday():
    from perps.report import find_gaps

    minutes = pd.date_range("2026-10-05 13:00", "2026-11-13 15:00", freq="min", tz="UTC")
    et = minutes.tz_convert(config.EASTERN)
    trading = (et.dayofweek < 5) & (et.hour >= 10) & (et.hour < 12)
    holiday = et.strftime("%Y-%m-%d") == "2026-10-14"
    gaps, hours = find_gaps(pd.Series(minutes[trading & ~holiday]))
    assert hours == 10
    assert gaps["open_minutes"].tolist() == [120]
    assert gaps["start"].iloc[0] == pd.Timestamp("2026-10-14 10:00", tz=config.EASTERN)


def test_order_cost_walks_the_book():
    from perps.report import book_stats, walk

    assert walk([(1.0, 100.0), (2.0, 100.0)], 200.0) == pytest.approx(200 / 150)
    assert pd.isna(walk([(1.0, 100.0)], 101.0))
    stats = book_stats({"bids": [["0.99", "5000"], ["0.90", "1"]], "asks": [["1.01", "2000"]]})
    assert stats["spread_bp"] == pytest.approx(200)
    assert stats["best_level_usd"] == pytest.approx(2020)
    assert stats["cost_1000_bp"] == pytest.approx(100)
    assert pd.isna(stats["cost_50000_bp"])


def test_leftover_candles_while_closed_are_flagged():
    from perps.sessions import session_minutes

    minutes = pd.date_range("2026-10-05 13:00", "2026-11-13 23:00", freq="min", tz="UTC")
    et = minutes.tz_convert(config.EASTERN)
    trading = (et.dayofweek < 5) & (et.hour >= 10) & (et.hour < 12)
    holiday = et.strftime("%Y-%m-%d") == "2026-10-14"
    alone = pd.DatetimeIndex(["2026-10-14 14:30", "2026-10-15 03:00"], tz="UTC")
    kept = session_minutes(pd.Series(minutes[trading & ~holiday].union(alone)))
    assert not kept.isin(alone).any()
    assert len(kept) == (trading & ~holiday).sum()
