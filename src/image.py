"""Branded cover rendering and source-image download (no external assets)."""

from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import OUT_DIR
from .utils import http_get, log

W, H = 1200, 630

PALETTES = {
    "ai_models": {
        "top": (9, 13, 28),
        "bottom": (28, 36, 92),
        "accent": (94, 234, 212),
    },
    "dev_growth": {
        "top": (7, 19, 24),
        "bottom": (10, 56, 68),
        "accent": (125, 211, 252),
    },
    "print_trends": {
        "top": (24, 15, 11),
        "bottom": (82, 44, 18),
        "accent": (251, 191, 36),
    },
}

_FONT_PATHS_BOLD = [
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
_FONT_PATHS_REGULAR = [
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]

_EMOJI_RE = re.compile(
    "[" "\U0001F000-\U0001FAFF" "\U00002600-\U000027BF" "\U0001F1E6-\U0001F1FF"
    "\U0000FE0F" "\U00002B00-\U00002BFF" "\U00003000-\U0000303F" "]"
)


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    for path in (_FONT_PATHS_BOLD if bold else _FONT_PATHS_REGULAR):
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:  # noqa: BLE001
                continue
    return ImageFont.load_default(size)


def _clean(text: str) -> str:
    text = _EMOJI_RE.sub("", text or "")
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _gradient(size: tuple[int, int], top: tuple, bottom: tuple) -> Image.Image:
    column = Image.new("RGB", (1, size[1]))
    for y in range(size[1]):
        t = y / max(1, size[1] - 1)
        column.putpixel(
            (0, y),
            tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)),
        )
    return column.resize(size, Image.BILINEAR)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    lines, current = [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _fit_title(draw, title: str, max_width: int, max_lines: int = 3):
    for size in range(74, 30, -2):
        font = _font(size)
        lines = _wrap(draw, title, font, max_width)
        if len(lines) <= max_lines:
            return font, lines
    font = _font(32)
    return font, _wrap(draw, title, font, max_width)[:max_lines]


def make_cover(
    title: str,
    *,
    kicker: str,
    palette: str = "ai_models",
    footer: str = "",
    out_dir: Path | None = None,
    name: str = "cover",
) -> Path:
    colors = PALETTES.get(palette, PALETTES["ai_models"])
    accent = colors["accent"]

    img = _gradient((W, H), colors["top"], colors["bottom"]).convert("RGBA")

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((W - 520, -260, W + 220, 420), fill=accent + (70,))
    gdraw.ellipse((-260, H - 380, 380, H + 260), fill=accent + (35,))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    img = Image.alpha_composite(img, glow)

    draw = ImageDraw.Draw(img)
    margin = 78

    # accent bar + kicker pill
    draw.rectangle((margin, 84, margin + 8, 132), fill=accent)
    kicker_font = _font(28, bold=True)
    draw.text((margin + 26, 90), _clean(kicker).upper(), font=kicker_font, fill=accent)

    title_text = _clean(title) or "Без заголовка"
    font, lines = _fit_title(draw, title_text, W - margin * 2, max_lines=3)
    line_height = int(font.size * 1.22)
    block_height = line_height * len(lines)
    y = (H - block_height) // 2 + 34
    for line in lines:
        draw.text((margin, y), line, font=font, fill=(245, 247, 255))
        y += line_height

    # footer
    footer_text = _clean(footer) or "tg-digest"
    footer_font = _font(26, bold=False)
    draw.text(
        (margin, H - margin - 22),
        footer_text,
        font=footer_font,
        fill=(255, 255, 255, 150),
    )
    draw.line((margin, H - margin - 44, W - margin, H - margin - 44),
              fill=(255, 255, 255, 45), width=2)

    target_dir = out_dir or OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{name}.jpg"
    img.convert("RGB").save(path, "JPEG", quality=90, optimize=True)
    log.info("image: cover -> %s", path)
    return path


def download_image(url: str, name: str = "source", out_dir: Path | None = None) -> Path | None:
    """Download a real photo from a source page. Never raises."""
    if not url or not url.startswith("http"):
        return None
    try:
        resp = http_get(url, retries=1, timeout=20)
        if not resp.headers.get("Content-Type", "").startswith("image"):
            return None
        if len(resp.content) > 12 * 1024 * 1024:
            return None
        img = Image.open(io.BytesIO(resp.content)).convert("RGB")
    except Exception as exc:  # noqa: BLE001
        log.debug("image: download failed for %s: %s", url, exc)
        return None

    if img.width < 400 or img.height < 300:
        return None

    # center-crop to 1200x630
    ratio = max(W / img.width, H / img.height)
    resized = img.resize((max(W, int(img.width * ratio)), max(H, int(img.height * ratio))))
    left = (resized.width - W) // 2
    top = (resized.height - H) // 2
    cropped = resized.crop((left, top, left + W, top + H))

    target_dir = out_dir or OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{name}.jpg"
    cropped.save(path, "JPEG", quality=88, optimize=True)
    log.info("image: source -> %s", path)
    return path
