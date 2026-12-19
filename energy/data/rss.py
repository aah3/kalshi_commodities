"""Public RSS headline ingest. No API key."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote_plus

from energy.data.http import cached_text

FEEDS = {
    "eia_today": "https://www.eia.gov/rss/todayinenergy.xml",
    "bbc_middle_east": "https://feeds.bbci.co.uk/news/world/middle_east/rss.xml",
    "google_hormuz": (
        "https://news.google.com/rss/search?q="
        + quote_plus("Hormuz oil OR Iran crude")
        + "&hl=en-US&gl=US&ceid=US:en"
    ),
}


def parse_rss(xml_text: str, *, source: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text)
    items: list[dict[str, Any]] = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        published = (item.findtext("pubDate") or item.findtext("published") or "").strip()
        if not title:
            continue
        items.append(
            {
                "title": title,
                "url": link,
                "published": published,
                "source": source,
            }
        )
    return items


def latest_rss(*, refresh: bool = False) -> dict[str, Any]:
    articles: list[dict[str, Any]] = []
    errors: list[str] = []
    for name, url in FEEDS.items():
        try:
            xml_text = cached_text(url, max_age=1800, refresh=refresh)
            articles.extend(parse_rss(xml_text, source=name))
        except Exception as exc:  # noqa: BLE001 — one feed must not kill ingest
            errors.append(f"{name}: {exc}")
    return {
        "available": bool(articles),
        "articles": articles,
        "errors": errors,
    }
