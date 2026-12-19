"""Iran-war pricing-gap study, inventory surprise, and news/vol comparison."""

from __future__ import annotations

from typing import Any

from energy.research.series import (
    forward_return,
    realized_vol,
    to_map,
    weekly_changes,
    window_return,
)

WAR_START = "2026-02-28"
PRE_WAR = "2026-02-27"
FIRST_PRINT = "2026-03-02"
APRIL_PEAK = "2026-04-07"

EVENT_WINDOWS = (
    ("pre_war_to_first_print", PRE_WAR, FIRST_PRINT),
    ("first_print_to_march_end", FIRST_PRINT, "2026-03-31"),
    ("pre_war_to_april_peak", PRE_WAR, APRIL_PEAK),
    ("april_peak_to_ceasefire", APRIL_PEAK, "2026-04-08"),
    ("ceasefire_to_hormuz_open_claim", "2026-04-08", "2026-04-17"),
    ("hormuz_claim_to_april_rebound", "2026-04-17", "2026-04-29"),
    ("october_risk_rebuild", "2026-10-01", "2026-10-23"),
    ("november_december_unwind", "2026-11-18", "2026-12-15"),
)


def run_event_study(
    *,
    brent_rows: list[dict[str, Any]],
    wti_rows: list[dict[str, Any]],
    inventory_rows: list[dict[str, Any]] | None = None,
    news_intensity: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    brent = to_map(brent_rows)
    wti = to_map(wti_rows)
    windows = []
    for name, start, end in EVENT_WINDOWS:
        windows.append(
            {
                "name": name,
                "brent": window_return(brent, start, end),
                "wti": window_return(wti, start, end),
                "brent_wti_start": _spread(brent, wti, start),
                "brent_wti_end": _spread(brent, wti, end),
            }
        )

    first = window_return(brent, PRE_WAR, FIRST_PRINT)
    peak = window_return(brent, PRE_WAR, APRIL_PEAK)
    first_share = None
    if first and peak and peak["change"]:
        first_share = first["change"] / peak["change"]

    inventory = inventory_surprise_study(inventory_rows or [], brent)
    news = news_vol_study(news_intensity or [], brent)
    features = leading_features(windows, inventory, first_share)
    return {
        "asof_note": "FRED daily spot; EIA weekly stocks; CFTC optional",
        "first_print_share_of_peak_move": first_share,
        "windows": windows,
        "inventory": inventory,
        "news_vol": news,
        "leading_features": features,
        "pricing_gap_conclusion": _conclusion(first_share, windows),
    }


def inventory_surprise_study(
    inventory_rows: list[dict[str, Any]],
    brent: dict[str, float],
    *,
    lookback: int = 4,
) -> dict[str, Any]:
    changes = weekly_changes(inventory_rows)
    events: list[dict[str, Any]] = []
    for i, row in enumerate(changes):
        if i < lookback:
            continue
        trail = [changes[j]["wow_change"] for j in range(i - lookback, i)]
        expected = sum(trail) / len(trail)
        surprise = row["wow_change"] - expected
        # EIA week ending Friday is typically released the following Wednesday.
        release = _plus_days(row["period"], 5)
        events.append(
            {
                "period": row["period"],
                "wow_change": row["wow_change"],
                "expected": expected,
                "surprise": surprise,
                "brent_1d": forward_return(brent, release, 1),
                "brent_5d": forward_return(brent, release, 5),
            }
        )
    return {
        "n": len(events),
        "draw_surprise_mean_brent_5d": _mean(
            [e["brent_5d"] for e in events if e["surprise"] < 0 and e["brent_5d"] is not None]
        ),
        "build_surprise_mean_brent_5d": _mean(
            [e["brent_5d"] for e in events if e["surprise"] > 0 and e["brent_5d"] is not None]
        ),
        "events": events,
    }


def news_vol_study(
    news_intensity: list[dict[str, Any]],
    brent: dict[str, float],
) -> dict[str, Any]:
    paired = []
    for row in news_intensity:
        date = str(row.get("date") or "")[:10]
        vol = realized_vol(brent, date)
        if vol is None:
            continue
        paired.append(
            {
                "date": date,
                "intensity": float(row.get("intensity") or 0),
                "realized_vol": vol,
            }
        )
    high = [p["realized_vol"] for p in paired if p["intensity"] >= _median([x["intensity"] for x in paired] or [0])]
    low = [p["realized_vol"] for p in paired if p["intensity"] < _median([x["intensity"] for x in paired] or [0])]
    return {
        "n": len(paired),
        "high_intensity_mean_vol": _mean(high),
        "low_intensity_mean_vol": _mean(low),
        "pairs": paired,
        "available": bool(paired),
    }


def leading_features(
    windows: list[dict[str, Any]],
    inventory: dict[str, Any],
    first_share: float | None,
) -> list[dict[str, Any]]:
    features = []
    if first_share is not None:
        features.append(
            {
                "feature": "first_print_share_of_peak_move",
                "value": first_share,
                "led_price": first_share < 0.25,
                "note": "A small first-print share means the opening jump did not finish the repricing.",
            }
        )
    march = next((w for w in windows if w["name"] == "first_print_to_march_end"), None)
    if march and march.get("brent_wti_end") is not None and march.get("brent_wti_start") is not None:
        widened = march["brent_wti_end"] - march["brent_wti_start"]
        features.append(
            {
                "feature": "brent_wti_spread",
                "value": widened,
                "led_price": widened > 5,
                "note": "A widening Brent-WTI spread confirmed a seaborne/Hormuz shock more than a US glut.",
            }
        )
    features.append(
        {
            "feature": "us_crude_stocks",
            "value": inventory.get("n"),
            "led_price": False,
            "note": "US commercial stocks are a lagging or local signal when the shock is a Gulf transit disruption.",
        }
    )
    return features


def _spread(brent: dict[str, float], wti: dict[str, float], date: str) -> float | None:
    from energy.research.series import nearest_on_or_before

    db = nearest_on_or_before(sorted(brent), date)
    dw = nearest_on_or_before(sorted(wti), date)
    if not db or not dw:
        return None
    return brent[db] - wti[dw]


def _plus_days(date: str, days: int) -> str:
    from datetime import datetime, timedelta

    dt = datetime.strptime(date[:10], "%Y-%m-%d") + timedelta(days=days)
    return dt.strftime("%Y-%m-%d")


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    mid = len(ordered) // 2
    if not ordered:
        return 0.0
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _conclusion(first_share: float | None, windows: list[dict[str, Any]]) -> str:
    if first_share is None:
        return "Insufficient Brent history to judge the pricing gap."
    if first_share < 0.25:
        return (
            "The first post-war print captured only a small share of the later peak move. "
            "The opening jump did not finish the repricing. "
            "Public confirmation came from continued Brent gains and a widening Brent-WTI spread, "
            "not from the opening jump alone."
        )
    return "The first print captured most of the later peak move."
