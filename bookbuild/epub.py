"""Reflowable EPUB for Kindle, built with pandoc from the same Markdown."""

from __future__ import annotations

import html
import subprocess
from pathlib import Path

from .fonts import font_css, size_css
from .markdown import (
    BASE_EXTENSIONS,
    POETRY_EXTENSIONS,
    assemble_markdown,
    read_sources,
)

PANDOC = "pandoc"
EPUB_CSS = Path(__file__).resolve().parent.parent / "templates" / "css" / "epub.css"


def _front_html(book) -> str:
    title = html.escape(book.title)
    subtitle = html.escape(str(book.get("subtitle", "") or ""))
    author = html.escape(book.author)
    year = html.escape(str(book.get("year", "")))
    edition = html.escape(str(book.get("edition", "") or ""))
    isbn = html.escape(str(book.get("isbn", "") or ""))
    fm = book.get("frontmatter", {}) or {}
    extra = html.escape(str(fm.get("copyright_extra", "") or ""))
    dedication = html.escape(str(fm.get("dedication", "") or ""))

    blocks = [
        '<div class="title-details">'
        + (f'<p class="tp-subtitle">{subtitle}</p>' if subtitle else "")
        + f'<p class="tp-author">{author}</p>'
        + "</div>",
    ]
    if dedication:
        blocks.append(f'<div class="dedication"><p>{dedication}</p></div>')
    copyright_lines = [
        f"<p>{title}</p>",
        f"<p>Copyright &copy; {year} {author}</p>",
        "<p>All rights reserved.</p>",
        "<p>No part of this book may be reproduced, distributed, or transmitted in any "
        "form or by any means without the prior written permission of the copyright "
        "holder, except in the case of brief quotations in a review.</p>",
    ]
    if edition:
        copyright_lines.append(f"<p>{edition}</p>")
    if isbn:
        copyright_lines.append(f"<p>ISBN: {isbn}</p>")
    if extra:
        copyright_lines.append(f"<p>{extra}</p>")
    blocks.append('<div class="copyright-page">' + "".join(copyright_lines) + "</div>")
    return "\n\n".join(blocks)


def build_epub(book, cover_jpg: Path) -> Path:
    sources = read_sources(book)
    md = assemble_markdown(book, sources)
    body = _front_html(book) + "\n\n" + md
    src = book.root / ".epub-source.md"
    src.write_text(body, encoding="utf-8")

    out = book.build_dir
    out.mkdir(parents=True, exist_ok=True)
    epub_path = out / f"{book.slug}-kindle.epub"
    extra_css = out / ".epub-fonts.css"
    extra_css.write_text(font_css(book) + "\n" + size_css(), encoding="utf-8")
    fmt = POETRY_EXTENSIONS if book.profile == "poetry" else BASE_EXTENSIONS
    cmd = [
        PANDOC,
        str(src),
        "--from",
        fmt,
        "--to",
        "epub3",
        "--toc",
        f"--toc-depth={int(book.get('toc_depth', 2))}",
        "--split-level=1",
        "--epub-title-page=false",
        f"--epub-cover-image={cover_jpg}",
        f"--css={EPUB_CSS}",
        f"--css={extra_css}",
        "--metadata",
        f"title={book.title}",
        "--metadata",
        f"author={book.author}",
        "--metadata",
        f"lang={book.get('language', 'en')}",
        "--metadata",
        f"date={book.get('year', '')}",
        "-o",
        str(epub_path),
    ]
    publisher = str(book.get("publisher", "") or "")
    if publisher:
        cmd += ["--metadata", f"publisher={publisher}"]
    description = str(book.get("description_text", "") or "")
    if description:
        cmd += ["--metadata", f"description={description}"]
    try:
        proc = subprocess.run(cmd, text=True, capture_output=True, cwd=str(book.root))
    finally:
        src.unlink(missing_ok=True)
        extra_css.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError(f"pandoc EPUB build failed:\n{proc.stderr.strip()}")
    return epub_path
