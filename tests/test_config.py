"""Config smoke tests (no network)."""

from __future__ import annotations

import importlib
import sys


def test_config_selects_demo_hosts(monkeypatch):
    monkeypatch.setenv("KALSHI_ENV", "demo")
    monkeypatch.setenv("KALSHI_DEMO_API_KEY_ID", "demo-id")
    monkeypatch.setenv("KALSHI_DEMO_PRIVATE_KEY_B64", "ZGVtbw==")
    sys.modules.pop("config", None)
    import config

    importlib.reload(config)
    assert config.ENV == "demo"
    assert "external-api.demo.kalshi.co" in config.MARGIN_REST_BASE
    assert config.MARGIN_REST_BASE.endswith("/margin/")
    assert "margin-ws.demo.kalshi.co" in config.MARGIN_WS_URL
    assert config.DB_PATH != "kalshi_bot_demo.db"
    assert "kalshi_bot" not in config.DB_PATH


def test_config_selects_prod_hosts(monkeypatch):
    monkeypatch.setenv("KALSHI_ENV", "production")
    monkeypatch.setenv("KALSHI_PROD_API_KEY_ID", "prod-id")
    monkeypatch.setenv("KALSHI_PROD_PRIVATE_KEY_B64", "cHJvZA==")
    sys.modules.pop("config", None)
    import config

    importlib.reload(config)
    assert config.IS_PRODUCTION
    assert config.MARGIN_REST_BASE.startswith("https://external-api.kalshi.com/")
    assert "kalshi_bot" not in config.DB_PATH


def test_energy_universe():
    import config

    assert config.ENERGY_TICKERS == (
        "KXWTIFUTURE",
        "KXBRENTFUTURE",
        "KXHHGASFUTURE",
        "KXRBOBFUTURE",
        "KXDIESELFUTURE",
    )
