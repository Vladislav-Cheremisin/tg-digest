"""Collectors. Each one is defensive: a broken source never kills the run."""

from . import (
    github,
    habr,
    hn,
    huggingface,
    npm,
    openrouter,
    printables,
    reddit,
    rss,
    youtube,
)

__all__ = [
    "github",
    "habr",
    "hn",
    "huggingface",
    "npm",
    "openrouter",
    "printables",
    "reddit",
    "rss",
    "youtube",
]
