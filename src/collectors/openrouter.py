"""OpenRouter catalogue: the only free source with real per-token prices."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from ..utils import http_json, log

MODALITY_CLASS = {
    ("text",): "text",
    ("text", "image"): "text+image",
    ("image",): "image",
    ("text", "audio"): "audio",
}


@dataclass
class Price:
    id: str
    name: str
    vendor: str
    modality: str
    prompt_per_m: float
    completion_per_m: float
    context: int
    created: datetime | None

    @property
    def is_free(self) -> bool:
        return self.prompt_per_m == 0 and self.completion_per_m == 0


def _to_per_million(value) -> float:
    try:
        return round(float(value) * 1_000_000, 4)
    except (TypeError, ValueError):
        return 0.0


def load() -> list[Price]:
    try:
        data = http_json("https://openrouter.ai/api/v1/models", retries=2)
    except Exception as exc:  # noqa: BLE001
        log.warning("openrouter: catalogue -> %s", exc)
        return []

    prices: list[Price] = []
    for model in data.get("data", []):
        pricing = model.get("pricing") or {}
        arch = model.get("architecture") or {}
        modalities = arch.get("input_modalities") or []
        modality = "+".join(modalities) if modalities else "text"
        created = None
        if model.get("created"):
            try:
                created = datetime.fromtimestamp(int(model["created"]), tz=timezone.utc)
            except (TypeError, ValueError, OSError):
                created = None
        prices.append(
            Price(
                id=model.get("id", ""),
                name=model.get("name", ""),
                vendor=(model.get("id", "").split("/")[0]),
                modality=modality,
                prompt_per_m=_to_per_million(pricing.get("prompt")),
                completion_per_m=_to_per_million(pricing.get("completion")),
                context=int(model.get("context_length") or 0),
                created=created,
            )
        )
    log.info("openrouter: %d models in catalogue", len(prices))
    return prices


def find(prices: list[Price], needle: str) -> Price | None:
    needle = (needle or "").lower().replace(" ", "")
    if not needle:
        return None
    candidates = [p for p in prices if needle in p.id.lower() or needle in p.name.lower()]
    if not candidates:
        return None
    return sorted(candidates, key=lambda p: p.prompt_per_m)[0]


def peers(prices: list[Price], modality: str, limit: int = 6) -> list[Price]:
    """Cheap, popular-ish reference points inside the same modality."""
    same = [
        p for p in prices
        if p.modality == modality and not p.is_free and p.context >= 16000
    ]
    same.sort(key=lambda p: p.prompt_per_m)
    if not same:
        return []
    # sample across the price range instead of only the cheapest tier
    step = max(1, len(same) // limit)
    return same[::step][:limit]
