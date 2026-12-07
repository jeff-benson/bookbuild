"""Assemble the print interior: front matter, TOC, styled body, PDF."""

from __future__ import annotations

import html
import json
from dataclasses import dataclass, field, replace
from pathlib import Path

import pymupdf
from weasyprint import HTML

from . import kdp
from .fonts import font_css, size_css
from .markdown import (
    Heading,
    assemble_markdown,
    collect_headings,
    highlighting_css,
    read_sources,
    run_pandoc,
)

CSS_DIR = Path(__file__).resolve().parent.parent / "templates" / "css"


@dataclass(frozen=True)
class Geometry:
    page_count: int
    trim_w: float
    trim_h: float
    inside: float
    outside: float
    top: float
    bottom: float
    paper: str

    @property
    def spine(self) -> float:
        return kdp.spine_width(self.page_count, self.paper)

    @property
    def cover_w(self) -> float:
        return round(2 * self.trim_w + self.spine + 2 * kdp.BLEED, 4)

    @property
    def cover_h(self) -> float:
        return round(self.trim_h + 2 * kdp.BLEED, 4)


@dataclass
class InteriorResult:
    pdf_path: Path
    page_count: int
    geometry: Geometry
    headings: list[Heading] = field(default_factory=list)


def compute_geometry(book, page_count: int) -> Geometry:
    trim_w, trim_h = book.trim
    typo = book.get("typography", {})
    margins = typo.get("margins_in", {}) or {}
    outside = float(margins.get("outside", 0.7))
    top = float(margins.get("top", 0.8))
    bottom = float(margins.get("bottom", 0.8))
    inside_cfg = margins.get("inside")
    inside = float(inside_cfg) if inside_cfg is not None else outside + 0.25
    inside = max(inside, kdp.min_gutter(max(page_count, kdp.MIN_PAGES)))
    outside = max(outside, 0.25)
    top = max(top, 0.5)
    bottom = max(bottom, 0.5)
    return Geometry(
        page_count=page_count,
        trim_w=trim_w,
        trim_h=trim_h,
        inside=round(inside, 3),
        outside=round(outside, 3),
        top=round(top, 3),
        bottom=round(bottom, 3),
        paper=book.paper,
    )


def _css_str(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def base_css(book, geom: Geometry) -> str:
    typo = book.get("typography", {})
    tokens = {
        "body_font": typo.get("body_font", "Arial"),
        "heading_font": typo.get("heading_font", "Arial"),
        "mono_font": typo.get("mono_font", "Courier New"),
        "body_size": str(typo.get("body_size", 10.5)),
        "line_height": str(typo.get("line_height", 1.5)),
        "align": str(typo.get("align", "justify")),
        "hyphenate": "auto" if typo.get("hyphenate", True) else "manual",
        "chapter_label": str(book.get("chapter_label", "") or "Chapter"),
        "book_title": _css_str(book.title),
        "accent": str(book.get("cover.accent", "#d9a441")),
        "trim_w": f"{geom.trim_w:g}",
        "trim_h": f"{geom.trim_h:g}",
        "inside": f"{geom.inside:g}",
        "outside": f"{geom.outside:g}",
        "top": f"{geom.top:g}",
        "bottom": f"{geom.bottom:g}",
    }
    css = (CSS_DIR / "base.css").read_text(encoding="utf-8")
    for key, value in tokens.items():
        css = css.replace("{{" + key + "}}", value)
    profile = CSS_DIR / f"{book.profile}.css"
    if profile.is_file():
        extra = profile.read_text(encoding="utf-8")
        for key, value in tokens.items():
            extra = extra.replace("{{" + key + "}}", value)
        css += "\n" + extra
    css += "\n" + geometry_css(book, geom)
    css += "\n/* per-word font and size spans */\n" + font_css(book) + "\n" + size_css()
    if book.profile != "poetry":
        css += "\n" + highlighting_css()
    return css


def geometry_css(book, geom: Geometry) -> str:
    """Page geometry and running heads, generated from the actual page count."""
    start = book.get("chapter_start", "page")
    if start not in ("page", "right", "auto"):
        start = "page"
    folio = book.get("typography.folio", "center")
    heads = bool(book.get("typography.running_heads", True))
    head_font = str(book.get("typography.heading_font", "Arial")).replace('"', "")
    title_css = _css_str(book.title)

    parts = [
        f"@page {{ size: {geom.trim_w:g}in {geom.trim_h:g}in; }}",
        f"@page :left  {{ margin-left: {geom.outside:g}in; margin-right: {geom.inside:g}in;"
        f" margin-top: {geom.top:g}in; margin-bottom: {geom.bottom:g}in; }}",
        f"@page :right {{ margin-left: {geom.inside:g}in; margin-right: {geom.outside:g}in;"
        f" margin-top: {geom.top:g}in; margin-bottom: {geom.bottom:g}in; }}",
        "@page :blank { @top-left { content: none } @top-right { content: none }"
        " @bottom-left { content: none } @bottom-center { content: none }"
        " @bottom-right { content: none } }",
        "@page front { @top-left { content: none } @top-right { content: none }"
        " @bottom-left { content: none } @bottom-center { content: none }"
        " @bottom-right { content: none } }",
        "@page main { counter-increment: bpage; }",
        "@page main:blank { @top-left { content: none } @top-right { content: none }"
        " @bottom-left { content: none } @bottom-center { content: none }"
        " @bottom-right { content: none } }",
    ]

    if folio == "outer":
        parts.append(
            "@page main:right { @bottom-right { content: counter(bpage);"
            " font-size: 9pt; color: #444; } }"
        )
        parts.append(
            "@page main:left { @bottom-left { content: counter(bpage);"
            " font-size: 9pt; color: #444; } }"
        )
    elif folio == "center":
        parts.append(
            "@page main { @bottom-center { content: counter(bpage);"
            " font-size: 9pt; color: #444; } }"
        )

    if heads:
        parts.append(
            "@page main:right { @top-right { content: string(chapter);"
            f' font-family: "{head_font}", sans-serif; font-size: 7.8pt;'
            " letter-spacing: 0.08em; text-transform: uppercase; color: #7a7a7a; } }"
        )
        parts.append(
            "@page main:left { @top-left {"
            f' content: "{title_css}"; font-family: "{head_font}", sans-serif;'
            " font-size: 7.8pt; letter-spacing: 0.08em;"
            " text-transform: uppercase; color: #7a7a7a; } }"
        )

    css = "\n".join(parts)
    css += f"\n.chapters h1 {{ break-before: {start}; }}"
    css += f"\n.part-page {{ break-before: {start}; }}"
    return css


def _front_block(book) -> str:
    fm = book.get("frontmatter", {}) or {}
    title = html.escape(book.title)
    subtitle = html.escape(str(book.get("subtitle", "") or ""))
    author = html.escape(book.author)
    publisher = html.escape(str(book.get("publisher", "") or ""))
    edition = html.escape(str(book.get("edition", "") or ""))
    year = html.escape(str(book.get("year", "")))
    isbn = html.escape(str(book.get("isbn", "") or ""))

    parts: list[str] = []
    if not fm.get("skip_title_page"):
        parts.append(
            '<section class="half-title">'
            f'<div class="ht-title">{title}</div>'
            "</section>"
        )
        parts.append(
            '<section class="title-page">'
            f'<div class="tp-kicker">{publisher}</div>'
            f'<div class="tp-title">{title}</div>'
            + (f'<div class="tp-subtitle">{subtitle}</div>' if subtitle else "")
            + '<div class="tp-rule"></div>'
            f'<div class="tp-author">{author}</div>'
            f'<div class="tp-imprint">{edition}</div>'
            "</section>"
        )

    copyright_bits = [
        f"<p>{title}</p>",
        f"<p>Copyright &copy; {year} {author}</p>",
        "<p>All rights reserved.</p>",
        "<p>No part of this book may be reproduced, distributed, or transmitted in any "
        "form or by any means without the prior written permission of the copyright "
        "holder, except in the case of brief quotations in a review.</p>",
    ]
    if edition:
        copyright_bits.append(f"<p>{edition}</p>")
    if isbn:
        copyright_bits.append(f"<p>ISBN: {isbn}</p>")
    if publisher:
        copyright_bits.append(f"<p>{publisher}</p>")
    extra = str(fm.get("copyright_extra", "") or "").strip()
    if extra:
        for para in extra.split("\n\n"):
            copyright_bits.append(f"<p>{html.escape(para.strip())}</p>")
    parts.append(
        '<section class="copyright-page">'
        + "\n".join(copyright_bits)
        + "</section>"
    )

    if fm.get("dedication"):
        parts.append(
            '<section class="dedication-page"><p class="dedication">'
            + html.escape(str(fm["dedication"]))
            + "</p></section>"
        )
    if fm.get("epigraph"):
        source = html.escape(str(fm.get("epigraph_source", "") or ""))
        parts.append(
            '<section class="epigraph-page"><blockquote class="epigraph">'
            + html.escape(str(fm["epigraph"])).replace("\n", "<br/>")
            + "</blockquote>"
            + (f'<p class="epigraph-source">{source}</p>' if source else "")
            + "</section>"
        )
    return "\n".join(parts)


def _toc_block(book, headings: list[Heading], pages: dict[str, str]) -> str:
    items: list[str] = []
    for h in headings:
        label = html.escape(h.title)
        pg = html.escape(pages.get(h.id, ""))
        if h.kind == "part":
            items.append(
                f'<li class="toc-part"><a href="#{h.id}">'
                f'<span class="t">{label}</span><span class="dots"></span>'
                f'<span class="pg">{pg}</span></a></li>'
            )
        else:
            cls = f"toc-h{h.level}"
            items.append(
                f'<li class="{cls}"><a href="#{h.id}">'
                f'<span class="t">{label}</span><span class="dots"></span>'
                f'<span class="pg">{pg}</span></a></li>'
            )
    if not items:
        return ""
    return (
        '<nav class="toc-page" id="toc">'
        f'<h2 class="toc-title">{html.escape(str(book.get("toc_title", "Contents")))}</h2>'
        '<ul class="toc">'
        + "\n".join(items)
        + "</ul></nav>"
    )


def _backmatter_block(book) -> str:
    bm = book.get("backmatter", {}) or {}
    parts: list[str] = []
    if bm.get("about_author"):
        text = html.escape(str(bm["about_author"]))
        paras = "".join(f"<p>{p.strip()}</p>" for p in text.split("\n\n") if p.strip())
        parts.append(f'<section class="bm-section"><h1>About the Author</h1>{paras}</section>')
    also = bm.get("also_by") or []
    if also:
        items = "".join(f"<li>{html.escape(str(x))}</li>" for x in also)
        parts.append(
            f'<section class="bm-section"><h1>Also by {html.escape(book.author)}</h1>'
            f'<ul class="also-by">{items}</ul></section>'
        )
    if bm.get("colophon"):
        text = html.escape(str(bm["colophon"]))
        parts.append(f'<section class="bm-section"><h1>Colophon</h1><p>{text}</p></section>')
    if not parts:
        return ""
    return '<div class="backmatter">' + "\n".join(parts) + "</div>"


def assemble_html(book, body_html: str, geom: Geometry, headings: list[Heading], toc_pages: dict[str, str]) -> str:
    css = base_css(book, geom)
    description = html.escape(str(book.get("description_text", "") or ""))[:400]
    front = _front_block(book)
    toc = _toc_block(book, headings, toc_pages)
    back = _backmatter_block(book)
    numbered = "numbered" if book.get("numbered_chapters") else ""
    return f"""<!DOCTYPE html>
<html lang="{html.escape(str(book.get('language', 'en')))}">
<head>
<meta charset="utf-8"/>
<title>{html.escape(book.title)}</title>
<meta name="author" content="{html.escape(book.author)}"/>
<meta name="description" content="{description}"/>
<meta name="generator" content="bookbuild"/>
<style>
{css}
</style>
</head>
<body class="profile-{html.escape(book.profile)} {numbered}">
<div class="front">
{front}
{toc}
</div>
<main class="main">
<div class="chapters">
{body_html}
</div>
{back}
</main>
</body>
</html>
"""


def _box_text(box) -> list[str]:
    out: list[str] = []
    text = getattr(box, "text", None)
    if text:
        out.append(text)
    for child in getattr(box, "children", None) or []:
        out.extend(_box_text(child))
    return out


def _page_folio(page) -> str | None:
    """Read the printed folio out of the page's margin boxes, if any."""
    for node in _walk(page._page_box):
        if type(node).__name__ == "MarginBox":
            text = "".join(_box_text(node)).strip()
            if text.isdigit():
                return text
    return None


def _walk(box):
    yield box
    for child in getattr(box, "children", None) or []:
        yield from _walk(child)


def _task_lists(body_html: str) -> str:
    body_html = body_html.replace(
        '<label><input type="checkbox" checked="" />', '<label class="task done">'
    )
    return body_html.replace(
        '<label><input type="checkbox" />', '<label class="task">'
    )


def render_interior(book) -> InteriorResult:
    md = assemble_markdown(book, read_sources(book))
    body_html = _task_lists(run_pandoc(book, md))
    headings = collect_headings(body_html, int(book.get("toc_depth", 2)))

    geom = compute_geometry(book, kdp.MIN_PAGES)
    toc_pages: dict[str, str] = {}
    doc = None
    for _ in range(6):
        page = assemble_html(book, body_html, geom, headings, toc_pages)
        doc = HTML(string=page, base_url=str(book.root)).render()
        new_pages = len(doc.pages)
        new_geom = compute_geometry(book, new_pages)

        anchors = {}
        folios: list[str | None] = []
        for index, rendered in enumerate(doc.pages):
            for anchor in getattr(rendered, "anchors", {}) or {}:
                anchors.setdefault(anchor, index)
            folios.append(_page_folio(rendered))

        first_index = min(anchors.values()) if anchors else 0
        new_toc: dict[str, str] = {}
        for h in headings:
            index = anchors.get(h.id)
            if index is None:
                new_toc[h.id] = toc_pages.get(h.id, "")
                continue
            folio = folios[index] if index < len(folios) else None
            new_toc[h.id] = folio or str(index - first_index + 1)

        if new_geom == geom and new_toc == toc_pages:
            break
        geom = new_geom
        toc_pages = new_toc

    assert doc is not None
    out = book.build_dir
    out.mkdir(parents=True, exist_ok=True)
    pdf_path = out / f"{book.slug}-paperback-interior.pdf"
    doc.write_pdf(str(pdf_path))

    page_count = len(doc.pages)
    if book.get("pad_to_even", True) and page_count % 2 == 1:
        pdf = pymupdf.open(str(pdf_path))
        rect = pdf[0].rect
        pdf.new_page(width=rect.width, height=rect.height)
        tmp = out / ".padded.pdf"
        pdf.save(str(tmp))
        pdf.close()
        tmp.replace(pdf_path)
        page_count += 1
        geom = replace(geom, page_count=page_count)

    (out / "geometry.json").write_text(
        json.dumps(
            {
                "page_count": page_count,
                "trim": [geom.trim_w, geom.trim_h],
                "margins_in": {
                    "inside": geom.inside,
                    "outside": geom.outside,
                    "top": geom.top,
                    "bottom": geom.bottom,
                },
                "paper": geom.paper,
                "spine_in": geom.spine,
                "cover_in": [geom.cover_w, geom.cover_h],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return InteriorResult(
        pdf_path=pdf_path,
        page_count=page_count,
        geometry=geom,
        headings=headings,
    )
