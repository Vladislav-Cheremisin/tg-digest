"""Printables (public GraphQL, no key): what people actually print and like."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..utils import log, requests_post

GRAPHQL = "https://api.printables.com/graphql/"

QUERY = """
query Search($q: String!, $limit: Int!) {
  searchPrints2(query: $q, limit: $limit) {
    items { id name slug likesCount downloadCount datePublished }
  }
}
"""

HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "Origin": "https://www.printables.com",
    "Referer": "https://www.printables.com/",
}


def search(query: str, limit: int = 30) -> list[dict]:
    try:
        data = requests_post(
            GRAPHQL,
            json={"query": QUERY, "variables": {"q": query, "limit": limit}},
            headers=HEADERS,
            timeout=30,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("printables: %s -> %s", query, exc)
        return []

    items = ((data or {}).get("data") or {}).get("searchPrints2", {}).get("items", [])
    models = []
    for item in items:
        published = item.get("datePublished") or ""
        models.append(
            {
                "id": item.get("id"),
                "name": item.get("name", ""),
                "url": f"https://www.printables.com/model/{item.get('id')}",
                "likes": item.get("likesCount") or 0,
                "downloads": item.get("downloadCount") or 0,
                "published": published[:10],
            }
        )
    log.info("printables: %s -> %d models", query, len(models))
    return models


def popular(topics: list[str], days: int = 120, limit: int = 12) -> list[dict]:
    """Recent models with the most likes across a set of topic queries."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    unique: dict[str, dict] = {}
    for topic in topics:
        for model in search(topic, limit=30):
            if model["published"] and model["published"] < since:
                continue
            unique[model["url"]] = model

    ranked = sorted(unique.values(), key=lambda m: (m["likes"], m["downloads"]), reverse=True)
    return ranked[:limit]
