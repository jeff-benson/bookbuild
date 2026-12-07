"""Load and validate book.yaml."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

import yaml

from . import kdp

DEFAULTS: dict[str, Any] = {
    "schema": 1,
    "profile": "plain",  # plain | tech | poetry
    "title": "Untitled",
    "subtitle": "",
    "author": "Anonymous",
    "language": "en",
    "year": 2026,
    "edition": "",
    "publisher": "",
    "isbn": "",
    "description_html": "",
    "description_text": "",
    "keywords": [],
    "categories": [],
    "trim": "6x9",
    "paper": "bw-white",
    "chapter_start": "page",  # page | right | auto
    "pad_to_even": True,
    "toc_depth": 2,
    "toc_title": "Contents",
    "chapter_label": "",  # e.g. "Chapter" -> auto numbering
    "numbered_chapters": False,
    "typography": {
        "body_font": "Iowan Old Style",
        "heading_font": "Avenir Next",
        "mono_font": "SF Mono",
        "body_size": 10.5,
        "line_height": 1.5,
        "align": "justify",  # justify | left
        "hyphenate": True,
        "margins_in": {"top": 0.8, "bottom": 0.8, "outside": 0.7},
        "running_heads": True,
        "folio": "center",  # center | outer | none
    },
    "frontmatter": {
        "dedication": "",
        "epigraph": "",
        "epigraph_source": "",
        "copyright_extra": "",
        "skip_title_page": False,
    },
    "backmatter": {
        "about_author": "",
        "also_by": [],
        "colophon": "",
    },
    "cover": {
        "background": "",
        "background_2": "",
        "ink": "#f5f1e8",
        "accent": "#d9a441",
        "muted": "#b9c3c9",
        "kicker": "",
        "tagline": "",
        "back_blurb": "",
        "author_bio": "",
        "pattern": "auto",  # auto | grid | rings | none
        "spine_text": "auto",  # auto | true | false
        "front_image": "",
    },
    "ebook": {
        "price_usd": 0.0,
        "drm": False,
        "kdp_select": False,
        "cover_width_px": 1600,
        "cover_height_px": 2560,
    },
    "print": {
        "price_usd": 0.0,
        "finish": "matte",  # matte | glossy
        "expanded_distribution": False,
    },
}

PROFILE_PRESETS: dict[str, dict[str, Any]] = {
    "tech": {
        "trim": "7x10",
        "paper": "bw-white",
        "toc_depth": 2,
        "numbered_chapters": True,
        "chapter_label": "Chapter",
        "typography": {
            "body_size": 10.5,
            "line_height": 1.5,
            "margins_in": {"top": 0.85, "bottom": 0.85, "outside": 0.7},
            "running_heads": True,
            "folio": "outer",
        },
        "cover": {"pattern": "grid", "background": "#132a36", "background_2": "#22485c",
                  "accent": "#e0a458"},
    },
    "poetry": {
        "trim": "5.5x8.5",
        "paper": "bw-cream",
        "toc_depth": 1,
        "numbered_chapters": False,
        "typography": {
            "body_font": "Iowan Old Style",
            "heading_font": "Iowan Old Style",
            "body_size": 11,
            "line_height": 1.7,
            "align": "left",
            "hyphenate": False,
            "margins_in": {"top": 1.0, "bottom": 1.0, "outside": 0.8},
            "running_heads": False,
            "folio": "center",
        },
        "chapter_start": "right",
        "cover": {"pattern": "rings", "background": "#2c2533", "background_2": "#4b3d52",
                  "accent": "#c9a227"},
    },
    "plain": {},
}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


class Book:
    def __init__(self, root: Path, data: dict[str, Any]):
        self.root = root
        self.data = data

    # -- convenience accessors -------------------------------------------------
    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    @property
    def profile(self) -> str:
        return str(self.get("profile", "plain"))

    @property
    def title(self) -> str:
        return str(self.get("title", "Untitled"))

    @property
    def author(self) -> str:
        return str(self.get("author", "Anonymous"))

    @property
    def slug(self) -> str:
        s = re.sub(r"[^a-z0-9]+", "-", self.title.lower()).strip("-")
        return s or "book"

    @property
    def trim(self) -> tuple[float, float]:
        raw = self.get("trim", "6x9")
        if isinstance(raw, dict):
            return float(raw["width"]), float(raw["height"])
        if isinstance(raw, (list, tuple)) and len(raw) == 2:
            return float(raw[0]), float(raw[1])
        text = str(raw).lower().replace(" ", "")
        if text in kdp.TRIM_WIDTHS:
            return kdp.TRIM_WIDTHS[text]
        m = re.fullmatch(r"([\d.]+)x([\d.]+)", text)
        if not m:
            raise ValueError(
                f"trim: {raw!r} is not valid. Use e.g. 6x9 or {{width: 7, height: 10}}"
            )
        return float(m.group(1)), float(m.group(2))

    @property
    def paper(self) -> str:
        key = str(self.get("paper", "bw-white"))
        if key not in kdp.PAPERS:
            raise ValueError(
                f"paper: {key!r} is not valid. Choose one of: {', '.join(kdp.PAPERS)}"
            )
        return key

    @property
    def paper_info(self) -> kdp.Paper:
        return kdp.PAPERS[self.paper]

    @property
    def content_files(self) -> list[Path]:
        content_dir = self.root / "content"
        if not content_dir.is_dir():
            raise FileNotFoundError(f"missing content directory: {content_dir}")
        files = sorted(content_dir.glob("*.md"))
        if not files:
            raise FileNotFoundError(f"no markdown files in {content_dir}")
        return files

    @property
    def build_dir(self) -> Path:
        return self.root / "build"

    def validate(self) -> list[str]:
        problems: list[str] = []
        if not self.title.strip():
            problems.append("title is empty")
        if not self.author.strip():
            problems.append("author is empty")
        tw, th = self.trim
        if not kdp.is_known_trim(tw, th):
            problems.append(
                f"trim {tw}x{th} in is not in KDP's standard trim list "
                "(KDP may reject it; check the trim size dropdown)"
            )
        try:
            _ = self.paper
        except ValueError as exc:
            problems.append(str(exc))
        if self.profile not in PROFILE_PRESETS:
            problems.append(
                f"profile: {self.profile!r} is unknown (expected tech, poetry or plain)"
            )
        return problems


def load_book(root: Path) -> Book:
    root = Path(root).resolve()
    config_path = root / "book.yaml"
    if not config_path.is_file():
        raise FileNotFoundError(f"no book.yaml in {root}")
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    profile = str(raw.get("profile", DEFAULTS["profile"]))
    preset = PROFILE_PRESETS.get(profile, {})
    data = deep_merge(DEFAULTS, preset)
    data = deep_merge(data, raw)
    data["profile"] = profile
    book = Book(root, data)
    problems = book.validate()
    if problems:
        raise ValueError("book.yaml problems:\n  - " + "\n  - ".join(problems))
    return book


def scaffold(target: Path, profile: str, title: str, author: str) -> None:
    """Create a new book folder from a profile."""
    if profile not in PROFILE_PRESETS:
        raise ValueError(f"unknown profile {profile!r}")
    target = Path(target)
    if (target / "book.yaml").exists():
        raise FileExistsError(f"{target} already contains book.yaml")
    (target / "content").mkdir(parents=True, exist_ok=True)
    (target / "assets").mkdir(exist_ok=True)
    preset = PROFILE_PRESETS[profile]
    data = {
        "schema": 1,
        "profile": profile,
        "title": title,
        "author": author,
        "year": 2026,
        "trim": preset.get("trim", "6x9"),
        "paper": preset.get("paper", "bw-white"),
        "description_html": "<p></p>",
        "keywords": [],
        "categories": [],
        "cover": {"tagline": "", "back_blurb": "", "author_bio": ""},
    }
    header = (
        "# Generated by bookbuild. Everything here is editable.\n"
        "# Field reference: see README.md in the bookbuild template.\n\n"
    )
    (target / "book.yaml").write_text(
        header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    if profile == "poetry":
        sample = (
            "# First Poem\n\n"
            "A line as it arrives,\n"
            "  an indented breath,\n"
            "and a third line that lands.\n\n"
            "A second stanza waits here.\n"
        )
    else:
        sample = (
            "# Getting Started\n\n"
            "Replace this with your chapter. Standard Markdown works:\n"
            "headings, **bold**, *italic*, lists, tables and fenced code.\n\n"
            "```python\nprint(\"hello\")\n```\n\n"
            "::: note\nCallout blocks are just fenced divs.\n:::\n"
        )
    (target / "content" / ("01-first-poem.md" if profile == "poetry" else "01-getting-started.md")).write_text(
        sample, encoding="utf-8"
    )
