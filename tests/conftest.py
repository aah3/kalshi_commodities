"""
Shared pytest hooks for test isolation.

Redirects LOG_FILE / DB_PATH away from any live artifacts before config import.
Never touch kalshi_bot_*.db.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TEST_ARTIFACT_DIR = Path(tempfile.gettempdir()) / "kalshi_margin_test_artifacts"
_TEST_ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
_TEST_LOG = str(_TEST_ARTIFACT_DIR / "test.jsonl")
_TEST_DB = str(_TEST_ARTIFACT_DIR / "test.db")
_TEST_DATA = str(_TEST_ARTIFACT_DIR / "data")
for _key, _val in (
    ("KALSHI_LOG_FILE", _TEST_LOG),
    ("KALSHI_DEMO_LOG_FILE", _TEST_LOG),
    ("KALSHI_PROD_LOG_FILE", _TEST_LOG),
    ("KALSHI_DB_PATH", _TEST_DB),
    ("KALSHI_DEMO_DB_PATH", _TEST_DB),
    ("KALSHI_PROD_DB_PATH", _TEST_DB),
    ("KALSHI_DATA_DIR", _TEST_DATA),
    ("KALSHI_DEMO_DATA_DIR", _TEST_DATA),
    ("KALSHI_PROD_DATA_DIR", _TEST_DATA),
    ("KALSHI_LOG_CONSOLE", "false"),
    ("KALSHI_ENV", "demo"),
):
    os.environ[_key] = _val

# Ensure credential resolution does not fail for modules that import config.
os.environ.setdefault("KALSHI_DEMO_API_KEY_ID", "test-demo-key-id")
os.environ.setdefault(
    "KALSHI_DEMO_PRIVATE_KEY_B64",
    # Minimal placeholder; CredentialManager tests that need a real key generate one.
    "dGVzdA==",
)
