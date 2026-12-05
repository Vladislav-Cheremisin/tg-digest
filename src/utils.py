"""Small helpers shared by collectors and bots."""

from __future__ import annotations

import hashlib
import logging
import re
import time
from datetime import datetime, timedelta, timezone

import requests

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DEFAULT_TIMEOUT = 25
MSK = timezone(timedelta(hours=3))

log = logging.getLogger("tgdigest")


def http_get(
    url: str,
    params: dict | None = None,
    headers: dict | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    retries: int = 3,
    backoff: float = 1.5,
) -> requests.Response:
    """GET with retries. Collectors call this and swallow their own errors."""
    hdrs = {
        "User-Agent": USER_AGENT,
        "Accept-Language": "en-US,en;q=0.9,ru;q=0.8",
    }
    if headers:
        hdrs.update(headers)

    last_error = ""
    for attempt in range(retries):
        try:
            resp = requests.get(url, params=params, headers=hdrs, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504):
                last_error = f"HTTP {resp.status_code}"
                time.sleep(backoff * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp
        except Exception as exc:  # noqa: BLE001 - network is unreliable by nature
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(backoff * (attempt + 1))

    raise RuntimeError(f"GET {url} failed: {last_error}")


def http_json(url: str, **kwargs) -> dict | list:
    return http_get(url, **kwargs).json()


def requests_post(
    url: str,
    json: dict | None = None,
    headers: dict | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    retries: int = 2,
) -> dict:
    """POST returning parsed JSON, with the same defensive retry policy."""
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)

    last_error = ""
    for attempt in range(retries):
        try:
            resp = requests.post(url, json=json, headers=hdrs, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504):
                last_error = f"HTTP {resp.status_code}"
                time.sleep(1.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(1.5 * (attempt + 1))

    raise RuntimeError(f"POST {url} failed: {last_error}")


def sha1(text: str) -> str:
    return hashlib.sha1(text.strip().lower().encode("utf-8")).hexdigest()[:16]


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def strip_html(text: str) -> str:
    if not text:
        return ""
    return _WS_RE.sub(" ", _TAG_RE.sub(" ", text)).strip()


def truncate(text: str, limit: int, ellipsis: str = "…") -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rstrip()
    space = cut.rfind(" ")
    if space > limit * 0.6:
        cut = cut[:space]
    return cut + ellipsis


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def today_msk() -> str:
    return now_utc().astimezone(MSK).strftime("%Y-%m-%d")


def msk_hour() -> int:
    return now_utc().astimezone(MSK).hour


def human_date_msk() -> str:
    months = (
        "января февраля марта апреля мая июня июля августа сентября "
        "октября ноября декабря"
    ).split()
    d = now_utc().astimezone(MSK)
    return f"{d.day} {months[d.month - 1]}"


def struct_to_dt(struct) -> datetime | None:
    """feedparser struct_time -> aware datetime (UTC)."""
    if not struct:
        return None
    try:
        return datetime(*struct[:6], tzinfo=timezone.utc)
    except Exception:  # noqa: BLE001
        return None


_OG_RE = re.compile(
    r'<meta[^>]+(?:property|name)=["\']og:image["\'][^>]*content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)


def fetch_og_image(url: str) -> str:
    """Best-effort og:image for a page. Returns "" on any problem."""
    if not url or not url.startswith("http"):
        return ""
    try:
        resp = http_get(url, retries=1, timeout=15)
        match = _OG_RE.search(resp.text[:200_000])
        if match:
            img = match.group(1).strip()
            if img.startswith("//"):
                img = "https:" + img
            return img if img.startswith("http") else ""
    except Exception as exc:  # noqa: BLE001
        log.debug("og:image failed for %s: %s", url, exc)
    return ""
