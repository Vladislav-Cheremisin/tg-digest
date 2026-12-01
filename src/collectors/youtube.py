"""YouTube search without an API key (parses ytInitialData)."""

from __future__ import annotations

import json
import re

from ..utils import http_get, log

_YT_INITIAL = re.compile(r"ytInitialData\s*=\s*(\{.+?\});</script>", re.DOTALL)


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


def search_videos(query: str, min_minutes: int = 8, limit: int = 3) -> list[dict]:
    try:
        resp = http_get(
            "https://www.youtube.com/results",
            params={"search_query": query, "sp": "EgIQAQ%3D%3D"},  # filter: videos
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

    results: list[dict] = []
    seen: set[str] = set()
    for video in _walk(data, "videoRenderer"):
        video_id = video.get("videoId")
        if not video_id or video_id in seen:
            continue
        title = "".join(run.get("text", "") for run in video.get("title", {}).get("runs", []))
        length = video.get("lengthText", {}).get("simpleText", "")
        channel = "".join(
            run.get("text", "")
            for run in video.get("ownerText", {}).get("runs", [])
        )
        views = video.get("viewCountText", {}).get("simpleText", "")
        if not title:
            continue
        if length and _seconds(length) < min_minutes * 60:
            continue
        seen.add(video_id)
        results.append(
            {
                "title": title,
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "channel": channel,
                "length": length,
                "views": views,
            }
        )
        if len(results) >= limit:
            break

    log.info("youtube: %s -> %d videos", query, len(results))
    return results
