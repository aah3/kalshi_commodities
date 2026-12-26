"""Resumable download of Kalshi perps, the Binance archive and daily spot."""

from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone

from perps import config
from perps.http import Client
from perps.rawstore import RawStore

PERIODS = (1440, 60, 1)
SETTLE_SECONDS = 2 * 3600  # a window younger than this may still change
FUNDING_WINDOW = 30 * 86400


def _ts(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def _stamp(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y%m%dT%H%M%S")


def windows(start: int, now: int, step: int, span: int):
    """Fixed windows [first, last], inclusive, that do not move between runs."""
    first = start
    while first <= now:
        last = first + span - step
        yield first, min(last, now), last < now - SETTLE_SECONDS
        first += span


def fetch(client: Client, store: RawStore, key: str, url: str, params=None, final=False):
    if store.has_final(key):
        return store.read(key)
    response = client.get(url, params)
    store.save(key, response.content, response.url, final)
    return response.content


def kalshi_snapshot(client: Client, store: RawStore, now: int) -> None:
    """Instrument list, books and funding estimates as they are right now."""
    stamp = _stamp(now)
    fetch(client, store, f"kalshi/markets/{stamp}", f"{config.KALSHI}/markets")
    for market in config.MARKETS:
        t = market.ticker
        fetch(client, store, f"kalshi/orderbook/{t}/{stamp}",
              f"{config.KALSHI}/markets/{t}/orderbook")
        fetch(client, store, f"kalshi/funding_estimate/{t}/{stamp}",
              f"{config.KALSHI}/funding_rates/estimate", {"ticker": t})


def kalshi_history(client: Client, store: RawStore, now: int, log=print) -> None:
    for market in config.MARKETS:
        t = market.ticker
        url = f"{config.KALSHI}/markets/{t}/candlesticks"
        probe = fetch(client, store, f"kalshi/candles/{t}/1440/open_{_stamp(now)}", url,
                      {"start_ts": _ts(config.EPOCH), "end_ts": now, "period_interval": 1440})
        daily = json.loads(probe)["candlesticks"]
        if not daily:
            log(f"{t}: no candles")
            continue
        start = daily[0]["end_period_ts"] - 86400
        for period in PERIODS[1:]:
            step = period * 60
            for first, last, final in windows(start, now, step, config.MAX_CANDLES * step):
                name = _stamp(first) if final else f"open_{_stamp(first)}_{_stamp(now)}"
                fetch(client, store, f"kalshi/candles/{t}/{period}/{name}", url,
                      {"start_ts": first, "end_ts": last, "period_interval": period}, final)
        for first, last, final in windows(start, now, 1, FUNDING_WINDOW):
            name = _stamp(first) if final else f"open_{_stamp(first)}_{_stamp(now)}"
            fetch(client, store, f"kalshi/funding/{t}/{name}",
                  f"{config.KALSHI}/funding_rates/historical",
                  {"ticker": t, "start_ts": first, "end_ts": last}, final)
        log(f"{t}: done, first day {_stamp(start)[:8]}")


def list_s3(client: Client, prefix: str) -> dict[str, str]:
    """All zip keys under a prefix, with their ETags."""
    found: dict[str, str] = {}
    marker = ""
    while True:
        text = client.get(config.BINANCE, {"prefix": prefix, "marker": marker}).text
        rows = re.findall(r"<Key>([^<]+)</Key>.*?<ETag>&quot;([^&]+)&quot;</ETag>", text)
        found.update({k: tag for k, tag in rows if k.endswith(".zip")})
        if "<IsTruncated>true</IsTruncated>" not in text or not rows:
            return found
        marker = rows[-1][0]


def binance_history(client: Client, store: RawStore, log=print, symbols=None, interval="1h") -> None:
    """Klines and funding: monthly files, then daily files for the newest month."""
    base = "data/futures/um"
    for symbol in symbols or [m.binance for m in config.MARKETS if m.binance]:
        monthly = list_s3(client, f"{base}/monthly/klines/{symbol}/{interval}/")
        newest = max(re.search(r"(\d{4}-\d{2})\.zip$", k).group(1) for k in monthly)
        daily = {k: v for k, v in list_s3(client, f"{base}/daily/klines/{symbol}/{interval}/").items()
                 if re.search(r"(\d{4}-\d{2})-\d{2}\.zip$", k).group(1) > newest}
        funding = list_s3(client, f"{base}/monthly/fundingRate/{symbol}/")
        for key, etag in {**monthly, **daily, **funding}.items():
            name = "binance/" + key.removeprefix(base + "/")
            if store.has_final(name):
                continue
            body = client.get(f"{config.BINANCE}/{key}").content
            if "-" not in etag and hashlib.md5(body).hexdigest() != etag:
                raise ValueError(f"checksum mismatch for {key}")
            store.save(name, body, f"{config.BINANCE}/{key}", True)
        log(f"{symbol}: {len(monthly)} months, {len(daily)} days, {len(funding)} funding files")


def spot_history(client: Client, store: RawStore, now: int) -> None:
    for name, path in config.SPOT_SERIES.items():
        fetch(client, store, f"spot/{name}/{_stamp(now)}", f"{config.SPOT}/{path}")


def fund_history(client: Client, store: RawStore, now: int, symbols=None) -> None:
    """Daily history of the commodity funds, the bill rate and OVX, from Yahoo."""
    client.session.headers["User-Agent"] = "Mozilla/5.0"  # Yahoo refuses the default
    for symbol in symbols or [*config.FUNDS.values(), config.BILL, config.OVX]:
        fetch(client, store, f"yahoo/{symbol.strip('^')}/{_stamp(now)}", f"{config.YAHOO}/{symbol}",
              {"period1": _ts("2000-01-01"), "period2": now, "interval": "1d", "events": "div,split"})


def hedge_history(client: Client, store: RawStore, now: int) -> None:
    """A year of hourly candles for the funds that can hedge a short perp."""
    client.session.headers["User-Agent"] = "Mozilla/5.0"
    for symbol in config.HEDGES.values():
        fetch(client, store, f"yahoo_hourly/{symbol}/{_stamp(now)}", f"{config.YAHOO}/{symbol}",
              {"range": "1y", "interval": "1h", "events": "div,split"})


def curve_history(client: Client, store: RawStore, now: int) -> None:
    """Hourly candles of the futures months the energy indexes blend."""
    client.session.headers["User-Agent"] = "Mozilla/5.0"
    for near, far, *_ in config.CURVE_PAIRS.values():
        for symbol in (near, far):
            fetch(client, store, f"yahoo_curve/{symbol}/{_stamp(now)}", f"{config.YAHOO}/{symbol}",
                  {"range": "60d", "interval": "1h"})


def run(what: str = "all") -> None:
    client, store, now = Client(), RawStore(config.DATA_DIR / "raw"), int(time.time())
    if what in ("all", "snapshot"):
        kalshi_snapshot(client, store, now)
    if what in ("all", "kalshi"):
        kalshi_history(client, store, now)
    if what in ("all", "funds"):
        fund_history(Client(), store, now)
    if what in ("all", "hedges"):
        hedge_history(Client(), store, now)
    if what in ("all", "curve"):
        curve_history(Client(), store, now)
    if what in ("all", "outside"):
        binance_history(client, store)
        spot_history(client, store, now)
    if what in ("all", "minutes"):
        binance_history(client, store, symbols=config.MINUTE_SYMBOLS, interval="1m")
