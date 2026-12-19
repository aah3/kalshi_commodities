"""Freight: optional local CSV. Paid Baltic/Kpler feeds are a later upgrade."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from energy.settings import FREIGHT_CSV


def load_freight_csv(path: Path | None = None) -> dict[str, Any]:
    csv_path = path or FREIGHT_CSV
    if not csv_path.exists():
        return {
            "available": False,
            "reason": f"no freight file at {csv_path}",
            "proxy": "Use EIA flows and news until a freight CSV or paid feed is added.",
        }
    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return {"available": False, "reason": "freight CSV is empty"}
    latest = rows[-1]
    return {"available": True, "latest": latest, "rows": rows[-20:]}
