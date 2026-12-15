"""Append-only JSONL storage with daily ET rotation and disk-usage helpers."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, TextIO

from recording.schema import et_date_str


class JsonlStore:
    """
    Writes one JSON object per line under ``{data_dir}/{YYYY-MM-DD_ET}/``.

    File naming: ``{record_type}.jsonl`` or ``{record_type}__{ticker}.jsonl``.
    Handles are kept open per (date, filename) and rotated when the ET date changes.
    """

    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._handles: dict[tuple[str, str], TextIO] = {}
        self._current_date: str | None = None
        self._bytes_written = 0
        self._records_written = 0

    @property
    def records_written(self) -> int:
        return self._records_written

    @property
    def bytes_written(self) -> int:
        return self._bytes_written

    def path_for(self, record_type: str, *, ticker: str | None = None, date: str | None = None) -> Path:
        day = date or et_date_str()
        name = f"{record_type}__{ticker}.jsonl" if ticker else f"{record_type}.jsonl"
        return self.data_dir / day / name

    def append(self, record: dict[str, Any]) -> Path:
        record_type = str(record.get("record_type", "unknown"))
        ticker = record.get("ticker")
        ticker_s = str(ticker) if ticker else None
        day = et_date_str()
        if self._current_date is not None and day != self._current_date:
            self._close_all()
        self._current_date = day

        path = self.path_for(record_type, ticker=ticker_s, date=day)
        path.parent.mkdir(parents=True, exist_ok=True)
        key = (day, path.name)
        handle = self._handles.get(key)
        if handle is None:
            handle = path.open("a", encoding="utf-8")
            self._handles[key] = handle

        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        handle.write(line + "\n")
        handle.flush()
        self._bytes_written += len(line) + 1
        self._records_written += 1
        return path

    def close(self) -> None:
        self._close_all()

    def _close_all(self) -> None:
        for handle in self._handles.values():
            try:
                handle.flush()
                handle.close()
            except Exception:
                pass
        self._handles.clear()

    def disk_usage_bytes(self) -> int:
        total = 0
        if not self.data_dir.exists():
            return 0
        for root, _dirs, files in os.walk(self.data_dir):
            for name in files:
                try:
                    total += (Path(root) / name).stat().st_size
                except OSError:
                    continue
        return total


def format_bytes(n: int) -> str:
    value = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024.0 or unit == "TiB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{n} B"
