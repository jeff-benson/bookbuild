"""Generate the copy-paste listing sheet and an upload checklist."""

from __future__ import annotations

import html
import json
import re
from datetime import date
from pathlib import Path

from . import kdp

TAG_RE = re.compile(r"<[^>]+>")
BREAK_RE = re.compile(r"</(p|div|li|h\d)>|<br\s*/?>", re.I)


def plain_description(book) -> str:
    text = str(book.get("description_text", "") or "").strip()
    if text:
        return text
    raw = str(book.get("description_html", "") or "")
    if not raw:
        return ""
    text = BREAK_RE.sub("\n\n", raw)
    text = TAG_RE.sub("", text)
    text = html.unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    chunks: list[str] = []
    for line in lines:
        if line:
            chunks.append(line)
    return "\n\n".join(chunks).strip()


def _wrap(text: str, width: int = 78, indent: str = "    ") -> str:
    out: list[str] = []
    for para in text.split("\n\n"):
        words = para.split()
        line = ""
        for word in words:
            if len(line) + len(word) + 1 > width:
                out.append(indent + line)
                line = word
            else:
                line = f"{line} {word}".strip()
        if line:
            out.append(indent + line)
        out.append("")
    return "\n".join(out).rstrip()


def listing_text(book) -> str:
    geom = {}
    geom_path = book.build_dir / "geometry.json"
    if geom_path.is_file():
        geom = json.loads(geom_path.read_text(encoding="utf-8"))
    pages = geom.get("page_count")
    desc_html = str(book.get("description_html", "") or "").strip()
    desc_plain = plain_description(book)
    categories = book.get("categories", []) or []
    keywords = book.get("keywords", []) or []
    trim_w, trim_h = book.trim
    price = float(book.get("print.price_usd", 0) or 0)
    ebook_price = float(book.get("ebook.price_usd", 0) or 0)

    lines = [
        f"KDP LISTING SHEET: {book.title.upper()}",
        "=" * 78,
        "",
        "Copy these values into KDP (kdp.amazon.com), one format at a time.",
        "Every value here comes from book.yaml and the built files.",
        "",
        "SHARED DETAILS",
        "-" * 78,
        f"Language:        {book.get('language', 'en')}",
        f"Title:           {book.title}",
        f"Subtitle:        {book.get('subtitle') or '(none)'}",
        f"Author:          {book.author}",
        f"Edition:         {book.get('edition') or '(none)'}",
        f"Publisher:       {book.get('publisher') or '(none)'}",
        f"ISBN:            {book.get('isbn') or '(get a free KDP ISBN)'}",
    ]
    if pages:
        lines.append(f"Page count:      {pages}")
    lines += [
        "",
        "Categories:",
        *[f"  {i}. {c}" for i, c in enumerate(categories, 1)],
        "",
        "Keywords (one per box):",
        *[f"  {i}. {k}" for i, k in enumerate(keywords, 1)],
        "",
        "PAPERBACK",
        "-" * 78,
        f"Ink and paper:   {kdp.PAPERS[book.paper].label}",
        f"Trim size:       {trim_w:g} x {trim_h:g} in",
        "Bleed:           No bleed",
        f"Spine width:     {geom.get('spine_in', kdp.spine_width(pages or 0, book.paper)):.3f} in",
        f"List price:      ${price:.2f}" if price else "List price:      (set in book.yaml: print.price_usd)",
        "Expanded distribution: " + ("yes" if book.get("print.expanded_distribution") else "no"),
        "",
        "Description (HTML view):",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        desc_html or "(set description_html in book.yaml)",
        "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",
        "",
        "Description (plain):",
        _wrap(desc_plain or "(empty)"),
        "",
        "KINDLE EBOOK",
        "-" * 78,
        "Manuscript:      EPUB (reflowable)",
        f"Cover:           {book.get('ebook.cover_width_px')} x {book.get('ebook.cover_height_px')} px JPEG",
        "DRM:             " + ("yes" if book.get("ebook.drm") else "no"),
        "KDP Select:      " + ("yes" if book.get("ebook.kdp_select") else "no"),
        f"List price:      ${ebook_price:.2f}" if ebook_price else "List price:      (set in book.yaml: ebook.price_usd)",
        "",
    ]
    return "\n".join(lines)


def checklist_markdown(book) -> str:
    geom = {}
    geom_path = book.build_dir / "geometry.json"
    if geom_path.is_file():
        geom = json.loads(geom_path.read_text(encoding="utf-8"))
    pages = geom.get("page_count")
    trim_w, trim_h = book.trim
    spine = geom.get("spine_in", kdp.spine_width(pages or 0, book.paper))
    price = float(book.get("print.price_usd", 0) or 0)
    ebook_price = float(book.get("ebook.price_usd", 0) or 0)
    slug = book.slug
    try:
        rel = book.root.relative_to(Path.cwd())
    except ValueError:
        rel = book.root

    return f"""# KDP upload checklist — {book.title}

Generated {date.today().isoformat()} by bookbuild. Values come from `book.yaml`
and from the actual built files, so the cover spine always matches the page count.

**Upload files** (in `build/`):

- `{slug}-paperback-interior.pdf` — interior, {pages} pages
- `{slug}-paperback-cover.pdf` — wrap cover, spine {spine:.3f} in
- `{slug}-kindle.epub` — eBook manuscript
- `{slug}-kindle-cover.jpg` — eBook cover

**Before uploading:** run `./bookbuild.sh preflight {rel}` and fix every FAIL.
Order a printed proof before publishing.

## Paperback

- [ ] Bookshelf → Create → Create paperback
- [ ] Language: {book.get('language', 'en')}
- [ ] Title: {book.title}
- [ ] Subtitle: {book.get('subtitle') or '(leave empty)'}
- [ ] Author: {book.author}
- [ ] Description: paste from `listing.txt`
- [ ] Publishing rights: I own the copyright and hold the necessary publishing rights
- [ ] Reading age / audience: as appropriate for this book
- [ ] Categories and keywords: copy from `listing.txt`
- [ ] Print ISBN: Get a free KDP ISBN
- [ ] Ink and paper: {kdp.PAPERS[book.paper].label}
- [ ] Trim size: {trim_w:g} x {trim_h:g} in
- [ ] Bleed: No bleed
- [ ] Cover finish: {book.get('print.finish', 'matte')}
- [ ] Manuscript: upload `{slug}-paperback-interior.pdf`
- [ ] Cover: upload `{slug}-paperback-cover.pdf`
- [ ] Previewer: check every page, then Approve
- [ ] List price: {"$%.2f" % price if price else "set print.price_usd"}
- [ ] Publish, or Save as Draft and order a proof

## Kindle eBook

- [ ] Bookshelf → Create → Create eBook
- [ ] Details: same title, author, description, categories, keywords
- [ ] Manuscript: upload `{slug}-kindle.epub`
- [ ] Cover: upload `{slug}-kindle-cover.jpg`
- [ ] Previewer: check every page
- [ ] Royalty: 70% only if the price is $2.99–$12.99 and at least 20% below print
- [ ] List price: {"$%.2f" % ebook_price if ebook_price else "set ebook.price_usd"}
- [ ] Publish, or Save as Draft

## After publishing

- [ ] Check the Look Inside preview on the product page
- [ ] Link the paperback and eBook editions on the Bookshelf
- [ ] Keep `book.yaml` with the manuscript; rebuild after any text change
"""


def write_listing(book) -> tuple[Path, Path]:
    out = book.build_dir
    out.mkdir(parents=True, exist_ok=True)
    listing = out / "listing.txt"
    listing.write_text(listing_text(book), encoding="utf-8")
    checklist = out / "checklist.md"
    checklist.write_text(checklist_markdown(book), encoding="utf-8")
    return listing, checklist
