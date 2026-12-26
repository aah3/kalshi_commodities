"""One-at-a-time HTTP client that follows the server's rate-limit headers."""

from __future__ import annotations

import time
from collections.abc import Callable

import requests

RETRY_STATUS = {429, 500, 502, 503, 504}


class HttpError(RuntimeError):
    def __init__(self, status: int, url: str, body: str):
        super().__init__(f"HTTP {status} for {url}: {body[:200]}")
        self.status = status


def _number(value: str | None) -> float | None:
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


class Client:
    """Sequential GETs. Slows before the limit and backs off after a 429."""

    def __init__(
        self,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_tries: int = 8,
    ):
        self.session = session or requests.Session()
        self.sleep = sleep
        self.max_tries = max_tries

    def get(self, url: str, params: dict | None = None) -> requests.Response:
        for attempt in range(self.max_tries):
            backoff = min(60.0, 2.0**attempt)
            try:
                response = self.session.get(url, params=params, timeout=60)
            except (requests.ConnectionError, requests.Timeout):
                if attempt == self.max_tries - 1:
                    raise
                self.sleep(backoff)
                continue
            if response.status_code in RETRY_STATUS and attempt < self.max_tries - 1:
                self.sleep(max(backoff, _number(response.headers.get("retry-after")) or 0))
                continue
            if response.status_code != 200:
                raise HttpError(response.status_code, response.url, response.text)
            self._respect_limit(response.headers)
            return response
        raise AssertionError("unreachable")

    def _respect_limit(self, headers) -> None:
        remaining = _number(headers.get("x-ratelimit-remaining"))
        cost = _number(headers.get("x-ratelimit-cost")) or 1
        # Keep room for one more request besides the next one.
        if remaining is not None and remaining < 2 * cost:
            self.sleep(max(_number(headers.get("x-ratelimit-reset")) or 0, 0.25))
