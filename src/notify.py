"""Small bridge between bot state and Telegram credentials."""

from __future__ import annotations

from . import telegram
from .config import telegram_creds


def prepare(state, dry_run: bool) -> tuple[str, str]:
    """Return (token, chat_id), resolving AUTO on first use and caching it."""
    if dry_run:
        return "", ""
    token, chat_id = telegram_creds()
    chat_id = telegram.ensure_chat_id(token, chat_id, state.data.get("chat_id", ""))
    state.data["chat_id"] = chat_id
    return token, chat_id
