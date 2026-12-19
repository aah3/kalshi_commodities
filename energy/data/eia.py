"""EIA v2 weekly petroleum stocks. Requires EIA_API_KEY."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from energy.data.http import cached_json
from energy.settings import EIA_API_KEY

EIA_STOCKS = "https://api.eia.gov/v2/petroleum/stoc/wstk/data/"
SERIES = {
    "us_crude_ex_spr": "WCESTUS1",
    "cushing": "W_EPC0_SAX_YCUOK_MBBL",
    "spr": "WCSSTUS1",
}


def stocks_url(series_id: str, api_key: str, length: int = 12) -> str:
    query = urlencode(
        {
            "api_key": api_key,
            "frequency": "weekly",
            "data[0]": "value",
            "facets[series][]": series_id,
            "sort[0][column]": "period",
            "sort[0][direction]": "desc",
            "length": str(length),
        }
    )
    return f"{EIA_STOCKS}?{query}"


def parse_eia_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = payload.get("response", {}).get("data", [])
    out: list[dict[str, Any]] = []
    for raw in rows:
        value = raw.get("value")
        if value in (None, ""):
            continue
        out.append(
            {
                "period": raw.get("period"),
                "series": raw.get("series"),
                "value": float(value),
                "units": raw.get("units"),
            }
        )
    return out


def latest_stocks(*, api_key: str | None = None, refresh: bool = False) -> dict[str, Any]:
    key = (api_key if api_key is not None else EIA_API_KEY).strip()
    if not key:
        return {
            "available": False,
            "reason": "EIA_API_KEY missing; use eia_hist keyless fallback for WCESTUS1",
        }
    result: dict[str, Any] = {"available": True, "series": {}}
    for name, series_id in SERIES.items():
        payload = cached_json(stocks_url(series_id, key), refresh=refresh)
        rows = parse_eia_rows(payload)
        if not rows:
            result["series"][name] = {"series": series_id, "missing": True}
            continue
        latest = rows[0]
        prev = rows[1] if len(rows) > 1 else None
        wow = None if prev is None else latest["value"] - prev["value"]
        result["series"][name] = {
            "series": series_id,
            "period": latest["period"],
            "value": latest["value"],
            "units": latest.get("units") or "MBBL",
            "wow_change": wow,
            "history": rows,
        }
    return result
