"""
config.py — environment, margin hosts, and shared settings for Kalshi margin futures.

Credentials (both environments can live in .env at once):
    KALSHI_ENV=demo | production
    KALSHI_DEMO_API_KEY_ID / KALSHI_DEMO_PRIVATE_KEY_B64
    KALSHI_PROD_API_KEY_ID / KALSHI_PROD_PRIVATE_KEY_B64

This project uses margin REST/WS hosts only. It never points at kalshi_bot_*.db.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")


def _configure_stdio_utf8() -> None:
    """Windows consoles default to cp1252; CLI output uses UTF-8 symbols."""
    import sys

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


_configure_stdio_utf8()

# ─── Environment ─────────────────────────────────────────────────────────────

ENV = os.getenv("KALSHI_ENV", "demo").lower().strip()  # "demo" | "production"
IS_PRODUCTION = ENV == "production"
_ENV_PREFIX = "PROD" if IS_PRODUCTION else "DEMO"

# Margin REST bases include the /margin/ suffix (trailing slash).
DEMO_MARGIN_REST_BASE = "https://external-api.demo.kalshi.co/trade-api/v2/margin/"
PROD_MARGIN_REST_BASE = "https://external-api.kalshi.com/trade-api/v2/margin/"

DEMO_MARGIN_WS_URL = "wss://external-api-margin-ws.demo.kalshi.co/trade-api/ws/v2/margin"
PROD_MARGIN_WS_URL = "wss://external-api-margin-ws.kalshi.com/trade-api/ws/v2/margin"

MARGIN_REST_BASE = PROD_MARGIN_REST_BASE if IS_PRODUCTION else DEMO_MARGIN_REST_BASE
MARGIN_WS_URL = PROD_MARGIN_WS_URL if IS_PRODUCTION else DEMO_MARGIN_WS_URL

# Signing path prefix (body excluded; query string stripped). Path includes /trade-api/v2.
TRADE_API_PREFIX = "/trade-api/v2"

# Aliases used by copied modules that historically read BASE_URL / WS_URL.
BASE_URL = MARGIN_REST_BASE.rstrip("/")
WS_URL = MARGIN_WS_URL


def _prefixed_env(suffix: str) -> str | None:
    """KALSHI_DEMO_* or KALSHI_PROD_* for the active environment."""
    val = os.getenv(f"KALSHI_{_ENV_PREFIX}_{suffix}")
    return val.strip() if val else None


def _resolve_env_str(
    suffix: str,
    generic_key: str,
    *,
    demo_default: str,
    prod_default: str,
) -> str:
    return (
        _prefixed_env(suffix)
        or os.getenv(generic_key, "").strip()
        or (prod_default if IS_PRODUCTION else demo_default)
    )


# ─── Authentication (resolved for active KALSHI_ENV) ─────────────────────────

try:
    from credentials.env_credentials import resolve_credentials as _resolve_creds

    API_KEY_ID, PRIVATE_KEY_B64, CREDENTIAL_SOURCE = _resolve_creds(ENV)
except Exception:
    API_KEY_ID = os.getenv("KALSHI_API_KEY_ID", "")
    PRIVATE_KEY_B64 = os.getenv("KALSHI_PRIVATE_KEY_B64", "")
    CREDENTIAL_SOURCE = "KALSHI_API_KEY_ID (unresolved)"

# ─── Rate Limiting ────────────────────────────────────────────────────────────

RATE_LIMIT_READ_TOKENS_PER_SECOND: int = 10
RATE_LIMIT_WRITE_TOKENS_PER_SECOND: int = 5
RATE_LIMIT_MAX_BACKOFF_SECONDS: float = 60.0
RATE_LIMIT_INITIAL_BACKOFF_SECONDS: float = 1.0

# ─── WebSocket (Phase 2 read-only) ────────────────────────────────────────────

WS_PING_INTERVAL_SECONDS: int = int(os.getenv("KALSHI_WS_PING_INTERVAL_SECONDS", "20"))
WS_PING_TIMEOUT_SECONDS: int = int(os.getenv("KALSHI_WS_PING_TIMEOUT_SECONDS", "10"))
WS_RECONNECT_INITIAL_SECONDS: float = float(
    os.getenv("KALSHI_WS_RECONNECT_INITIAL_SECONDS", "1.0")
)
WS_RECONNECT_MAX_SECONDS: float = float(
    os.getenv("KALSHI_WS_RECONNECT_MAX_SECONDS", "60.0")
)

# ─── Paths (isolated from sports/event-contract bot DBs) ──────────────────────

DB_PATH: str = _resolve_env_str(
    "DB_PATH",
    "KALSHI_DB_PATH",
    demo_default="margin_demo.db",
    prod_default="margin_prod.db",
)

# Append-only market-data JSONL (*.jsonl is gitignored). Never kalshi_bot_*.db.
DATA_DIR: str = _resolve_env_str(
    "DATA_DIR",
    "KALSHI_DATA_DIR",
    demo_default="data/demo",
    prod_default="data/prod",
)

# Recorder poll intervals (seconds).
RECORD_MARKET_INTERVAL_SECONDS: float = float(
    os.getenv("KALSHI_RECORD_MARKET_INTERVAL_SECONDS", "30")
)
RECORD_TRADES_INTERVAL_SECONDS: float = float(
    os.getenv("KALSHI_RECORD_TRADES_INTERVAL_SECONDS", "5")
)
RECORD_FUNDING_INTERVAL_SECONDS: float = float(
    os.getenv("KALSHI_RECORD_FUNDING_INTERVAL_SECONDS", "60")
)
RECORD_PREMIUM_INTERVAL_SECONDS: float = float(
    os.getenv("KALSHI_RECORD_PREMIUM_INTERVAL_SECONDS", "60")
)
RECORD_RISK_INTERVAL_SECONDS: float = float(
    os.getenv("KALSHI_RECORD_RISK_INTERVAL_SECONDS", "300")
)
RECORD_DISK_LOG_INTERVAL_SECONDS: float = float(
    os.getenv("KALSHI_RECORD_DISK_LOG_INTERVAL_SECONDS", "120")
)

LOG_LEVEL: str = os.getenv("KALSHI_LOG_LEVEL", "INFO")
LOG_CONSOLE: bool = os.getenv("KALSHI_LOG_CONSOLE", "true").strip().lower() not in (
    "false",
    "0",
    "no",
)
LOG_FILE: str = _resolve_env_str(
    "LOG_FILE",
    "KALSHI_LOG_FILE",
    demo_default="margin_demo.jsonl",
    prod_default="margin_prod.jsonl",
)

# ─── Energy universe (Phase 1) ────────────────────────────────────────────────

ENERGY_TICKERS: tuple[str, ...] = (
    "KXWTIFUTURE",
    "KXBRENTFUTURE",
    "KXHHGASFUTURE",
    "KXRBOBFUTURE",
    "KXDIESELFUTURE",
)

# ─── Order safety (Phase 4) ───────────────────────────────────────────────────
# Real sends require CLI --send. Production additionally requires --confirm-prod
# and KALSHI_ALLOW_PROD_ORDERS=1. Caps are conservative for small margin balances.

ALLOW_PROD_ORDERS: bool = os.getenv("KALSHI_ALLOW_PROD_ORDERS", "").strip() in (
    "1",
    "true",
    "yes",
    "on",
)

# Notional = |contracts × price| in dollars per API contract.
MAX_NOTIONAL_PER_ORDER_USD: float = float(
    os.getenv("KALSHI_MAX_NOTIONAL_PER_ORDER_USD", "1.00")
)
MAX_TOTAL_OPEN_NOTIONAL_USD: float = float(
    os.getenv("KALSHI_MAX_TOTAL_OPEN_NOTIONAL_USD", "3.00")
)
MAX_POSITION_ABS_CONTRACTS: float = float(
    os.getenv("KALSHI_MAX_POSITION_ABS_CONTRACTS", "3")
)


def _credential_status_line() -> str:
    try:
        from credentials.env_credentials import resolve_credentials

        _id, _b64, source = resolve_credentials(ENV)
        return f"credentials from {source} (key …{_id[-8:]})" if _id else f"credentials from {source}"
    except Exception as exc:
        return f"credentials not loaded: {exc}"


def _print_startup_banner() -> None:
    mode = "production" if IS_PRODUCTION else "demo"
    print(f"[CONFIG] env={mode}")
    print(f"[CONFIG] margin_rest_base={MARGIN_REST_BASE}")
    print(f"[CONFIG] {_credential_status_line()}")


_print_startup_banner()
