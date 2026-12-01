"""Collectors. Each one is defensive: a broken source never kills the run."""

from . import hn, huggingface, openrouter, reddit, rss

__all__ = ["hn", "huggingface", "openrouter", "reddit", "rss"]
