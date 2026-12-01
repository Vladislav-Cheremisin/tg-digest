"""Diagnostics: are the tokens alive and can we find the chat to post into?

Runs inside GitHub Actions, because that is the only place where the secrets
exist. It never prints token values or numeric chat ids — only what is needed
to tell whether the wiring works.
"""

from __future__ import annotations

import os

import requests

BOTS = [
    ("AI models", "AI_BOT_TOKEN", "AI_BOT_CHAT"),
    ("Dev growth", "DEV_BOT_TOKEN", "DEV_BOT_CHAT"),
    ("Print trends", "PRINT_BOT_TOKEN", "PRINT_BOT_CHAT"),
]


def _api(token: str, method: str) -> dict:
    resp = requests.post(
        f"https://api.telegram.org/bot{token}/{method}",
        data={"timeout": 0, "limit": 100},
        timeout=30,
    )
    return resp.json()


def check_telegram(label: str, token_name: str, chat_name: str) -> bool:
    token = os.environ.get(token_name, "").strip()
    stored = os.environ.get(chat_name, "").strip()

    if not token:
        print(f"{label}: {token_name} is MISSING")
        return False

    me = _api(token, "getMe")
    if not me.get("ok"):
        print(f"{label}: token rejected -> {me.get('description')}")
        return False
    username = me.get("result", {}).get("username", "?")
    print(f"{label}: bot @{username} is alive")

    if stored and stored.upper() != "AUTO":
        print(f"  {chat_name} is set explicitly ({len(stored.split(','))} recipient(s))")
        return True

    updates = _api(token, "getUpdates")
    if not updates.get("ok"):
        print(f"  getUpdates failed -> {updates.get('description')}")
        return False

    chats: dict[int, tuple] = {}
    for update in updates.get("result", []):
        for kind in ("message", "channel_post", "my_chat_member", "edited_message"):
            chat = (update.get(kind) or {}).get("chat") or {}
            if chat.get("id"):
                chats[chat["id"]] = (chat.get("type"), chat.get("username") or chat.get("title"))

    if not chats:
        print("  no chats found: nobody has written to this bot yet")
        return False

    last_id = list(chats)[-1]
    kind, title = chats[last_id]
    print(f"  chat auto-resolved: type={kind}, title={title or 'n/a'}, candidates={len(chats)}")
    return True


def check_deepseek() -> bool:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not key:
        print("DeepSeek: DEEPSEEK_API_KEY is MISSING")
        return False

    try:
        resp = requests.post(
            "https://api.deepseek.com/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 5,
            },
            timeout=60,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"DeepSeek: request failed -> {exc}")
        return False

    if resp.status_code == 200:
        print("DeepSeek: key works")
        return True

    print(f"DeepSeek: HTTP {resp.status_code} -> {resp.text[:200]}")
    return False


def main() -> int:
    ok = True
    for label, token_name, chat_name in BOTS:
        ok = check_telegram(label, token_name, chat_name) and ok
    ok = check_deepseek() and ok
    print("\nRESULT:", "ready" if ok else "not ready")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
