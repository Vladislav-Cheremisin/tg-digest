"""The single data type flowing through every collector and bot."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .utils import sha1


@dataclass
class Item:
    title: str
    url: str
    source: str
    summary: str = ""
    published: datetime | None = None
    image_url: str = ""
    points: int = 0
    extra: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return sha1(self.url or self.title)

    def as_line(self) -> str:
        when = self.published.strftime("%d.%m %H:%M UTC") if self.published else "?"
        bits = [f"[{self.source}] {self.title}", when]
        if self.points:
            bits.append(f"{self.points} pts")
        if self.summary:
            bits.append(self.summary)
        return " | ".join(bits)

    def as_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "source": self.source,
            "summary": self.summary,
            "published": self.published.isoformat() if self.published else None,
            "image_url": self.image_url,
            "points": self.points,
            "extra": self.extra,
        }
