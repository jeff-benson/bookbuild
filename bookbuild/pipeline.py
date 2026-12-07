"""The end-to-end build, shared by the CLI and the web app."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import kdp
from .cover import render_ebook_cover, render_print_cover
from .epub import build_epub
from .listing import write_listing
from .preflight import Check, failed, run_preflight, write_report
from .render import render_interior

Logger = Callable[[str], None]


@dataclass
class BuildSummary:
    page_count: int
    spine: float
    spine_text: bool
    checks: list[Check]
    files: dict[str, Path] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not failed(self.checks)

    @property
    def blocking(self) -> int:
        return sum(1 for c in self.checks if c.status == "FAIL")

    @property
    def warn_count(self) -> int:
        return sum(1 for c in self.checks if c.status == "WARN")

    def to_dict(self) -> dict:
        return {
            "page_count": self.page_count,
            "spine_in": round(self.spine, 4),
            "spine_text": self.spine_text,
            "ok": self.ok,
            "blocking": self.blocking,
            "warnings": self.warn_count,
            "checks": [
                {"name": c.name, "status": c.status, "detail": c.detail} for c in self.checks
            ],
            "files": {key: str(path.name) for key, path in self.files.items() if path.is_file()},
        }


def _write_metadata(book, interior, files: dict[str, Path]) -> Path:
    doc = {
        "title": book.title,
        "subtitle": book.get("subtitle", ""),
        "author": book.author,
        "language": book.get("language", "en"),
        "profile": book.profile,
        "trim_in": [interior.geometry.trim_w, interior.geometry.trim_h],
        "paper": book.paper,
        "paper_label": kdp.PAPERS[book.paper].label,
        "page_count": interior.page_count,
        "spine_in": interior.geometry.spine,
        "margins_in": {
            "inside": interior.geometry.inside,
            "outside": interior.geometry.outside,
            "top": interior.geometry.top,
            "bottom": interior.geometry.bottom,
        },
        "categories": book.get("categories", []),
        "keywords": book.get("keywords", []),
        "prices": {
            "print_usd": book.get("print.price_usd", 0),
            "ebook_usd": book.get("ebook.price_usd", 0),
        },
        "files": {key: path.name for key, path in files.items()},
    }
    path = book.build_dir / "metadata.json"
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return path


def build_all(book, log: Logger | None = None) -> BuildSummary:
    """Render every artifact for a book and run preflight.

    Raises on fatal renderer errors; returns a summary with checks otherwise.
    """
    log = log or (lambda _message: None)

    # Artifacts from an earlier title carry the old slug in their filename.
    # Remember them, and only remove them once the new build has succeeded.
    previous = []
    for pattern in (
        "*-paperback-interior.pdf",
        "*-paperback-cover.pdf",
        "*-cover-proof.pdf",
        "*-kindle.epub",
        "*-kindle-cover.jpg",
    ):
        previous.extend(book.build_dir.glob(pattern))

    trim_w, trim_h = book.trim
    log(f"{book.title} — {book.author}")
    log(
        f"profile {book.profile} · {trim_w:g}x{trim_h:g} in · "
        f"{kdp.PAPERS[book.paper].label}"
    )
    log("")

    log("Rendering interior …")
    interior = render_interior(book)
    log(f"  {interior.page_count} pages · spine {interior.geometry.spine:.3f} in")
    if interior.page_count < kdp.MIN_PAGES:
        log(
            f"  note: KDP needs at least {kdp.MIN_PAGES} pages; add "
            f"{kdp.MIN_PAGES - interior.page_count} more before uploading"
        )
    if interior.page_count < kdp.SPINE_TEXT_MIN_PAGES:
        log("  note: under 79 pages, so the spine stays blank (KDP rule)")

    log("Rendering cover …")
    cover_path, spine_text = render_print_cover(book, interior.page_count)
    log(f"  {cover_path.name}" + (" · spine text" if spine_text else " · no spine text"))

    log("Rendering Kindle cover …")
    jpg_path = render_ebook_cover(book)
    log(f"  {jpg_path.name}")

    log("Building EPUB …")
    epub_path = build_epub(book, jpg_path)
    log(f"  {epub_path.name}")

    log("Writing listing and checklist …")
    listing_path, checklist_path = write_listing(book)

    proof_path = book.build_dir / f"{book.slug}-cover-proof.pdf"
    files = {
        "interior": interior.pdf_path,
        "cover": cover_path,
        "cover_proof": proof_path,
        "ebook_cover": jpg_path,
        "epub": epub_path,
        "listing": listing_path,
        "checklist": checklist_path,
    }

    log("Running preflight …")
    checks = run_preflight(book)
    write_report(book, checks)
    for check in checks:
        log("  " + check.line())

    meta_path = _write_metadata(book, interior, files)
    files["metadata"] = meta_path
    files["preflight"] = book.build_dir / "preflight.txt"

    keep = {path.resolve() for path in files.values()}
    for stale in previous:
        if stale.resolve() not in keep:
            stale.unlink(missing_ok=True)

    return BuildSummary(
        page_count=interior.page_count,
        spine=interior.geometry.spine,
        spine_text=spine_text,
        checks=checks,
        files=files,
    )
