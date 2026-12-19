"""Classify quiet / tight / shock from snapshot fields."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from energy.data.snapshot import MarketSnapshot

SHOCK_KEYWORDS = (
    "hormuz",
    "iran",
    "tanker",
    "attack",
    "missile",
    "blockade",
    "opec emergency",
    "spr release",
    "force majeure",
)
SPREAD_CONFIRM = 8.0
SPREAD_WIDEN = 1.5


@dataclass(frozen=True)
class RegimeState:
    name: str
    shock: bool
    tight: bool
    brent_wti: float | None
    brent_change: float | None
    inventory_wow: float | None
    news_shock_hits: int
    reasons: tuple[str, ...]
    spread_change: float | None = None
    spread_confirming: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def detect_regime(snapshot: MarketSnapshot) -> RegimeState:
    reasons: list[str] = []
    brent = _price(snapshot.brent, snapshot.venue_quotes.get("BRENT"))
    wti = _price(snapshot.wti, snapshot.venue_quotes.get("WTI"))
    spread = None if brent is None or wti is None else round(brent - wti, 4)
    brent_change = None
    if snapshot.brent and snapshot.brent.get("change") is not None:
        brent_change = float(snapshot.brent["change"])
    wti_change = None
    if snapshot.wti and snapshot.wti.get("change") is not None:
        wti_change = float(snapshot.wti["change"])
    spread_change = None
    if brent_change is not None and wti_change is not None:
        spread_change = round(brent_change - wti_change, 4)

    inventory_wow = None
    crude = (snapshot.inventories or {}).get("series", {}).get("us_crude_ex_spr", {})
    if crude.get("wow_change") is not None:
        inventory_wow = float(crude["wow_change"])

    headlines = (snapshot.news or {}).get("articles") or []
    shock_hits = 0
    for article in headlines:
        title = str(article.get("title") or "").lower()
        if any(word in title for word in SHOCK_KEYWORDS):
            shock_hits += 1

    shock = False
    if brent_change is not None and abs(brent_change) >= 3.0:
        shock = True
        reasons.append(f"brent daily change {brent_change:.2f} >= 3")
    if shock_hits >= 2:
        shock = True
        reasons.append(f"{shock_hits} shock headlines")

    # Phase 1: Brent-WTI confirmed the grind. US stocks did not.
    spread_confirming = False
    if spread is not None and spread >= SPREAD_CONFIRM:
        spread_confirming = True
        reasons.append(f"Brent-WTI {spread:.2f} wide")
    elif (
        spread is not None
        and spread >= 6.0
        and spread_change is not None
        and spread_change >= SPREAD_WIDEN
    ):
        spread_confirming = True
        reasons.append(f"Brent-WTI widened {spread_change:.2f} to {spread:.2f}")
    if inventory_wow is not None:
        reasons.append(f"US crude wow {inventory_wow:.0f} kbbl; not Gulf confirmation")

    tight = spread_confirming

    if shock:
        name = "shock"
    elif tight:
        name = "tight"
    else:
        name = "quiet"
        reasons.append("no shock or Brent-WTI confirmation")

    return RegimeState(
        name=name,
        shock=shock,
        tight=tight,
        brent_wti=spread,
        brent_change=brent_change,
        inventory_wow=inventory_wow,
        news_shock_hits=shock_hits,
        reasons=tuple(reasons),
        spread_change=spread_change,
        spread_confirming=spread_confirming,
    )


def _price(fred_block: dict[str, Any] | None, quote: dict[str, Any] | None) -> float | None:
    if fred_block and fred_block.get("value") is not None:
        return float(fred_block["value"])
    raw = None
    if quote and quote.get("mid") is not None:
        raw = float(quote["mid"])
    elif quote and quote.get("last") is not None:
        raw = float(quote["last"])
    if raw is None:
        return None
    # Kalshi energy quotes are dollars per API contract (0.01 barrel).
    if raw < 5:
        return raw / 0.01
    return raw
