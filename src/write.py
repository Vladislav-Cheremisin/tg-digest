"""DeepSeek client plus post clean-up (HTML allowed, Markdown not)."""

from __future__ import annotations

import json
import re
import time

import requests

from .utils import log

API_URL = "https://api.deepseek.com/chat/completions"

# Applies to every bot, regardless of the persona stored in secrets.
ADDRESS_RULE = (
    "Всегда обращайся к читателю на «ты» — лично, как к знакомому. "
    "Никогда не используй «вы», «вам», «ваш» и безличные формулировки."
)

INTRO_RULES = """Это твоё первое сообщение читателю — знакомство.
Формат: только готовый текст, HTML-теги <b>, <i>. Без Markdown и ```.
Длина 700–980 символов.

Структура:
1. Приветствие-заголовок (<b>), живое, не «здравствуйте».
2. Кто ты и почему пишешь именно ему.
3. Что будешь присылать — 2–3 пункта.
4. Когда именно: расписание по времени.
5. Одна фраза о том, как с тобой разговаривать: что ценишь и что тебя бесит.

Без «я искусственный интеллект», без дисклеймеров и без предложения помощи.
Ты коллега, а не сервис."""

_ALLOWED_TAGS = {"b", "i", "u", "s", "code", "pre", "a"}
_TAG_RE = re.compile(r"<(/?)([a-zA-Z]+)([^>]*)>")


class LLM:
    def __init__(self, api_key: str, model: str = "deepseek-chat", timeout: int = 180) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def chat(
        self,
        messages: list[dict],
        *,
        temperature: float = 1.0,
        max_tokens: int = 1100,
        json_mode: bool = False,
        retries: int = 3,
    ) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        last = ""
        for attempt in range(retries):
            try:
                resp = requests.post(
                    API_URL, json=payload, headers=headers, timeout=self.timeout
                )
                if resp.status_code in (429, 500, 502, 503, 504):
                    last = f"HTTP {resp.status_code}"
                    time.sleep(3 * (attempt + 1))
                    continue
                resp.raise_for_status()
                data = resp.json()
                usage = data.get("usage") or {}
                log.info(
                    "llm: in=%s out=%s cached=%s",
                    usage.get("prompt_tokens"),
                    usage.get("completion_tokens"),
                    usage.get("prompt_cache_hit_tokens"),
                )
                return data["choices"][0]["message"]["content"].strip()
            except Exception as exc:  # noqa: BLE001
                last = f"{type(exc).__name__}: {exc}"
                if "resp" in dir() and getattr(resp, "text", ""):
                    last += f" | {resp.text[:300]}"
                time.sleep(3 * (attempt + 1))

        raise RuntimeError(f"DeepSeek call failed: {last}")


def _sanitize_html(text: str) -> str:
    def repl(match: re.Match) -> str:
        closing, tag, attrs = match.group(1), match.group(2).lower(), match.group(3)
        if tag not in _ALLOWED_TAGS:
            return ""
        if closing:
            return f"</{tag}>"
        if tag == "a":
            href = re.search(r'href=["\']([^"\']+)["\']', attrs)
            return f'<a href="{href.group(1)}">' if href else ""
        return f"<{tag}>"

    return _TAG_RE.sub(repl, text)


def clean_post(text: str) -> str:
    """Turn whatever the model produced into safe Telegram HTML."""
    text = text.strip()
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^[-–—]\s+", "• ", text, flags=re.MULTILINE)
    text = text.replace("`", "")
    text = _sanitize_html(text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.replace("&nbsp;", " ")
    return text.strip()


def fit_length(text: str, limit: int = 990) -> str:
    """Cut at a paragraph or sentence boundary so a caption always fits."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for sep in ("\n\n", "\n", ". ", "! ", "? "):
        position = cut.rfind(sep)
        if position > limit * 0.55:
            return cut[: position + 1].rstrip() + " …"
    return cut.rstrip() + " …"


def parse_json(raw: str) -> dict:
    """Tolerant JSON parsing for model answers."""
    raw = raw.strip()
    raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(raw[start : end + 1])
            except json.JSONDecodeError:
                pass
    log.warning("llm: could not parse JSON: %s", raw[:200])
    return {}
