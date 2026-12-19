"""Headline tagging. Keyword baseline; optional LLM later."""

from __future__ import annotations

from typing import Any

TAGS = {
    "supply": ("output", "production", "opec", "spare", "outage", "spr"),
    "freight": ("tanker", "freight", "hormuz", "red sea", "insurance", "vlcc"),
    "geopolitics": ("iran", "attack", "sanction", "war", "missile", "blockade"),
    "inventory": ("inventory", "stockpile", "cushing", "eia", "api"),
    "demand": ("demand", "refinery", "china", "recession"),
}


def tag_headline(title: str) -> list[str]:
    text = title.lower()
    hits = [tag for tag, words in TAGS.items() if any(word in text for word in words)]
    return hits or ["noise"]


def tag_articles(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    tagged = []
    for article in articles:
        item = dict(article)
        item["tags"] = tag_headline(str(article.get("title") or ""))
        tagged.append(item)
    return tagged
