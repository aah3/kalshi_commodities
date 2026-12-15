"""Replay recorded JSONL events in time order for backtesting / paper research."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator


@dataclass(frozen=True)
class RecordReader:
    """Load append-only recorder files under a data directory."""

    data_dir: Path

    def __init__(self, data_dir: str | Path) -> None:
        object.__setattr__(self, "data_dir", Path(data_dir))

    def list_files(
        self,
        *,
        record_types: Iterable[str] | None = None,
        tickers: Iterable[str] | None = None,
        dates: Iterable[str] | None = None,
    ) -> list[Path]:
        if not self.data_dir.exists():
            return []
        type_set = set(record_types) if record_types is not None else None
        ticker_set = set(tickers) if tickers is not None else None
        date_set = set(dates) if dates is not None else None
        out: list[Path] = []
        for day_dir in sorted(p for p in self.data_dir.iterdir() if p.is_dir()):
            if date_set is not None and day_dir.name not in date_set:
                continue
            for path in sorted(day_dir.glob("*.jsonl")):
                stem = path.stem  # e.g. ws_book__KXWTIFUTURE or risk_parameters
                if "__" in stem:
                    rtype, ticker = stem.split("__", 1)
                else:
                    rtype, ticker = stem, None
                if type_set is not None and rtype not in type_set:
                    continue
                if ticker_set is not None:
                    if ticker is None or ticker not in ticker_set:
                        continue
                out.append(path)
        return out

    def iter_records(
        self,
        *,
        record_types: Iterable[str] | None = None,
        tickers: Iterable[str] | None = None,
        dates: Iterable[str] | None = None,
        sort: bool = True,
    ) -> Iterator[dict[str, Any]]:
        files = self.list_files(record_types=record_types, tickers=tickers, dates=dates)
        if not sort:
            yield from _iter_files(files)
            return
        buffered = list(_iter_files(files))
        buffered.sort(key=_record_sort_key)
        yield from buffered


def iter_records(
    data_dir: str | Path,
    *,
    record_types: Iterable[str] | None = None,
    tickers: Iterable[str] | None = None,
    dates: Iterable[str] | None = None,
    sort: bool = True,
) -> Iterator[dict[str, Any]]:
    """Convenience wrapper around ``RecordReader.iter_records``."""
    yield from RecordReader(data_dir).iter_records(
        record_types=record_types,
        tickers=tickers,
        dates=dates,
        sort=sort,
    )


def _iter_files(files: list[Path]) -> Iterator[dict[str, Any]]:
    for path in files:
        with path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                text = line.strip()
                if not text:
                    continue
                try:
                    obj = json.loads(text)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"invalid JSONL at {path}:{line_no}: {exc}") from exc
                if not isinstance(obj, dict):
                    raise ValueError(f"expected object at {path}:{line_no}")
                yield obj


def _record_sort_key(record: dict[str, Any]) -> tuple[int, int, str]:
    """Order by source exchange time when present, else wall-clock receive time."""
    source = record.get("source_ts_ms")
    recv = record.get("ts_ms")
    try:
        source_i = int(source) if source is not None else 0
    except (TypeError, ValueError):
        source_i = 0
    try:
        recv_i = int(recv) if recv is not None else 0
    except (TypeError, ValueError):
        recv_i = 0
    # Prefer source_ts_ms when set; fall back to receive ts.
    primary = source_i if source_i else recv_i
    secondary = recv_i
    return (primary, secondary, str(record.get("record_type", "")))
