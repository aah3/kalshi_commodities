"""FRED Brent and WTI daily spot. CSV download works without an API key."""

from __future__ import annotations

import csv
import io
from typing import Any

from energy.data.http import cached_text

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
SERIES = {
    "brent": "DCOILBRENTEU",
    "wti": "DCOILWTICO",
}


def parse_fred_csv(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return rows
    value_key = [k for k in reader.fieldnames if k and k != "observation_date"][-1]
    for raw in reader:
        value = (raw.get(value_key) or "").strip()
        date = (raw.get("observation_date") or raw.get("DATE") or "").strip()
        if not date or not value or value == ".":
            continue
        rows.append({"date": date, "value": float(value)})
    return rows


def latest_fred(series_key: str, *, refresh: bool = False) -> dict[str, Any] | None:
    series = SERIES[series_key]
    text = cached_text(FRED_CSV.format(series=series), refresh=refresh)
    rows = parse_fred_csv(text)
    if not rows:
        return None
    last = rows[-1]
    prev = rows[-2] if len(rows) > 1 else None
    change = None if prev is None else last["value"] - prev["value"]
    return {
        "series": series,
        "date": last["date"],
        "value": last["value"],
        "change": change,
        "history": rows[-30:],
    }
