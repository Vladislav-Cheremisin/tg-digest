"""YouTube search without an API key (parses ytInitialData).

Freshness matters: a course from 2019 is worse than useless for a market that
moves every month. Results are filtered by upload date and then ranked by views,
so we get a popular *and* recent video instead of just the most popular one.
"""

from __future__ import annotations

import json
import re

from ..utils import http_get, log

_YT_INITIAL = re.compile(r"ytInitialData\s*=\s*(\{.+?\});</script>", re.DOTALL)
# YouTube пишет то «7 years ago», то «7y ago», поэтому ловим оба варианта.
_AGE_RE = re.compile(
    r"(\d+)\s*(months?|month|mths?|mth|mo|years?|year|yrs?|yr|y|"
    r"weeks?|week|w|days?|day|d|hours?|hour|hrs?|hr|h|"
    r"minutes?|minute|mins?|min|m|seconds?|second|secs?|sec|s)\s*ago",
    re.IGNORECASE,
)
_VIEWS_RE = re.compile(r"([\d.,]+)\s*([KMB]?)", re.IGNORECASE)

_UNIT_MONTHS = {
    "s": 0, "sec": 0, "second": 0,
    "m": 0, "min": 0, "minute": 0,
    "h": 0, "hr": 0, "hour": 0,
    "d": 0, "day": 0,
    "w": 0, "week": 0,
    "mo": 1, "mth": 1, "month": 1,
    "y": 12, "yr": 12, "year": 12,
}


def _walk(node, key: str):
    if isinstance(node, dict):
        for name, value in node.items():
            if name == key:
                yield value
            else:
                yield from _walk(value, key)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value, key)


def _seconds(length: str) -> int:
    parts = [int(p) for p in re.findall(r"\d+", length or "")][-3:]
    total = 0
    for part in parts:
        total = total * 60 + part
    return total


def _age_months(text: str) -> int | None:
    match = _AGE_RE.search(text or "")
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2).lower().rstrip("s")
    return amount * _UNIT_MONTHS.get(unit, 0)


def _views(text: str) -> int:
    match = _VIEWS_RE.search(text or "")
    if not match:
        return 0
    try:
        number = float(match.group(1).replace(",", ""))
    except ValueError:
        return 0
    multiplier = {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[
        match.group(2).upper()
    ]
    return int(number * multiplier)


def search_videos(
    query: str,
    min_minutes: int = 8,
    limit: int = 3,
    max_age_months: int = 18,
) -> list[dict]:
    try:
        resp = http_get(
            "https://www.youtube.com/results",
            params={
                "search_query": query,
                "sp": "EgIQAQ%3D%3D",  # только видео, без плейлистов и каналов
                "hl": "en",            # англоязычные подписи вроде «2 years ago»
            },
            retries=1,
            timeout=30,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("youtube: %s -> %s", query, exc)
        return []

    match = _YT_INITIAL.search(resp.text)
    if not match:
        log.warning("youtube: no ytInitialData for %s", query)
        return []

    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError:
        return []

    candidates: list[dict] = []
    seen: set[str] = set()
    for video in _walk(data, "videoRenderer"):
        video_id = video.get("videoId")
        if not video_id or video_id in seen:
            continue
        title = "".join(run.get("text", "") for run in video.get("title", {}).get("runs", []))
        if not title:
            continue
        length = video.get("lengthText", {}).get("simpleText", "")
        if length and _seconds(length) < min_minutes * 60:
            continue

        published = video.get("publishedTimeText", {}).get("simpleText", "")
        age = _age_months(published)
        views_text = video.get("viewCountText", {}).get("simpleText", "")

        seen.add(video_id)
        candidates.append(
            {
                "title": title,
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "channel": "".join(
                    run.get("text", "")
                    for run in video.get("ownerText", {}).get("runs", [])
                ),
                "length": length,
                "views": views_text,
                "views_count": _views(views_text),
                "age_months": age,
                "published": published,
            }
        )

    fresh = [
        item for item in candidates
        if item["age_months"] is None or item["age_months"] <= max_age_months
    ]
    if not fresh:
        log.warning("youtube: %s -> nothing fresh, falling back", query)
        fresh = candidates

    fresh.sort(key=lambda item: item["views_count"], reverse=True)
    result = fresh[:limit]
    for item in result:
        log.info(
            "youtube: %s -> %s (%s, %s views)",
            query, item["title"][:60], item["published"] or "?", item["views"] or "?",
        )
    return result
