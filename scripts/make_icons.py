"""Windows icons from the in-app brand mark (packages/ui/src/components/brand.tsx).

    python scripts/make_icons.py        (needs Pillow)

The mark on its tile, as in the sidebar: a 24-unit drawing (core of radius 3.5, two quarter
arcs of radius 9, stroke 2, round caps) at 62.5 % of a rounded square.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "apps/desktop/src-tauri/icons"
TILE = (23, 23, 23, 255)  # --primary of the light theme
MARK = (255, 255, 255, 255)
SCALE = 4  # supersampling


def render(size: int) -> Image.Image:
    s = size * SCALE
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([0, 0, s - 1, s - 1], radius=s * 0.3125, fill=TILE)
    # Small icons get a larger, heavier mark so it survives at 16 px.
    share = 0.625 if size >= 48 else 0.75
    stroke = 2.0 if size >= 48 else 2.6
    unit = s * share / 24
    centre = s / 2

    def dot(x: float, y: float, radius: float) -> None:
        draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=MARK)

    dot(centre, centre, 3.5 * unit)
    for start, end in ((270, 360), (90, 180)):  # top-right and bottom-left quarters
        steps = 180
        for i in range(steps + 1):
            angle = math.radians(start + (end - start) * i / steps)
            dot(
                centre + 9 * unit * math.cos(angle),
                centre + 9 * unit * math.sin(angle),
                stroke * unit / 2,
            )
    return image.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    for name, size in (("32x32.png", 32), ("128x128.png", 128), ("128x128@2x.png", 256), ("icon.png", 512)):
        render(size).save(OUT / name)
    sizes = (16, 24, 32, 48, 64, 256)
    frames = [render(n) for n in sizes]
    frames[-1].save(OUT / "icon.ico", sizes=[(n, n) for n in sizes], append_images=frames[:-1])
    print("icons written to", OUT)


if __name__ == "__main__":
    main()
