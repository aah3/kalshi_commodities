"""Framework settings. Independent of Kalshi host selection in config.py."""

from __future__ import annotations

import os
from pathlib import Path

FRAMEWORK_VERSION = "0.3.0"

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_VENUE = os.getenv("ENERGY_VENUE", "kalshi").strip().lower() or "kalshi"
CACHE_DIR = Path(os.getenv("ENERGY_CACHE_DIR", str(ROOT / "data" / "energy" / "cache")))
HISTORY_DIR = Path(os.getenv("ENERGY_HISTORY_DIR", str(ROOT / "data" / "energy")))
FIXTURE_DIR = ROOT / "tests" / "fixtures" / "energy"
FREIGHT_CSV = Path(os.getenv("ENERGY_FREIGHT_CSV", str(ROOT / "data" / "external" / "freight.csv")))

EIA_API_KEY = os.getenv("EIA_API_KEY", "").strip()
FRED_API_KEY = os.getenv("FRED_API_KEY", "").strip()

LLM_PROVIDER = os.getenv("ENERGY_LLM_PROVIDER", "").strip().lower()
LLM_MODEL = os.getenv("ENERGY_LLM_MODEL", "").strip()
NEWS_LLM_MODEL = os.getenv("ENERGY_NEWS_LLM_MODEL", "").strip()

HTTP_TIMEOUT_SECONDS = float(os.getenv("ENERGY_HTTP_TIMEOUT_SECONDS", "20"))
CACHE_MAX_AGE_SECONDS = int(os.getenv("ENERGY_CACHE_MAX_AGE_SECONDS", "1800"))
USER_AGENT = os.getenv(
    "ENERGY_USER_AGENT",
    "kalshi-commodities-energy/0.1 (research; contact: local)",
)
