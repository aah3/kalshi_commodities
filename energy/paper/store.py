"""Runtime paper artifacts under data/energy. Never committed."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from energy.settings import HISTORY_DIR


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def briefing_path(date: str) -> Path:
    return HISTORY_DIR / "briefings" / f"{date}.json"


def paper_state_path() -> Path:
    return HISTORY_DIR / "paper" / "book.json"


def review_log_path() -> Path:
    return HISTORY_DIR / "reviews" / "log.jsonl"


def write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"stored_at": _now(), **payload}
    path.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
    return path


def read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def append_review(entry: dict[str, Any]) -> Path:
    path = review_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"stored_at": _now(), **entry}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, default=str) + "\n")
    return path


def read_reviews() -> list[dict[str, Any]]:
    path = review_log_path()
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows
