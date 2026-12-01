"""Hacker News via the public Algolia API (no key needed)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..model import Item
from ..utils import http_json, log


def collect(
    queries: list[str],
    hours: int = 36,
    per_query: int = 12,
    min_points: int = 25,
) -> list[Item]:
    since = int((datetime.now(timezone.utc) - timedelta(hours=hours)).timestamp())
    seen_urls: set[str] = set()
    items: list[Item] = []

    for query in queries:
        try:
            data = http_json(
                "https://hn.algolia.com/api/v1/search",
                params={
                    "query": query,
                    "tags": "story",
                    "numericFilters": f"created_at_i>{since}",
                    "hitsPerPage": per_query,
                },
                retries=2,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("hn: %s -> %s", query, exc)
            continue

        for hit in data.get("hits", []):
            title = (hit.get("title") or "").strip()
            if not title:
                continue
            points = int(hit.get("points") or 0)
            if points < min_points:
                continue
            url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
            if url in seen_urls:
                continue
            seen_urls.add(url)
            created = hit.get("created_at_i")
            items.append(
                Item(
                    title=title,
                    url=url,
                    source="Hacker News",
                    summary=(hit.get("story_text") or "")[:400],
                    published=(
                        datetime.fromtimestamp(created, tz=timezone.utc) if created else None
                    ),
                    points=points,
                )
            )
        log.info("hn: %s -> %d", query, len(data.get("hits", [])))

    return items
