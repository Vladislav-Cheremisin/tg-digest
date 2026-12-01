"""Reddit via public Atom feeds.

JSON endpoints reject datacenter IPs far more often than the .rss ones, so we
use RSS and treat any failure as "no data".
"""

from __future__ import annotations

import feedparser

from ..model import Item
from ..utils import http_get, log, struct_to_dt


def collect(subreddits: list[str], per_sub: int = 12, timeframe: str = "day") -> list[Item]:
    items: list[Item] = []
    for sub in subreddits:
        url = f"https://www.reddit.com/r/{sub}/top/.rss"
        try:
            resp = http_get(
                url,
                params={"t": timeframe, "limit": per_sub},
                retries=2,
                timeout=20,
                headers={"Accept": "application/atom+xml, application/rss+xml, */*"},
            )
            parsed = feedparser.parse(resp.content)
        except Exception as exc:  # noqa: BLE001
            log.warning("reddit: r/%s -> %s", sub, exc)
            continue

        count = 0
        for entry in parsed.entries[:per_sub]:
            link = entry.get("link") or ""
            title = (entry.get("title") or "").strip()
            if not link or not title:
                continue
            items.append(
                Item(
                    title=title,
                    url=link,
                    source=f"r/{sub}",
                    summary=(entry.get("summary") or "")[:400],
                    published=struct_to_dt(
                        entry.get("published_parsed") or entry.get("updated_parsed")
                    ),
                )
            )
            count += 1
        log.info("reddit: r/%s -> %d", sub, count)
    return items
