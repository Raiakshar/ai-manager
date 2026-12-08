#!/usr/bin/env python3
"""Generate the Sonu macOS app icon (Sonu.iconset -> Sonu.icns).

Pure-Python: draws a simple rounded robot/AI glyph onto a solid gradient via
Pillow, then uses the native `iconutil` to build the .icns. Skips gracefully if
Pillow or iconutil is unavailable.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SIZES = [16, 32, 64, 128, 256, 512, 1024]
PAIRS = []
for s in SIZES:
    PAIRS.append((s, [s]))
    if s * 2 in SIZES and s < 512:
        PAIRS.append((s * 2, [s, s * 2]))
# Needed for 16@2x etc.
CONTENT = {
    16: ["icon_16x16", "icon_16x16@2x"],
    32: ["icon_32x32", "icon_32x32@2x"],
    64: ["icon_32x32@2x"],
    128: ["icon_128x128", "icon_128x128@2x"],
    256: ["icon_256x256", "icon_256x256@2x"],
    512: ["icon_512x512", "icon_512x512@2x"],
    1024: ["icon_512x512@2x"],
}


def draw(sz: int, path: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (sz, sz))
    d = ImageDraw.Draw(img)
    # Vertical gradient from deep blue to indigo
    top = (79, 140, 255)
    bot = (40, 60, 130)
    for y in range(sz):
        t = y / max(sz - 1, 1)
        d.line(
            [(0, y), (sz, y)],
            fill=(
                int(top[0] + (bot[0] - top[0]) * t),
                int(top[1] + (bot[1] - top[1]) * t),
                int(top[2] + (bot[2] - top[2]) * t),
            ),
        )
    # Rounded-square "screen" panel
    pad = int(sz * 0.2)
    r = int(sz * 0.16)
    d.rounded_rectangle(
        [pad, pad, sz - pad, sz - pad], radius=r, fill=(15, 17, 26)
    )
    # Two "eyes"
    eye = int(sz * 0.05)
    for ex in (0.5 - 0.2, 0.5 + 0.2):
        cx = sz * ex
        cy = sz * 0.5
        d.ellipse([cx - eye, cy - eye, cx + eye, cy + eye], fill=(255, 255, 255))
    # Smile arc
    cx = sz * 0.5
    cy = sz * 0.58
    d.arc(
        [cx - sz * 0.2, cy - sz * 0.1, cx + sz * 0.2, cy + sz * 0.1],
        start=20, end=160, fill=(255, 255, 255), width=max(2, int(sz * 0.04)),
    )
    img.save(path)


def main() -> int:
    here = Path(__file__).resolve().parent
    out_dir = here / "Sonu.app" / "Contents" / "Resources"
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        import PIL  # noqa: F401
    except ImportError:
        print("Pillow not installed — skipping icon generation.")
        return 0

    if not shutil_which("iconutil"):
        print("iconutil not found — skipping .icns generation.")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "Sonu.iconset"
        iconset.mkdir()
        for pixel, names in CONTENT.items():
            png = iconset / (names[0] + ".png")
            draw(pixel, png)
            if len(names) > 1:
                draw(pixel // 2, iconset / (names[1] + ".png"))
        icns = out_dir / "Sonu.icns"
        subprocess.run(
            ["iconutil", "-c", "icns", str(iconset), "-o", str(icns)],
            check=True,
        )
        print(f"✅ Icon written: {icns}")
    return 0


def shutil_which(name: str) -> str | None:
    for p in os.environ.get("PATH", "").split(os.pathsep):
        cand = Path(p) / name
        if cand.exists() and os.access(cand, os.X_OK):
            return str(cand)
    return None


if __name__ == "__main__":
    sys.exit(main())
