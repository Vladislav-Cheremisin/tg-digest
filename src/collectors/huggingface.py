"""Hugging Face model hub: releases from watched orgs + what is trending."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..model import Item
from ..utils import http_json, log

# Orgs whose releases are worth reporting. Their models skip the likes filter.
ORG_WATCHLIST = [
    "meta-llama", "openai", "google", "qwen", "mistralai", "deepseek-ai",
    "microsoft", "nvidia", "stabilityai", "black-forest-labs", "allenai",
    "huggingface", "x-ai", "moonshotai", "zai-org", "baai", "tencent",
    "internlm", "thudm", "cohere", "anthropic", "tencent-hunyuan",
    "lightricks", "krea", "bytedance", "minimax", "openbmb", "thinkingmachines",
]


def _item(model: dict) -> Item:
    model_id = model.get("id") or model.get("modelId") or ""
    created = model.get("createdAt")
    published = None
    if created:
        try:
            published = datetime.fromisoformat(created.replace("Z", "+00:00"))
        except ValueError:
            published = None
    task = model.get("pipeline_tag") or "unknown"
    likes = model.get("likes") or 0
    downloads = model.get("downloads") or 0
    return Item(
        title=f"{model_id} — {task}",
        url=f"https://huggingface.co/{model_id}",
        source="HuggingFace",
        summary=f"likes={likes}, downloads={downloads}, task={task}",
        published=published,
        extra={"hf_id": model_id, "task": task, "likes": likes, "downloads": downloads},
    )


def new_models(days: int = 3, per_org: int = 4) -> list[Item]:
    """Newest uploads from a curated org list.

    A global "sort by createdAt" returns thousands of community fine-tunes per
    hour, so the interesting releases never reach the first page. Querying org
    by org is the reliable way.
    """
    since = datetime.now(timezone.utc) - timedelta(days=days)
    items: dict[str, Item] = {}
    for org in ORG_WATCHLIST:
        try:
            data = http_json(
                "https://huggingface.co/api/models",
                params={
                    "author": org,
                    "sort": "createdAt",
                    "direction": -1,
                    "limit": per_org,
                },
                retries=1,
                timeout=20,
            )
        except Exception as exc:  # noqa: BLE001
            log.debug("hf: org %s -> %s", org, exc)
            continue
        for model in data:
            item = _item(model)
            if not item.published or item.published < since:
                continue
            items[item.url] = item

    log.info("hf: %d fresh models from %d orgs", len(items), len(ORG_WATCHLIST))
    return list(items.values())


def trending(days: int = 4, limit: int = 10) -> list[Item]:
    """Hot models right now — catches releases before the press writes about them."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    for sort in ("trendingScore", "likes"):
        try:
            data = http_json(
                "https://huggingface.co/api/models",
                params={"sort": sort, "direction": -1, "limit": limit * 3},
                retries=1,
                timeout=20,
            )
        except Exception as exc:  # noqa: BLE001
            log.debug("hf: trending (%s) -> %s", sort, exc)
            continue

        items = []
        for model in data:
            item = _item(model)
            if item.published and item.published >= since:
                items.append(item)
        items = items[:limit]
        log.info("hf: trending (%s) -> %d fresh", sort, len(items))
        return items
    return []
