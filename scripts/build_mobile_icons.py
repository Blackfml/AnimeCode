#!/usr/bin/env python3
"""Build the AnimeCode Mobile, PWA, Android and desktop icons from assets/branding/animecode-icon.jpg."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "branding" / "animecode-icon.jpg"
OUT = ROOT / "assets" / "mobile"
BRANDING = ROOT / "assets" / "branding"
BG = (8, 8, 8, 255)


def _render(source: Image.Image, size: int, scale: float, transparent: bool = False) -> Image.Image:
    mode = "RGBA" if transparent else "RGB"
    canvas = Image.new(mode, (size, size), (0, 0, 0, 0) if transparent else BG)
    target = max(1, round(size * scale))
    icon = source.resize((target, target), Image.Resampling.LANCZOS)
    offset = ((size - target) // 2, (size - target) // 2)
    if transparent:
        canvas.alpha_composite(icon, offset)
    else:
        canvas.paste(icon.convert("RGB"), offset)
    return canvas


def _notification_icon(size: int = 96) -> Image.Image:
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(icon)
    white = (255, 255, 255, 255)
    width = max(6, round(size * 0.08))
    cap = width // 2

    def stroke(points: list[tuple[int, int]]) -> None:
        draw.line(points, fill=white, width=width, joint="curve")
        for x, y in points:
            draw.ellipse((x - cap, y - cap, x + cap, y + cap), fill=white)

    stroke([(round(size * 0.31), round(size * 0.27)), (round(size * 0.14), round(size * 0.5)), (round(size * 0.31), round(size * 0.73))])
    stroke([(round(size * 0.47), round(size * 0.74)), (round(size * 0.55), round(size * 0.26))])
    stroke([(round(size * 0.68), round(size * 0.27)), (round(size * 0.86), round(size * 0.5)), (round(size * 0.68), round(size * 0.73))])
    return icon


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    source = Image.open(SRC).convert("RGBA")
    _render(source, 192, 1.0).save(OUT / "icon-192.png", format="PNG", optimize=True)
    _render(source, 512, 1.0).save(OUT / "icon-512.png", format="PNG", optimize=True)
    _render(source, 512, 0.8).save(OUT / "maskable-512.png", format="PNG", optimize=True)
    _render(source, 180, 1.0).save(OUT / "apple-touch-icon.png", format="PNG", optimize=True)
    _render(source, 432, 0.72, transparent=True).save(OUT / "adaptive-fg.png", format="PNG", optimize=True)
    _render(source, 64, 1.0).save(
        OUT / "favicon.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)]
    )
    _notification_icon().save(OUT / "ic_stat_animecode.png", format="PNG", optimize=True)

    source.resize((256, 256), Image.Resampling.LANCZOS).save(
        BRANDING / "app.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    source.resize((320, 320), Image.Resampling.LANCZOS).save(BRANDING / "kore-logo.png", format="PNG", optimize=True)

    for path in sorted(OUT.iterdir()):
        if path.is_file():
            print(f"{path.relative_to(ROOT)} {path.stat().st_size} bytes")
    for path in (BRANDING / "app.ico", BRANDING / "kore-logo.png"):
        print(f"{path.relative_to(ROOT)} {path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
