"""Persistent memory of every bot: anti-duplication + short history.

The state files live in `state/` and are committed back to the repo by the
workflow, which also keeps GitHub from disabling the cron schedule after
60 days of inactivity.
"""

from __future__ import annotations

import json
from pathlib import Path

from .utils import log, now_utc, today_msk

ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = ROOT / "state"

MAX_SEEN = 900
MAX_HISTORY = 120


class State:
    def __init__(self, bot: str, dry_run: bool = False) -> None:
        self.bot = bot
        self.dry_run = dry_run
        self.path = STATE_DIR / f"{bot}.json"
        self.data: dict = self._load()

    # ---------------------------------------------------------------- storage
    def _load(self) -> dict:
        if self.path.exists():
            try:
                return json.loads(self.path.read_text(encoding="utf-8"))
            except Exception as exc:  # noqa: BLE001
                log.warning("state: cannot parse %s (%s), starting fresh", self.path, exc)
        return {}

    def save(self) -> None:
        if self.dry_run:
            log.info("state: dry-run, not saving")
            return
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        seen = self.data.get("seen", [])
        if len(seen) > MAX_SEEN:
            self.data["seen"] = seen[-MAX_SEEN:]
        history = self.data.get("history", [])
        if len(history) > MAX_HISTORY:
            self.data["history"] = history[-MAX_HISTORY:]
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        log.info("state: saved %s (%d seen, %d history)", self.path.name,
                 len(self.data.get("seen", [])), len(self.data.get("history", [])))

    # ------------------------------------------------------------------- seen
    @property
    def seen(self) -> set[str]:
        return set(self.data.get("seen", []))

    def is_seen(self, key: str) -> bool:
        return key in self.seen

    def mark_seen(self, keys) -> None:
        bucket = self.data.setdefault("seen", [])
        known = set(bucket)
        for key in keys:
            if key and key not in known:
                bucket.append(key)
                known.add(key)

    # ---------------------------------------------------------------- history
    def add_history(self, kind: str, title: str, slot: str, summary: str = "") -> None:
        entry = {
            "date": today_msk(),
            "slot": slot,
            "kind": kind,
            "title": title,
            "summary": summary[:400],
            "at": now_utc().isoformat(timespec="seconds"),
        }
        self.data.setdefault("history", []).append(entry)

    def recent_titles(self, limit: int = 30) -> list[str]:
        history = self.data.get("history", [])
        return [h.get("title", "") for h in history[-limit:] if h.get("title")]

    def recent_blocks(self, limit: int = 12) -> str:
        """Compact digest of recent posts, injected into prompts to avoid repeats."""
        history = self.data.get("history", [])[-limit:]
        if not history:
            return "(пока пусто)"
        return "\n".join(
            f"- {h.get('date')} {h.get('kind')}: {h.get('title')}" for h in history
        )

    # ------------------------------------------------------------------ daily
    def today(self) -> dict:
        daily = self.data.setdefault("daily", {})
        return daily.setdefault(today_msk(), {"models": 0, "facts": 0, "kinds": []})

    def slot_done(self, slot: str) -> bool:
        """True if this slot already produced a post today.

        Guards against duplicates when both the external ping and GitHub's own
        cron fire for the same slot.
        """
        return slot in self.today().get("slots", [])

    def mark_slot(self, slot: str) -> None:
        day = self.today()
        slots = day.setdefault("slots", [])
        if slot not in slots:
            slots.append(slot)

    def bump(self, kind: str) -> None:
        day = self.today()
        day["kinds"].append(kind)
        if kind == "model":
            day["models"] = day.get("models", 0) + 1
        elif kind == "fact":
            day["facts"] = day.get("facts", 0) + 1

    @property
    def last_model_date(self) -> str:
        return self.data.get("last_model_date", "")

    def set_model_date(self) -> None:
        self.data["last_model_date"] = today_msk()
