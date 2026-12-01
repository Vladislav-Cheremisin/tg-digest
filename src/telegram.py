"""Telegram delivery: text, single photo, or an album (cover + source image)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import requests

from .utils import log

API = "https://api.telegram.org/bot{token}/{method}"
CAPTION_LIMIT = 980


def _api(token: str, method: str, *, data: dict | None = None,
         files: dict | None = None, timeout: int = 90):
    url = API.format(token=token, method=method)
    last = ""
    for attempt in range(4):
        try:
            resp = requests.post(url, data=data, files=files, timeout=timeout)
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {exc}"
            time.sleep(2 * (attempt + 1))
            continue

        try:
            payload = resp.json()
        except ValueError:
            payload = {"ok": False, "description": resp.text[:300]}

        if resp.status_code == 429:
            wait = int(payload.get("parameters", {}).get("retry_after", 5))
            log.warning("telegram: rate limited, waiting %ss", wait)
            time.sleep(wait + 1)
            continue
        if not payload.get("ok"):
            last = f"{method}: {payload.get('description')} (HTTP {resp.status_code})"
            if resp.status_code >= 500:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(last)
        return payload.get("result")

    raise RuntimeError(f"telegram {method} failed: {last}")


def ensure_chat_id(token: str, chat_id: str, cached: str = "") -> str:
    """Resolve ``AUTO`` by asking Telegram who wrote to the bot most recently.

    Lets the project work without anyone hunting for a numeric chat id by hand.
    The result is cached in the bot state, so getUpdates is called at most once.
    """
    chat_id = (chat_id or "").strip()
    if chat_id and chat_id.upper() != "AUTO":
        return chat_id
    if cached:
        log.info("telegram: using cached chat_id %s", cached)
        return cached

    try:
        updates = _api(token, "getUpdates", data={"timeout": 0, "limit": 100})
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"TG_CHAT_ID=AUTO, но getUpdates не сработал: {exc}") from exc

    found: list[str] = []
    for update in updates or []:
        for kind in ("message", "channel_post", "my_chat_member", "edited_message"):
            chat = (update.get(kind) or {}).get("chat") or {}
            if chat.get("id"):
                found.append(str(chat["id"]))

    if not found:
        raise RuntimeError(
            "TG_CHAT_ID=AUTO: боту ещё никто не писал. Напиши ему /start в Telegram."
        )
    log.info("telegram: resolved chat_id %s", found[-1])
    return found[-1]


def send_message(token: str, chat_id: str, text: str) -> dict:
    return _api(
        token,
        "sendMessage",
        data={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "link_preview_options": json.dumps({"is_disabled": True}),
            "disable_notification": "false",
        },
    )


def _photo(token: str, chat_id: str, path: Path, caption: str = "") -> dict:
    data = {"chat_id": chat_id}
    if caption:
        data["caption"] = caption
        data["parse_mode"] = "HTML"
    with path.open("rb") as handle:
        return _api(
            token,
            "sendPhoto",
            data=data,
            files={"photo": (path.name, handle.read(), "image/jpeg")},
        )


def _album(token: str, chat_id: str, paths: list[Path], caption: str = "") -> dict:
    media = []
    files = {}
    for index, path in enumerate(paths[:10]):
        key = f"photo{index}"
        entry = {"type": "photo", "media": f"attach://{key}"}
        if index == 0 and caption:
            entry["caption"] = caption
            entry["parse_mode"] = "HTML"
        media.append(entry)
        files[key] = (path.name, path.read_bytes(), "image/jpeg")
    return _api(
        token,
        "sendMediaGroup",
        data={"chat_id": chat_id, "media": json.dumps(media)},
        files=files,
    )


def send_post(token: str, chat_id: str, text: str, images: list[Path] | None = None) -> None:
    """Deliver to one or more chats.

    ``chat_id`` may be a comma-separated list ("123, -1001234567890"), so a bot
    can post to your private chat, your wife's chat and a channel at once.
    """
    targets = [chunk.strip() for chunk in str(chat_id).split(",") if chunk.strip()]
    if not targets:
        raise RuntimeError("telegram: TG_CHAT_ID is empty")

    for target in targets:
        _send_single(token, target, text, images)
        log.info("telegram: delivered to %s", target)


def _send_single(token: str, chat_id: str, text: str, images: list[Path] | None = None) -> None:
    """One logical post: photo(s) with caption when it fits, otherwise album + text."""
    images = [Path(p) for p in (images or []) if p and Path(p).exists()]

    if not images:
        send_message(token, chat_id, text)
        log.info("telegram: sent text message (%d chars)", len(text))
        return

    if len(text) <= CAPTION_LIMIT:
        if len(images) == 1:
            _photo(token, chat_id, images[0], text)
        else:
            _album(token, chat_id, images, text)
        log.info("telegram: sent %d photo(s) with caption (%d chars)", len(images), len(text))
        return

    # A media group needs 2+ items, so a single photo goes as a plain photo.
    if len(images) == 1:
        _photo(token, chat_id, images[0])
    else:
        _album(token, chat_id, images)
    send_message(token, chat_id, text)
    log.info("telegram: sent %d photo(s) + text message (%d chars)", len(images), len(text))
