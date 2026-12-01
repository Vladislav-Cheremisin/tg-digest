"""Collectors. Each one is defensive: a broken source never kills the run."""

from . import habr, hn, huggingface, npm, openrouter, printables, reddit, rss, youtube

__all__ = [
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
