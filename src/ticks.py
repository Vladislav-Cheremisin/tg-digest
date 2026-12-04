#!/usr/bin/env python3
"""Диспетчер: единственная точка входа для внешнего пинга.

GitHub перестал создавать события `schedule`, поэтому расписание живёт здесь,
а не в YAML. Внешний сервис раз в час дёргает этот workflow, а он решает,
кому из ботов пора работать, и запускает нужный через API.

Плюсы: внешний сервис знает один URL, расписание правится коммитом,
и всё это видно в коде, а не в чужой панели.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "state" / "ticks.json"

OWNER = os.environ.get("REPO_OWNER", "Vladislav-Cheremisin")
TOKEN = os.environ.get("GH_TOKEN", "").strip()
DRY = os.environ.get("DRY_RUN", "").strip() in ("1", "true", "yes")

WINDOW_MINUTES = 25      # насколько опоздавший пинг ещё считается «вовремя»
MAX_SILENCE_HOURS = 30   # столько тишины — повод для тревоги

DIGEST = "tg-digest"
FACTORY = "game-factory"

# (время UTC, репозиторий, файл workflow, inputs, день недели)
SCHEDULE: list[tuple] = [
    ("06:05", DIGEST, "dev-growth.yml", {"slot": "morning"}),
    ("07:05", DIGEST, "ai-models.yml", {"slot": "morning"}),
    ("08:05", DIGEST, "dev-growth.yml", {"slot": "biz"}),
    ("09:05", DIGEST, "ai-models.yml", {"slot": "libs_frontend"}),
    ("10:05", DIGEST, "dev-growth.yml", {"slot": "midday"}),
    ("13:05", DIGEST, "ai-models.yml", {"slot": "libs_backend"}),
    ("17:05", DIGEST, "dev-growth.yml", {"slot": "fun"}),
    ("12:05", DIGEST, "print-trends.yml", {"slot": "afternoon"}),
    ("14:05", DIGEST, "ai-models.yml", {"slot": "evening"}),
    ("15:05", DIGEST, "dev-growth.yml", {"slot": "evening"}),
    ("16:05", DIGEST, "print-trends.yml", {"slot": "evening"}),
    ("12:05", DIGEST, "dev-growth.yml", {"slot": "nudge"}, "sat"),
    ("07:05", FACTORY, "reminders.yml", {}),
]

# Фабрика ходит каждый час: её guard сам выбирает случайное время создания.
for _hour in range(9, 22):
    SCHEDULE.append((f"{_hour:02d}:05", FACTORY, "factory.yml", {}))

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    return {}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def dispatch(repo: str, workflow: str, inputs: dict) -> bool:
    url = f"https://api.github.com/repos/{OWNER}/{repo}/actions/workflows/{workflow}/dispatches"
    if DRY:
        print(f"[dry] would dispatch {repo}/{workflow} {inputs}")
        return True

    resp = requests.post(
        url, headers=HEADERS, json={"ref": "main", "inputs": inputs}, timeout=30
    )
    if resp.status_code in (200, 201, 204):
        print(f"[ok] dispatched {repo}/{workflow} {inputs}")
        return True
    print(f"[fail] {repo}/{workflow} -> HTTP {resp.status_code} {resp.text[:200]}")
    return False


def last_run_age_hours(repo: str) -> float | None:
    url = f"https://api.github.com/repos/{OWNER}/{repo}/actions/runs?per_page=1"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        if resp.status_code != 200:
            return None
        runs = resp.json().get("workflow_runs") or []
        if not runs:
            return None
        created = datetime.fromisoformat(runs[0]["created_at"].replace("Z", "+00:00"))
    except Exception:  # noqa: BLE001
        return None
    return (datetime.now(timezone.utc) - created).total_seconds() / 3600


def alert(text: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        print("[alert] telegram credentials missing, текст: " + text)
        return False
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data={"chat_id": chat, "text": text, "disable_web_page_preview": "true"},
            timeout=20,
        )
        return resp.status_code == 200
    except Exception as exc:  # noqa: BLE001
        print(f"[alert] telegram failed: {exc}")
        return False


def check_token() -> bool:
    """Быстрая проверка: токен принят и видит нужные репозитории."""
    ok = True
    for repo in (DIGEST, FACTORY):
        try:
            resp = requests.get(
                f"https://api.github.com/repos/{OWNER}/{repo}", headers=HEADERS, timeout=20
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[token] {repo}: {exc}")
            ok = False
            continue
        print(f"[token] {repo}: HTTP {resp.status_code}")
        ok = ok and resp.status_code == 200
    return ok


def main() -> int:
    if not TOKEN:
        print("GH_TOKEN is missing")
        return 1

    if not DRY and not check_token():
        print("token check failed, aborting")
        return 1

    # Диагностика прав на запись: запускаем безобидный Doctor.
    if os.environ.get("SELFTEST", "").strip() in ("1", "true", "yes"):
        ok = dispatch(DIGEST, "doctor.yml", {})
        print("selftest dispatch:", "ok" if ok else "failed")
        return 0 if ok else 1

    now = datetime.now(timezone.utc)
    today = now.date().isoformat()

    state = load_state()
    if state.get("date") != today:
        state = {"date": today, "done": [], "alerted": ""}

    done: list[str] = state.setdefault("done", [])
    fired = 0

    for when, repo, workflow, inputs, *rest in SCHEDULE:
        weekday = rest[0] if rest else None
        if weekday == "sat" and now.weekday() != 5:
            continue

        hour, minute = (int(part) for part in when.split(":"))
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        delta = (now - target).total_seconds() / 60
        if not 0 <= delta <= WINDOW_MINUTES:
            continue

        # В ключе обязателен час: иначе почасовые задачи (фабрика, игры)
        # считались бы выполненными после первого же пинга за день.
        key = f"{repo}:{workflow}:{when}:{json.dumps(inputs, sort_keys=True)}"
        if key in done:
            continue

        if dispatch(repo, workflow, inputs):
            done.append(key)
            fired += 1

    print(f"dispatched {fired} run(s)")

    # Если боты молчат дольше суток, что-то сломалось в пингах — говорим об этом.
    age = last_run_age_hours(DIGEST)
    if age is not None and age > MAX_SILENCE_HOURS and state.get("alerted") != today:
        sent = alert(
            f"Дядюшка Ляо на связи: боты молчат {age:.0f} ч. "
            "Похоже, внешний пинг не доходит — проверь cron-задачу и токен."
        )
        if sent:
            state["alerted"] = today

    state["done"] = done
    save_state(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
