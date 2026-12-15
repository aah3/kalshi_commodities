"""CLI command implementations for record / backfill-funding (keeps cli.py thin)."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
from credentials.credential_manager import CredentialManager
from credentials.env_credentials import CredentialError
from margin.client import MarginApiError, MarginClient, MarginNotFoundError
from recording.recorder import MarketRecorder, backfill_historical_funding
from recording.storage import JsonlStore, format_bytes


def _load_creds() -> CredentialManager | int:
    try:
        return CredentialManager()
    except CredentialError as exc:
        print(f"error: credentials unavailable: {exc}", file=sys.stderr)
        return 2


async def cmd_record(
    tickers: list[str] | None,
    *,
    duration: float | None = None,
    data_dir: str | None = None,
) -> int:
    """
    Record WS book/ticker + REST snapshots/trades/funding to JSONL.

    Market-closed periods (outside Sun 18:00 – Fri 17:00 ET) are not errors.
    """
    symbols = list(tickers) if tickers else list(config.ENERGY_TICKERS)
    creds = _load_creds()
    if isinstance(creds, int):
        return creds

    out_dir = data_dir or config.DATA_DIR
    print(
        f"recording {', '.join(symbols)} → {out_dir} "
        f"(env={config.ENV}, rest={config.MARGIN_REST_BASE})",
        flush=True,
    )
    if duration:
        print(f"duration={duration}s  Ctrl+C to stop early", flush=True)
    else:
        print("Ctrl+C to stop", flush=True)

    recorder = MarketRecorder(
        symbols,
        creds,
        data_dir=out_dir,
        duration_seconds=duration,
    )
    try:
        code = await recorder.run()
    except KeyboardInterrupt:
        recorder.request_stop()
        code = 0
    print(
        f"done: records={recorder.store.records_written} "
        f"disk={format_bytes(recorder.store.disk_usage_bytes())} "
        f"dir={recorder.store.data_dir}",
        flush=True,
    )
    return code


async def cmd_backfill_funding(
    tickers: list[str] | None,
    *,
    days: int = 30,
    start_ts: int | None = None,
    end_ts: int | None = None,
    data_dir: str | None = None,
) -> int:
    """Backfill GET /margin/funding_rates/historical into JSONL (public endpoint)."""
    symbols = list(tickers) if tickers else list(config.ENERGY_TICKERS)
    creds = _load_creds()
    if isinstance(creds, int):
        return creds

    now = int(datetime.now(timezone.utc).timestamp())
    if end_ts is None:
        end_ts = now
    if start_ts is None:
        start_ts = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())

    out_dir = Path(data_dir or config.DATA_DIR)
    store = JsonlStore(out_dir)

    async with MarginClient(credentials=creds) as client:
        known: list[str] = []
        for ticker in symbols:
            try:
                await client.ensure_known_ticker(ticker)
            except MarginNotFoundError:
                print(f"error: unknown ticker {ticker!r} (HTTP 404)", file=sys.stderr)
                continue
            except MarginApiError as exc:
                print(f"error: {ticker}: {exc}", file=sys.stderr)
                continue
            known.append(ticker)
        if not known:
            store.close()
            return 1
        written = await backfill_historical_funding(
            client,
            known,
            store,
            start_ts=start_ts,
            end_ts=end_ts,
        )
    store.close()
    print(
        f"backfill-funding complete: tickers={written} "
        f"window=[{start_ts},{end_ts}] dir={out_dir}",
        flush=True,
    )
    return 0 if written else 1
