"""Sleeves the router may select. Existing Kalshi research names are reused."""

from __future__ import annotations

SLEEVES = {
    "flat": {
        "horizon": "any",
        "edge": "survival",
        "existing_runner": None,
    },
    "funding_carry": {
        "horizon": "hours",
        "edge": "kalshi funding",
        "existing_runner": "funding_carry",
    },
    "brent_wti_spread": {
        "horizon": "hours_to_weeks",
        "edge": "atlantic arb / us exports",
        "existing_runner": "brent_wti_spread",
    },
    "slow_momentum": {
        "horizon": "days_to_weeks",
        "edge": "shock under-reaction",
        "existing_runner": "commodity_zscore",
    },
    "curve_carry": {
        "horizon": "days_to_weeks",
        "edge": "roll premium",
        "existing_runner": None,
    },
    "inventory_surprise": {
        "horizon": "1_to_5_days",
        "edge": "eia surprise vs trend",
        "existing_runner": None,
    },
}
