"""npm download statistics — an objective signal of what the market is adopting."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from ..utils import http_json, log

API = "https://api.npmjs.org/downloads/point/{start}:{end}/{package}"


def _downloads(package: str, start, end) -> int:
    try:
        data = http_json(API.format(start=start, end=end, package=package), retries=1, timeout=20)
        return int(data.get("downloads") or 0)
    except Exception as exc:  # noqa: BLE001
        log.debug("npm: %s -> %s", package, exc)
        return 0


def last_week(package: str) -> int:
    """Скачивания за последнюю неделю — быстрый прокси спроса."""
    end = datetime.now(timezone.utc).date() - timedelta(days=1)
    start = end - timedelta(days=6)
    return _downloads(package, start, end)


def growth(packages: list[str], days: int = 7) -> list[dict]:
    """Week-over-week change in downloads for each package."""
    end = datetime.now(timezone.utc).date() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days - 1)

    rows: list[dict] = []
    for package in packages:
        current = _downloads(package, start, end)
        previous = _downloads(package, prev_start, prev_end)
        if not current and not previous:
            continue
        delta = 0.0
        if previous:
            delta = round((current - previous) / previous * 100, 1)
        rows.append(
            {
                "package": package,
                "current": current,
                "previous": previous,
                "delta_pct": delta,
            }
        )
        time.sleep(0.05)

    # A single week is noisy: holidays and releases move the whole ecosystem at
    # once. Ranking by deviation from the median separates signal from drift.
    if rows:
        deltas = sorted(row["delta_pct"] for row in rows)
        median = deltas[len(deltas) // 2]
        for row in rows:
            row["rel_pct"] = round(row["delta_pct"] - median, 1)
        rows.sort(key=lambda row: row["rel_pct"], reverse=True)

    log.info("npm: %d packages measured", len(rows))
    return rows
