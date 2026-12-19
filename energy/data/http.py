"""Tiny HTTP helper with on-disk cache. Tests monkeypatch `fetch_text`."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from energy.settings import CACHE_DIR, CACHE_MAX_AGE_SECONDS, HTTP_TIMEOUT_SECONDS, USER_AGENT


class HttpError(RuntimeError):
    pass


def _cache_path(url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    return CACHE_DIR / f"{digest}.json"


def fetch_text(url: str, *, timeout: float | None = None) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout or HTTP_TIMEOUT_SECONDS) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        raise HttpError(f"GET failed for {url}: {exc}") from exc


def fetch_json(url: str, *, timeout: float | None = None) -> Any:
    return json.loads(fetch_text(url, timeout=timeout))


def cached_text(url: str, *, max_age: int | None = None, refresh: bool = False) -> str:
    path = _cache_path(url)
    age_limit = CACHE_MAX_AGE_SECONDS if max_age is None else max_age
    if not refresh and path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
        if time.time() - float(payload.get("fetched_at", 0)) <= age_limit:
            return str(payload["body"])
    body = fetch_text(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"url": url, "fetched_at": time.time(), "body": body}),
        encoding="utf-8",
    )
    return body


def cached_json(url: str, *, max_age: int | None = None, refresh: bool = False) -> Any:
    return json.loads(cached_text(url, max_age=max_age, refresh=refresh))
