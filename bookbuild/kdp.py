"""KDP print rules: trim sizes, paper thickness, margins, spine, cover geometry.

All numbers are inches unless stated. Sources: KDP help pages for trim sizes,
spine width by paper type, minimum margins by page count, and cover bleed.
KDP changes these occasionally -- `bookbuild preflight` re-checks the produced
files, and the generated checklist repeats them so they are easy to verify.
"""

from __future__ import annotations

from dataclasses import dataclass

BLEED = 0.125
"""Bleed on every outer edge of a print cover."""

MIN_PAGES = 24
"""KDP will not accept a paperback with fewer pages."""

COVER_SAFE = 0.25
"""Keep text this far inside the trim edge of a cover."""

BARCODE_W = 2.0
BARCODE_H = 1.2
"""KDP prints the barcode in this box on the back cover."""

SPINE_TEXT_MIN_PAGES = 79
"""KDP only allows spine text on books with at least this many pages."""


@dataclass(frozen=True)
class Paper:
    key: str
    label: str
    thickness: float  # inches per page
    safe_max_pages: int  # conservative ceiling; KDP's real max varies by trim


PAPERS: dict[str, Paper] = {
    "bw-white": Paper("bw-white", "Black & white interior with white paper", 0.002252, 828),
    "bw-cream": Paper("bw-cream", "Black & white interior with cream paper", 0.002500, 776),
    "standard-color": Paper(
        "standard-color", "Standard color interior with white paper", 0.002252, 600
    ),
    "premium-color": Paper(
        "premium-color", "Premium color interior with white paper", 0.002347, 600
    ),
}


TRIM_SIZES: set[tuple[float, float]] = {
    (5.0, 8.0),
    (5.06, 7.81),
    (5.25, 8.0),
    (5.5, 8.5),
    (6.0, 9.0),
    (6.14, 9.21),
    (6.69, 9.61),
    (7.0, 10.0),
    (7.44, 9.69),
    (7.5, 9.25),
    (8.0, 10.0),
    (8.25, 6.0),
    (8.25, 8.25),
    (8.5, 8.5),
    (8.5, 11.0),
    (8.27, 11.69),
}

TRIM_WIDTHS: dict[str, tuple[float, float]] = {
    "5x8": (5.0, 8.0),
    "5.06x7.81": (5.06, 7.81),
    "5.25x8": (5.25, 8.0),
    "5.5x8.5": (5.5, 8.5),
    "6x9": (6.0, 9.0),
    "6.14x9.21": (6.14, 9.21),
    "6.69x9.61": (6.69, 9.61),
    "7x10": (7.0, 10.0),
    "7.44x9.69": (7.44, 9.69),
    "7.5x9.25": (7.5, 9.25),
    "8x10": (8.0, 10.0),
    "8.25x6": (8.25, 6.0),
    "8.25x8.25": (8.25, 8.25),
    "8.5x8.5": (8.5, 8.5),
    "8.5x11": (8.5, 11.0),
    "8.27x11.69": (8.27, 11.69),
}


def trim_key(width: float, height: float) -> str:
    """Canonical 'WxH' key. Accepts 7x10 and 7.0x10.0 alike."""
    def fmt(v: float) -> str:
        return f"{v:g}"

    return f"{fmt(width)}x{fmt(height)}"


def is_known_trim(width: float, height: float) -> bool:
    return any(
        abs(width - w) < 0.005 and abs(height - h) < 0.005 for w, h in TRIM_SIZES
    ) or any(
        abs(width - h) < 0.005 and abs(height - w) < 0.005 for w, h in TRIM_SIZES
        if w != h  # landscape variants of square sizes are meaningless
    )


def min_gutter(page_count: int) -> float:
    """KDP's minimum inside (gutter) margin for a given page count."""
    if page_count <= 150:
        return 0.375
    if page_count <= 300:
        return 0.5
    if page_count <= 500:
        return 0.625
    if page_count <= 700:
        return 0.75
    return 0.875


def spine_width(page_count: int, paper: str) -> float:
    """Spine width in inches for a page count on a paper type."""
    p = PAPERS.get(paper)
    if p is None:
        raise ValueError(f"unknown paper type {paper!r}")
    return round(page_count * p.thickness, 4)


def cover_size(trim_w: float, trim_h: float, page_count: int, paper: str) -> tuple[float, float]:
    """Full wrap cover size: back + spine + front, plus bleed all round."""
    spine = spine_width(page_count, paper)
    width = 2 * trim_w + spine + 2 * BLEED
    height = trim_h + 2 * BLEED
    return round(width, 4), round(height, 4)


def spine_text_allowed(page_count: int) -> bool:
    return page_count >= SPINE_TEXT_MIN_PAGES
