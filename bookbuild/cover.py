"""Print wrap cover and Kindle cover, generated from book.yaml + page count."""

from __future__ import annotations

import html
from pathlib import Path

import pymupdf as fitz
from PIL import Image
from weasyprint import HTML

from . import kdp

REFERENCE_PT = 504.0  # design reference: a 7in-wide front panel, in points


def _esc(text: str) -> str:
    return html.escape(str(text or ""))


def _palette(book) -> dict[str, str]:
    cover = book.get("cover", {}) or {}
    defaults = {
        "tech": ("#132a36", "#22485c", "#e0a458"),
        "poetry": ("#2c2533", "#4b3d52", "#c9a227"),
        "plain": ("#1f2937", "#374151", "#d1a24a"),
    }
    bg, bg2, accent = defaults.get(book.profile, defaults["plain"])
    return {
        "bg": str(cover.get("background") or bg),
        "bg2": str(cover.get("background_2") or bg2),
        "accent": str(cover.get("accent") or accent),
        "ink": str(cover.get("ink") or "#f5f1e8"),
        "muted": str(cover.get("muted") or "#b9c3c9"),
    }


def _pattern(kind: str, pal: dict[str, str], f: float) -> str:
    if kind == "none":
        return ""
    if kind == "rings":
        return (
            "background-image:"
            "radial-gradient(circle at 78% 18%, rgba(255,255,255,0.10), transparent 42%),"
            "radial-gradient(circle at 12% 82%, rgba(255,255,255,0.07), transparent 45%),"
            "radial-gradient(circle at 50% 55%, rgba(255,255,255,0.04), transparent 60%);"
        )
    step = 26 * f
    return (
        "background-image:"
        f"repeating-linear-gradient(0deg, rgba(255,255,255,0.055) 0 1px, transparent 1px {step:.2f}px),"
        f"repeating-linear-gradient(90deg, rgba(255,255,255,0.055) 0 1px, transparent 1px {step:.2f}px);"
    )


def _front_html(book, f: float, unit: str) -> str:
    cover = book.get("cover", {}) or {}
    title = _esc(book.title)
    subtitle = _esc(book.get("subtitle", ""))
    author = _esc(book.author)
    kicker = _esc(cover.get("kicker", ""))
    tagline = _esc(cover.get("tagline", ""))
    image = str(cover.get("front_image", "") or "")

    def u(value: float) -> str:
        return f"{value:.3f}{unit}"

    img_block = ""
    if image:
        img_block = (
            f'<div class="fc-image" style="margin:{u(18*f)} auto 0;text-align:center">'
            f'<img src="{_esc(image)}" alt=""/></div>'
        )

    return f"""
<div class="front-copy">
  {'<div class="fc-kicker">' + kicker + '</div>' if kicker else ''}
  <div class="fc-title">{title}</div>
  {'<div class="fc-subtitle">' + subtitle + '</div>' if subtitle else ''}
  <div class="fc-rule"></div>
  {'<div class="fc-tagline">' + tagline + '</div>' if tagline else ''}
  {img_block}
</div>
<div class="fc-author">{author}</div>
"""


def _back_html(book, f: float, unit: str) -> str:
    cover = book.get("cover", {}) or {}
    blurb = _esc(cover.get("back_blurb", ""))
    bio = _esc(cover.get("author_bio", ""))
    author = _esc(book.author)
    publisher = _esc(book.get("publisher", ""))
    paras = "".join(
        f"<p>{chunk.strip()}</p>" for chunk in blurb.split("\n\n") if chunk.strip()
    )
    return f"""
<div class="back-copy">
  {paras if paras else '<p class="placeholder">Back cover copy goes here. Set cover.back_blurb in book.yaml.</p>'}
</div>
<div class="back-bio">
  {f'<p>{bio}</p>' if bio else ''}
  <div class="bb-rule"></div>
  <div class="bb-name">{author}</div>
  {f'<div class="bb-pub">{publisher}</div>' if publisher else ''}
</div>
<div class="barcode" style="right:{kdp.COVER_SAFE:g}in;bottom:{kdp.COVER_SAFE:g}in;
  width:{kdp.BARCODE_W:g}in;height:{kdp.BARCODE_H:g}in"></div>
"""


def cover_html(book, page_count: int) -> tuple[str, float, float, bool]:
    """Return (html, width_in, height_in, spine_text_used) for the print wrap."""
    trim_w, trim_h = book.trim
    spine = kdp.spine_width(page_count, book.paper)
    width = 2 * trim_w + spine + 2 * kdp.BLEED
    height = trim_h + 2 * kdp.BLEED
    pal = _palette(book)
    cover = book.get("cover", {}) or {}
    f = 1.0  # print design unit is a point

    mode = str(cover.get("spine_text", "auto")).lower()
    if mode == "true":
        spine_text = True
    elif mode == "false":
        spine_text = False
    else:
        spine_text = kdp.spine_text_allowed(page_count) and spine >= 0.0625

    spine_markup = ""
    if spine_text:
        spine_font = max(5.5, min(spine * 72 * 0.40, 10.5))
        spine_markup = f"""
<div class="spine-text" style="width:{trim_h:g}in;height:{spine:g}in;
  margin-left:{-trim_h / 2:g}in;margin-top:{-spine / 2:g}in;font-size:{spine_font:.2f}pt">
  <span class="st-title">{_esc(book.title)}</span>
  <span class="st-dot">&middot;</span>
  <span class="st-author">{_esc(book.author)}</span>
</div>
"""

    pattern = _pattern(str(cover.get("pattern", "auto")), pal, f)
    if cover.get("pattern", "auto") == "auto":
        pattern = _pattern("grid" if book.profile == "tech" else "rings", pal, f)

    html_doc = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"/><title>{_esc(book.title)} cover</title>
<style>
@page {{ size: {width:g}in {height:g}in; margin: 0; }}
html, body {{ margin:0; padding:0; }}
body {{ width:{width:g}in; height:{height:g}in; }}
.page {{
  position: absolute; left:0; top:0; width:{width:g}in; height:{height:g}in;
  background: linear-gradient(160deg, {pal['bg']} 0%, {pal['bg2']} 100%);
  color: {pal['ink']};
  font-family: "{book.get('typography.body_font', 'Arial')}", "Helvetica Neue", Arial, sans-serif;
  overflow: hidden;
}}
.page::before {{
  content:""; position:absolute; left:0; top:0; width:100%; height:100%;
  {pattern}
}}
.panel {{ position: absolute; top:{kdp.BLEED:g}in; height:{trim_h:g}in; }}
.back  {{ left:{kdp.BLEED:g}in; width:{trim_w:g}in; }}
.spine {{ left:{kdp.BLEED + trim_w:g}in; width:{spine:g}in; background: rgba(0,0,0,0.10);
          overflow:hidden; }}
.front {{ left:{kdp.BLEED + trim_w + spine:g}in; width:{trim_w:g}in; }}

.front-copy {{
  position:absolute; left:9%; right:9%; top:24%;
}}
.fc-kicker {{
  font-family: "{book.get('typography.heading_font', 'Arial')}", "Helvetica Neue", Arial, sans-serif;
  font-size: 8pt; letter-spacing: 0.24em; text-transform: uppercase;
  color: {pal['accent']}; margin-bottom: 1.6em;
}}
.fc-title {{
  font-family: "{book.get('typography.heading_font', 'Arial')}", "Helvetica Neue", Arial, sans-serif;
  font-size: 42pt; font-weight: 600; line-height: 1.1;
  hyphens: none; text-wrap: balance;
}}
.fc-subtitle {{
  font-size: 14pt; font-style: italic; color: {pal['muted']};
  margin-top: 0.65em; line-height: 1.35;
}}
.fc-rule {{ width: 86pt; height: 2.4pt; background: {pal['accent']}; margin: 1.7em 0; }}
.fc-tagline {{ font-size: 11pt; line-height: 1.5; color: {pal['muted']}; max-width: 88%; }}
.fc-image img {{ max-width: 100%; max-height: 3.1in; }}
.fc-author {{
  position:absolute; left:9%; right:9%; bottom:9%;
  font-family: "{book.get('typography.heading_font', 'Arial')}", "Helvetica Neue", Arial, sans-serif;
  font-size: 12.5pt; letter-spacing: 0.16em; text-transform: uppercase;
}}

.back-copy {{
  position:absolute; left:9%; right:9%; top:11%;
  font-size: 10pt; line-height: 1.55;
}}
.back-copy p {{ margin: 0 0 0.75em; text-align: left; }}
.back-copy .placeholder {{ color: {pal['muted']}; font-style: italic; }}
.back-bio {{
  position:absolute; left:9%; right:2.55in; bottom:0.4in;
  font-size: 8.6pt; line-height: 1.45; color: {pal['muted']};
}}
.back-bio p {{ margin: 0 0 0.6em; }}
.bb-rule {{ width: 42pt; height: 1.6pt; background: {pal['accent']}; margin-bottom: 0.7em; }}
.bb-name {{
  font-family: "{book.get('typography.heading_font', 'Arial')}", "Helvetica Neue", Arial, sans-serif;
  font-size: 9.6pt; letter-spacing: 0.12em; text-transform: uppercase; color: {pal['ink']};
}}
.bb-pub {{ font-size: 7.8pt; margin-top: 0.25em; }}

.spine-text {{
  position:absolute; left:50%; top:50%; transform: rotate(90deg);
  display: flex; align-items: center; justify-content: center;
  gap: 0.55em; white-space: nowrap; overflow: hidden;
  letter-spacing: 0.06em; text-transform: uppercase;
  font-family: "{book.get('typography.heading_font', 'Arial')}", "Helvetica Neue", Arial, sans-serif;
}}
.spine-text .st-dot {{ color: {pal['accent']}; }}

.barcode {{ position:absolute; background:#ffffff; }}
</style></head>
<body><div class="page">
  <div class="panel back">{_back_html(book, f, "pt")}</div>
  <div class="panel spine">{spine_markup}</div>
  <div class="panel front">{_front_html(book, f, "pt")}</div>
</div></body></html>
"""
    return html_doc, width, height, spine_text


def add_cover_guides(book, page_count: int, cover_pdf: Path, proof_pdf: Path) -> None:
    """Copy the cover PDF and draw trim, safe-area and spine guides on the copy."""
    import shutil

    shutil.copyfile(cover_pdf, proof_pdf)
    trim_w, trim_h = book.trim
    spine = kdp.spine_width(page_count, book.paper)
    pdf = fitz.open(str(proof_pdf))
    page = pdf[0]
    inch = 72.0
    x0, y0 = kdp.BLEED * inch, kdp.BLEED * inch
    trim_rect = fitz.Rect(
        x0, y0, x0 + (2 * trim_w + spine) * inch, y0 + trim_h * inch
    )
    safe = kdp.COVER_SAFE * inch
    safe_rect = fitz.Rect(
        trim_rect.x0 + safe,
        trim_rect.y0 + safe,
        trim_rect.x1 - safe,
        trim_rect.y1 - safe,
    )
    sy0, sy1 = trim_rect.y0, trim_rect.y1
    sx0 = x0 + trim_w * inch
    sx1 = sx0 + spine * inch
    red = (0.85, 0.1, 0.1)
    blue = (0.05, 0.35, 0.8)
    green = (0.05, 0.55, 0.2)
    page.draw_rect(trim_rect, color=red, width=0.7, dashes="[3 3] 0")
    page.draw_rect(safe_rect, color=blue, width=0.7, dashes="[3 3] 0")
    page.draw_line(fitz.Point(sx0, sy0), fitz.Point(sx0, sy1), color=green, width=0.7, dashes="[3 3] 0")
    page.draw_line(fitz.Point(sx1, sy0), fitz.Point(sx1, sy1), color=green, width=0.7, dashes="[3 3] 0")
    page.insert_text(fitz.Point(x0 + 4, y0 - 3), "trim", fontsize=6, color=red)
    page.insert_text(fitz.Point(safe_rect.x0 + 4, safe_rect.y0 - 3), "safe area", fontsize=6, color=blue)
    page.insert_text(fitz.Point(sx0 + 2, y0 - 3), f"spine {spine:.3f}in", fontsize=6, color=green)
    pdf.saveIncr()
    pdf.close()


def render_print_cover(book, page_count: int) -> tuple[Path, bool]:
    doc_html, width, height, spine_text = cover_html(book, page_count)
    out = book.build_dir
    out.mkdir(parents=True, exist_ok=True)
    pdf_path = out / f"{book.slug}-paperback-cover.pdf"
    HTML(string=doc_html, base_url=str(book.root)).write_pdf(str(pdf_path))
    proof = out / f"{book.slug}-cover-proof.pdf"
    add_cover_guides(book, page_count, pdf_path, proof)
    (out / "cover.json").write_text(
        f'{{"width_in": {width:.4f}, "height_in": {height:.4f}, '
        f'"spine_in": {kdp.spine_width(page_count, book.paper):.4f}, '
        f'"spine_text": {str(spine_text).lower()}, "page_count": {page_count}}}',
        encoding="utf-8",
    )
    return pdf_path, spine_text


def ebook_cover_html(book) -> tuple[str, int, int]:
    w_px = int(book.get("ebook.cover_width_px", 1600))
    h_px = int(book.get("ebook.cover_height_px", 2560))
    pal = _palette(book)
    cover = book.get("cover", {}) or {}
    f = w_px / REFERENCE_PT  # design units are points; ebook scales to pixels

    pattern = _pattern(
        str(cover.get("pattern", "auto")) if cover.get("pattern", "auto") != "auto"
        else ("grid" if book.profile == "tech" else "rings"),
        pal,
        f,
    )
    front = _front_html(book, f, "px")
    doc = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"/><title>{_esc(book.title)}</title>
<style>
@page {{ size: {w_px}px {h_px}px; margin: 0; }}
html, body {{ margin:0; padding:0; }}
body {{ width:{w_px}px; height:{h_px}px; }}
.page {{ position:absolute; left:0; top:0; width:{w_px}px; height:{h_px}px;
  background: linear-gradient(160deg, {pal['bg']} 0%, {pal['bg2']} 100%);
  color:{pal['ink']}; overflow:hidden;
  font-family: "{book.get('typography.body_font', 'Arial')}", "Helvetica Neue", Arial, sans-serif; }}
.page::before {{ content:""; position:absolute; left:0; top:0; width:100%; height:100%; {pattern} }}
.front-copy {{ position:absolute; left:9%; right:9%; top:23%; }}
.fc-kicker {{ font-family: "{book.get('typography.heading_font', 'Arial')}", "Helvetica Neue", Arial, sans-serif;
  font-size:{8 * f:.1f}px; letter-spacing:0.24em; text-transform:uppercase;
  color:{pal['accent']}; margin-bottom:{1.6 * f:.1f}px; }}
.fc-title {{ font-family: "{book.get('typography.heading_font', 'Arial')}", "Helvetica Neue", Arial, sans-serif;
  font-size:{42 * f:.1f}px; font-weight:600; line-height:1.08; hyphens:none; }}
.fc-subtitle {{ font-size:{14 * f:.1f}px; font-style:italic; color:{pal['muted']};
  margin-top:{0.65 * f:.1f}px; line-height:1.35; }}
.fc-rule {{ width:{86 * f:.1f}px; height:{2.4 * f:.1f}px; background:{pal['accent']};
  margin:{1.7 * f:.1f}px 0; }}
.fc-tagline {{ font-size:{11 * f:.1f}px; line-height:1.5; color:{pal['muted']}; max-width:88%; }}
.fc-image img {{ max-width:100%; }}
.fc-author {{ position:absolute; left:9%; right:9%; bottom:9%;
  font-family: "{book.get('typography.heading_font', 'Arial')}", "Helvetica Neue", Arial, sans-serif;
  font-size:{12.5 * f:.1f}px; letter-spacing:0.16em; text-transform:uppercase; }}
</style></head><body><div class="page">{front}</div></body></html>
"""
    return doc, w_px, h_px


def render_ebook_cover(book) -> Path:
    doc_html, w_px, h_px = ebook_cover_html(book)
    out = book.build_dir
    out.mkdir(parents=True, exist_ok=True)
    tmp_pdf = out / ".ebook-cover.pdf"
    HTML(string=doc_html, base_url=str(book.root)).write_pdf(str(tmp_pdf))
    pdf = fitz.open(str(tmp_pdf))
    page = pdf[0]
    zoom = w_px / page.rect.width
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    png = out / ".ebook-cover.png"
    pix.save(str(png))
    pdf.close()
    jpg = out / f"{book.slug}-kindle-cover.jpg"
    with Image.open(png) as im:
        im = im.convert("RGB")
        if im.size != (w_px, h_px):
            im = im.resize((w_px, h_px), Image.LANCZOS)
        im.save(jpg, "JPEG", quality=92, optimize=True, dpi=(300, 300))
    tmp_pdf.unlink(missing_ok=True)
    png.unlink(missing_ok=True)
    return jpg
