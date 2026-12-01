"""Habr Career vacancies via the public RSS feed (hh.ru blocks datacenter IPs)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import feedparser

from ..utils import http_get, log, strip_html, struct_to_dt

_SALARY_RE = re.compile(r"(\d{2,3})[\s\u00a0]?(\d{3})")


def _salary(text: str) -> int:
    numbers = []
    for high, low in _SALARY_RE.findall(text or ""):
        numbers.append(int(high) * 1000 + int(low))
    return max(numbers) if numbers else 0


def vacancies(query: str, limit: int = 25) -> list[dict]:
    url = f"https://career.habr.com/vacancies/rss?q={quote(query)}"
    try:
        resp = http_get(url, retries=2, timeout=25)
        parsed = feedparser.parse(resp.content)
    except Exception as exc:  # noqa: BLE001
        log.warning("habr career: %s -> %s", query, exc)
        return []

    rows: list[dict] = []
    for entry in parsed.entries[:limit]:
        title = strip_html(entry.get("title") or "")
        if not title:
            continue
        description = strip_html(entry.get("summary") or entry.get("description") or "")
        rows.append(
            {
                "title": title,
                "url": entry.get("link") or "",
                "salary": _salary(f"{title} {description}"),
                "published": struct_to_dt(entry.get("published_parsed")),
                "text": description[:400],
            }
        )
    log.info("habr career: %s -> %d vacancies", query, len(rows))
    return rows


def market_snapshot(queries: list[str], hours: int = 36) -> dict:
    """Fresh vacancies per query — the basis for week-over-week comparison.

    The RSS feed always returns the same page size, so the total count carries
    no signal. What does carry signal is how many of those were published in the
    last day or two.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    snapshot: dict[str, dict] = {}
    for query in queries:
        rows = vacancies(query, limit=30)
        fresh = [r for r in rows if r["published"] and r["published"] >= cutoff]
        salaries = [r["salary"] for r in fresh if r["salary"]]
        snapshot[query] = {
            "fresh": len(fresh),
            "total_page": len(rows),
            "median_salary": sorted(salaries)[len(salaries) // 2] if salaries else 0,
            "titles": [r["title"] for r in (fresh or rows)[:5]],
        }
    return snapshot
