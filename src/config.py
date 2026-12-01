"""Runtime configuration: YAML per bot + secrets from the environment."""

from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
OUT_DIR = ROOT / "out"


def load_config(bot: str) -> dict:
    path = CONFIG_DIR / f"{bot}.yaml"
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"missing required env var: {name}")
    return value.strip()


def telegram_creds() -> tuple[str, str]:
    return env("TG_TOKEN"), env("TG_CHAT_ID")


def deepseek_key() -> str:
    return env("DEEPSEEK_API_KEY")
