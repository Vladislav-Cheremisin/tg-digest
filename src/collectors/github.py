"""GitHub search: самые звёздные репозитории по заданному запросу."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from ..utils import http_json, log

API = "https://api.github.com/search/repositories"

# У поиска GitHub лимит 10 запросов в минуту без токена.
_LAST_CALL = 0.0


def _throttle() -> None:
    global _LAST_CALL
    wait = 6.0 - (time.monotonic() - _LAST_CALL)
    if wait > 0:
        time.sleep(wait)
    _LAST_CALL = time.monotonic()


def top_repos(
    query: str,
    min_stars: int = 2000,
    days: int = 240,
    limit: int = 10,
) -> list[dict]:
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    full_query = f"{query} stars:>={min_stars} pushed:>={since} archived:false"
    _throttle()
    try:
        data = http_json(
            API,
            params={
                "q": full_query,
                "sort": "stars",
                "order": "desc",
                "per_page": limit,
            },
            retries=2,
            headers={"Accept": "application/vnd.github+json"},
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("github: %s -> %s", query, exc)
        return []

    repos = []
    for item in data.get("items", []):
        repos.append(
            {
                "name": item.get("name", ""),
                "full_name": item.get("full_name", ""),
                "url": item.get("html_url", ""),
                "description": (item.get("description") or "").strip(),
                "stars": item.get("stargazers_count", 0),
                "language": item.get("language") or "",
                "topics": item.get("topics") or [],
                "pushed_at": (item.get("pushed_at") or "")[:10],
            }
        )
    log.info("github: %s -> %d repos", query, len(repos))
    return repos
