"""RSS/Atom collector."""

from __future__ import annotations

import re

import feedparser

from ..model import Item
from ..utils import http_get, log, strip_html, struct_to_dt

_IMG_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)


def _entry_image(entry) -> str:
    for key in ("media_content", "media_thumbnail"):
        for media in entry.get(key) or []:
            if isinstance(media, dict) and media.get("url"):
                return media["url"]
    for enclosure in entry.get("enclosures") or []:
        if "image" in (enclosure.get("type") or ""):
            return enclosure.get("href", "")
    match = _IMG_RE.search(entry.get("summary") or "")
    return match.group(1) if match else ""


def collect(feeds: list[dict], per_feed: int = 6) -> list[Item]:
    items: list[Item] = []
    for feed in feeds:
        name = feed.get("name") or feed["url"]
        try:
            resp = http_get(
                feed["url"],
                retries=2,
                timeout=20,
                headers={
                    "Accept": "application/rss+xml, application/atom+xml, "
                              "application/xml;q=0.9, */*;q=0.8"
                },
            )
            parsed = feedparser.parse(resp.content)
        except Exception as exc:  # noqa: BLE001
            log.warning("rss: %s -> %s", name, exc)
            continue

        for entry in parsed.entries[:per_feed]:
            link = entry.get("link") or ""
            title = strip_html(entry.get("title") or "")
            if not title or not link:
                continue
            summary = strip_html(entry.get("summary") or entry.get("description") or "")
            items.append(
                Item(
                    title=title,
                    url=link,
                    source=name,
                    summary=summary[:600],
                    published=struct_to_dt(
                        entry.get("published_parsed") or entry.get("updated_parsed")
                    ),
                    image_url=_entry_image(entry),
                )
            )
        log.info("rss: %s -> %d", name, min(len(parsed.entries), per_feed))
    return items
