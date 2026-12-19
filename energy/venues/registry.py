"""Venue registry. Default is Kalshi."""

from __future__ import annotations

from energy.settings import DEFAULT_VENUE
from energy.venues.base import Venue
from energy.venues.kalshi import KalshiVenue
from energy.venues.paper import PaperVenue

_FACTORIES = {
    "kalshi": KalshiVenue,
    "paper": PaperVenue,
}


def list_venues() -> list[str]:
    return sorted(_FACTORIES)


def get_venue(name: str | None = None) -> Venue:
    key = (name or DEFAULT_VENUE).strip().lower()
    if key not in _FACTORIES:
        known = ", ".join(list_venues())
        raise ValueError(f"unknown venue {key!r}; choose from: {known}")
    return _FACTORIES[key]()
