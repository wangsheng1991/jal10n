"""Geometry helpers: group OCR lines into dialogue blocks, pick the plate colour,
and wrap CJK text to the original block width (Tk only wraps on spaces, and
Chinese has none)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageFont

from .ocr_engine import Line

FONT_CANDIDATES = [
    Path("C:/Windows/Fonts/msyh.ttc"),      # Microsoft YaHei
    Path("C:/Windows/Fonts/simhei.ttf"),
    Path("C:/Windows/Fonts/arial.ttf"),
]


@dataclass
class Block:
    text: str
    box: tuple[int, int, int, int]
    lines: list[Line]

    @property
    def height(self) -> int:
        return self.box[3] - self.box[1]


def group_lines(lines: list[Line], gap_ratio: float = 0.6, align_tol: float = 1.5) -> list[Block]:
    """Two-pass clustering.

    1. Row pass: OCR emits one box per visual line, and sometimes splits a line at
       a wide space. Boxes whose centres share a band become one row, re-joined
       left-to-right in reading order.
    2. Block pass: consecutive rows merge when the vertical gap is under
       gap_ratio x median row height *and* they share a left edge, which keeps the
       speaker name from being glued onto the first body line.
    """
    if not lines:
        return []
    heights = sorted(l.box[3] - l.box[1] for l in lines)
    median_h = max(1, heights[len(heights) // 2])

    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda l: (l.box[1] + l.box[3]) / 2):
        cy = (line.box[1] + line.box[3]) / 2
        for row in rows:
            rcy = (row[0].box[1] + row[0].box[3]) / 2
            if abs(cy - rcy) <= median_h * 0.5:
                row.append(line)
                break
        else:
            rows.append([line])

    rows.sort(key=lambda row: min(l.box[1] for l in row))
    row_blocks: list[Block] = []
    for row in rows:
        row.sort(key=lambda l: l.box[0])
        box = (
            min(l.box[0] for l in row),
            min(l.box[1] for l in row),
            max(l.box[2] for l in row),
            max(l.box[3] for l in row),
        )
        row_blocks.append(Block(text=" ".join(l.text for l in row), box=box, lines=list(row)))

    groups: list[list[Block]] = [[row_blocks[0]]]
    for rb in row_blocks[1:]:
        prev = groups[-1][-1]
        gap = rb.box[1] - prev.box[3]
        aligned = abs(rb.box[0] - prev.box[0]) <= align_tol * median_h
        if gap <= median_h * gap_ratio and aligned:
            groups[-1].append(rb)
        else:
            groups.append([rb])

    out: list[Block] = []
    for group in groups:
        box = (
            min(r.box[0] for r in group),
            min(r.box[1] for r in group),
            max(r.box[2] for r in group),
            max(r.box[3] for r in group),
        )
        out.append(
            Block(
                text=" ".join(r.text for r in group),
                box=box,
                lines=[l for r in group for l in r.lines],
            )
        )
    return out


def plate_color(img: Image.Image, box: tuple[int, int, int, int], pad: int = 6) -> tuple[int, int, int]:
    """Median colour of a ring just outside the text box == the game's plate."""
    x0, y0, x1, y1 = box
    ring = (
        max(0, x0 - pad), max(0, y0 - pad),
        min(img.width, x1 + pad), min(img.height, y1 + pad),
    )
    crop = img.crop(ring).convert("RGB")
    pixels = list(crop.getdata())
    # drop near-black/near-white outliers from glyph edges
    pixels = [p for p in pixels if 12 < sum(p) / 3 < 245] or pixels
    pixels.sort(key=lambda p: p[0] + p[1] + p[2])
    return pixels[len(pixels) // 2]


def load_font(px: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), px)
            except OSError:
                continue
    return ImageFont.load_default()


def wrap_text(text: str, px: int, max_width: int) -> str:
    font = load_font(px)
    lines, current = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(current)
            current = ""
            continue
        trial = current + ch
        if font.getlength(trial) > max_width and current:
            lines.append(current)
            current = ch
        else:
            current = trial
    if current:
        lines.append(current)
    return "\n".join(lines)


def fit_font_px(box: tuple[int, int, int, int], text_len: int, max_px: int, min_px: int = 13) -> int:
    """Heuristic: keep the original line height as the visual anchor, then shrink
    if the Chinese text needs more lines than the plate can show."""
    w = box[2] - box[0]
    h = box[3] - box[1]
    px = min(max_px, max(min_px, int(h * 0.75)))
    if not text_len:
        return px
    font = load_font(px)
    per_line = max(1, int(w / max(1.0, font.getlength("字"))))
    lines_needed = (text_len + per_line - 1) // per_line
    while lines_needed * px * 1.35 > h + px and px > min_px:
        px -= 1
        font = load_font(px)
        per_line = max(1, int(w / max(1.0, font.getlength("字"))))
        lines_needed = (text_len + per_line - 1) // per_line
    return px
