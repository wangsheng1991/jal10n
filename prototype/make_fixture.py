"""Generate a synthetic game dialogue frame used as an offline benchmark fixture.

The fixture mimics the two things the overlay must handle:
  * a bottom dialogue panel with an opaque-ish plate (background colour probe)
  * a speaker name line + wrapped body text, plus slack UI text outside the panel
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
PANEL = (60, H - 250, W - 60, H - 50)   # dialogue plate
PLATE = (28, 28, 34)
SPEAKER = "Commander Vex"
BODY = [
    "The reactor is already unstable. If we cut the coolant",
    "lines now, the whole district goes dark before dawn.",
    "Find the override key and bring it to the bridge.",
]


def load_font(size: int) -> ImageFont.FreeTypeFont:
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def main(out: Path) -> None:
    img = Image.new("RGB", (W, H), (18, 22, 30))
    d = ImageDraw.Draw(img)
    # fake 3D scene furniture so OCR cannot cheat on a flat background
    for i in range(0, W, 80):
        d.line([(i, 0), (i - 160, PANEL[1])], fill=(24, 30, 42), width=3)
    d.rectangle(PANEL, fill=PLATE, outline=(70, 80, 96), width=2)
    f_speaker = load_font(40)
    f_body = load_font(30)
    f_hud = load_font(22)
    d.text((PANEL[0] + 36, PANEL[1] + 22), SPEAKER, font=f_speaker, fill=(240, 196, 92))
    y = PANEL[1] + 84
    for line in BODY:
        d.text((PANEL[0] + 36, y), line, font=f_body, fill=(232, 236, 244))
        y += 46
    d.text((40, 36), "SECTOR 7  //  O2 61%  //  03:12", font=f_hud, fill=(120, 200, 255))
    d.text((W - 320, 36), "[E] Interact   [Q] Journal", font=f_hud, fill=(120, 200, 255))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("fixture.png"))
