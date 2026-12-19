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


def _headers() -> dict[str, str]:
    return {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/json,text/csv,application/xml,text/plain,*/*",
        "Accept-Language": "en-US,en;q=0.9",
    }


def fetch_text(url: str, *, timeout: float | None = None, retries: int = 2) -> str:
    req = urllib.request.Request(url, headers=_headers())
    last_exc: Exception | None = None
    attempts = max(1, retries)
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout or HTTP_TIMEOUT_SECONDS) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in {400, 401, 403, 404}:
                break
            if attempt + 1 < attempts and exc.code in {429, 500, 502, 503, 504}:
                time.sleep(1.5 * (attempt + 1))
                continue
            break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_exc = exc
            if attempt + 1 < attempts:
                time.sleep(1.5 * (attempt + 1))
                continue
            break
    raise HttpError(f"GET failed for {url}: {last_exc}") from last_exc


def fetch_json(url: str, *, timeout: float | None = None) -> Any:
    return json.loads(fetch_text(url, timeout=timeout))


def _read_cache(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def cached_text(url: str, *, max_age: int | None = None, refresh: bool = False) -> str:
    path = _cache_path(url)
    age_limit = CACHE_MAX_AGE_SECONDS if max_age is None else max_age
    cached = _read_cache(path)
    if cached and not refresh:
        if time.time() - float(cached.get("fetched_at", 0)) <= age_limit:
            return str(cached["body"])
    try:
        body = fetch_text(url)
    except HttpError:
        if cached and cached.get("body") is not None:
            return str(cached["body"])
        raise
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"url": url, "fetched_at": time.time(), "body": body}),
        encoding="utf-8",
    )
    return body


def cached_json(url: str, *, max_age: int | None = None, refresh: bool = False) -> Any:
    return json.loads(cached_text(url, max_age=max_age, refresh=refresh))
