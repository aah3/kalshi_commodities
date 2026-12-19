"""Append-only JSON history for energy research. Runtime files stay under data/."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from energy.settings import HISTORY_DIR


def history_path(name: str) -> Path:
    return HISTORY_DIR / "history" / f"{name}.json"


def write_history(name: str, payload: dict[str, Any]) -> Path:
    path = history_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "name": name,
        "ingested_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **payload,
    }
    path.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
    return path


def read_history(name: str) -> dict[str, Any] | None:
    path = history_path(name)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
