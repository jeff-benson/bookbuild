"""Preflight: check built files against KDP's mechanical requirements."""

from __future__ import annotations

import json
import posixpath
import zipfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

import pymupdf as fitz
from PIL import Image

from . import kdp

PASS, WARN, FAIL, SKIP = "PASS", "WARN", "FAIL", "SKIP"


@dataclass
class Check:
    name: str
    status: str
    detail: str = ""

    def line(self) -> str:
        mark = {"PASS": "  ok  ", "WARN": " warn ", "FAIL": " FAIL ", "SKIP": " skip "}[self.status]
        return f"[{mark}] {self.name}" + (f" — {self.detail}" if self.detail else "")


def _pdf(path: Path):
    return fitz.open(str(path))


def _fonts(path: Path) -> dict[str, str]:
    doc = _pdf(path)
    fonts: dict[str, str] = {}
    try:
        for page in doc:
            for info in page.get_fonts(full=True):
                basefont = info[3] or f"font-{info[0]}"
                ext = info[1] or "n/a"
                fonts[str(basefont)] = ext
    finally:
        doc.close()
    return fonts


def _min_image_dpi(path: Path) -> tuple[float, int]:
    doc = _pdf(path)
    worst = 10000.0
    count = 0
    seen: set[int] = set()
    try:
        for page in doc:
            for info in page.get_images(full=True):
                xref = info[0]
                if xref in seen:
                    continue
                seen.add(xref)
                width_px = info[2]
                try:
                    bbox = page.get_image_bbox(info)
                except Exception:
                    continue
                if bbox.width <= 0:
                    continue
                count += 1
                dpi = width_px / (bbox.width / 72.0)
                worst = min(worst, dpi)
    finally:
        doc.close()
    return (worst if count else 0.0), count


def check_interior(book, path: Path, geom: dict) -> list[Check]:
    checks: list[Check] = []
    if not path.is_file():
        return [Check("interior PDF", FAIL, f"missing: {path}")]

    doc = _pdf(path)
    pages = doc.page_count
    rect = doc[0].rect
    doc.close()
    width_in, height_in = rect.width / 72, rect.height / 72
    trim_w, trim_h = book.trim

    size_ok = abs(width_in - trim_w) < 0.02 and abs(height_in - trim_h) < 0.02
    checks.append(
        Check(
            "interior trim size",
            PASS if size_ok else FAIL,
            f"{width_in:.3f} x {height_in:.3f} in (want {trim_w:g} x {trim_h:g})",
        )
    )

    if pages < kdp.MIN_PAGES:
        need = kdp.MIN_PAGES - pages
        checks.append(
            Check(
                "interior page count",
                FAIL,
                f"{pages} pages; KDP needs at least {kdp.MIN_PAGES} — add {need} more",
            )
        )
    elif pages > kdp.PAPERS[book.paper].safe_max_pages:
        checks.append(
            Check(
                "interior page count",
                WARN,
                f"{pages} pages is above the conservative {kdp.PAPERS[book.paper].safe_max_pages} "
                "ceiling for this paper type; verify KDP's limit for your trim",
            )
        )
    else:
        checks.append(Check("interior page count", PASS, f"{pages} pages"))

    need_gutter = kdp.min_gutter(pages)
    margins = geom.get("margins_in", {})
    inside = float(margins.get("inside", 0))
    outer_min = min(
        float(margins.get("outside", 0)),
        float(margins.get("top", 0)),
        float(margins.get("bottom", 0)),
    )
    gutter_ok = inside + 1e-6 >= need_gutter
    checks.append(
        Check(
            "interior margins",
            PASS if gutter_ok and outer_min >= kdp.COVER_SAFE else FAIL,
            f"inside {inside:.3f}in (min {need_gutter:.3f}), outside/top/bottom min "
            f"{outer_min:.3f}in (min {kdp.COVER_SAFE})",
        )
    )

    fonts = _fonts(path)
    missing = [name for name, ext in fonts.items() if ext in ("n/a", "", "Type1")]
    checks.append(
        Check(
            "interior fonts embedded",
            PASS if not missing else FAIL,
            f"{len(fonts)} fonts" + (f"; not embedded: {', '.join(missing[:3])}" if missing else ""),
        )
    )

    dpi, images = _min_image_dpi(path)
    if images == 0:
        checks.append(Check("interior image resolution", PASS, "no raster images"))
    else:
        status = PASS if dpi >= 300 else WARN
        checks.append(
            Check(
                "interior image resolution",
                status,
                f"{images} images, lowest ~{dpi:.0f} dpi" + (" (want 300+)" if dpi < 300 else ""),
            )
        )

    size_mb = path.stat().st_size / (1024 * 1024)
    checks.append(
        Check(
            "interior file size",
            PASS if size_mb < 650 else FAIL,
            f"{size_mb:.1f} MB (KDP limit 650 MB)",
        )
    )
    return checks


def check_cover(book, path: Path, page_count: int) -> list[Check]:
    checks: list[Check] = []
    if not path.is_file():
        return [Check("cover PDF", FAIL, f"missing: {path}")]

    expected_w, expected_h = kdp.cover_size(*book.trim, page_count, book.paper)
    doc = _pdf(path)
    pages = doc.page_count
    rect = doc[0].rect
    doc.close()
    width_in, height_in = rect.width / 72, rect.height / 72
    checks.append(
        Check("cover pages", PASS if pages == 1 else FAIL, f"{pages} page(s)")
    )
    ok_w = abs(width_in - expected_w) < 0.02
    ok_h = abs(height_in - expected_h) < 0.02
    checks.append(
        Check(
            "cover size",
            PASS if ok_w and ok_h else FAIL,
            f"{width_in:.3f} x {height_in:.3f} in (want {expected_w:.3f} x "
            f"{expected_h:.3f} for {page_count} pages / {kdp.spine_width(page_count, book.paper):.3f}in spine)",
        )
    )

    fonts = _fonts(path)
    missing = [name for name, ext in fonts.items() if ext in ("n/a", "", "Type1")]
    checks.append(
        Check(
            "cover fonts embedded",
            PASS if not missing else FAIL,
            f"{len(fonts)} fonts" + (f"; not embedded: {', '.join(missing[:3])}" if missing else ""),
        )
    )

    size_mb = path.stat().st_size / (1024 * 1024)
    checks.append(
        Check("cover file size", PASS if size_mb < 40 else WARN, f"{size_mb:.1f} MB (KDP limit 40 MB)")
    )
    return checks


def check_ebook_cover(book, path: Path) -> list[Check]:
    if not path.is_file():
        return [Check("Kindle cover JPG", FAIL, f"missing: {path}")]
    with Image.open(path) as im:
        width, height = im.size
        mode = im.mode
    target = (int(book.get("ebook.cover_width_px", 1600)), int(book.get("ebook.cover_height_px", 2560)))
    exact = (width, height) == target
    ratio = height / width if width else 0
    checks = [
        Check(
            "Kindle cover JPG",
            PASS if exact else WARN,
            f"{width} x {height} px, {mode}" + ("" if exact else f" (target {target[0]} x {target[1]})"),
        ),
        Check(
            "Kindle cover ratio",
            PASS if abs(ratio - 1.6) < 0.02 else WARN,
            f"1:{ratio:.3f} (KDP ideal 1:1.6)",
        ),
    ]
    size_mb = path.stat().st_size / (1024 * 1024)
    checks.append(
        Check("Kindle cover size", PASS if size_mb < 50 else FAIL, f"{size_mb:.1f} MB (limit 50 MB)")
    )
    return checks


def check_epub(path: Path) -> list[Check]:
    if not path.is_file():
        return [Check("EPUB", FAIL, f"missing: {path}")]

    checks: list[Check] = []
    try:
        with zipfile.ZipFile(path) as zf:
            infos = zf.infolist()
            names = zf.namelist()
            first = infos[0]
            mimetype_ok = (
                first.filename == "mimetype"
                and first.compress_type == zipfile.ZIP_STORED
                and zf.read("mimetype") == b"application/epub+zip"
            )
            checks.append(
                Check(
                    "EPUB mimetype",
                    PASS if mimetype_ok else FAIL,
                    "first entry, stored, correct value" if mimetype_ok else "mimetype is wrong or not first",
                )
            )
            if "META-INF/container.xml" not in names:
                checks.append(Check("EPUB container", FAIL, "META-INF/container.xml missing"))
                return checks
            container = ET.fromstring(zf.read("META-INF/container.xml"))
            rootfile = container.find(".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile")
            if rootfile is None:
                checks.append(Check("EPUB container", FAIL, "no rootfile in container.xml"))
                return checks
            opf_path = rootfile.get("full-path", "")
            if opf_path not in names:
                checks.append(Check("EPUB package", FAIL, f"rootfile missing: {opf_path}"))
                return checks
            opf = ET.fromstring(zf.read(opf_path))
            ns = "{http://www.idpf.org/2007/opf}"
            manifest = opf.find(f"{ns}manifest")
            spine = opf.find(f"{ns}spine")
            items = {}
            if manifest is not None:
                for item in manifest.findall(f"{ns}item"):
                    items[item.get("id")] = item
            missing = []
            for item in items.values():
                href = unquote(item.get("href", ""))
                if href.startswith(("http://", "https://", "data:")):
                    continue
                target = posixpath.normpath(posixpath.join(posixpath.dirname(opf_path), href))
                if target not in names:
                    missing.append(href)
            checks.append(
                Check(
                    "EPUB manifest",
                    PASS if not missing else FAIL,
                    f"{len(items)} files" + (f"; missing: {', '.join(missing[:3])}" if missing else ""),
                )
            )
            spine_missing = []
            if spine is not None:
                for ref in spine.findall(f"{ns}itemref"):
                    if ref.get("idref") not in items:
                        spine_missing.append(ref.get("idref", "?"))
            checks.append(
                Check(
                    "EPUB spine",
                    PASS if not spine_missing else FAIL,
                    "" if not spine_missing else f"unresolved: {', '.join(spine_missing[:3])}",
                )
            )
            bad_xml = []
            for item in items.values():
                href = unquote(item.get("href", ""))
                if item.get("media-type") != "application/xhtml+xml":
                    continue
                target = posixpath.normpath(posixpath.join(posixpath.dirname(opf_path), href))
                try:
                    ET.fromstring(zf.read(target))
                except Exception as exc:
                    bad_xml.append(f"{href}: {exc}")
            checks.append(
                Check(
                    "EPUB XHTML",
                    PASS if not bad_xml else FAIL,
                    "" if not bad_xml else bad_xml[0][:120],
                )
            )
            cover = any("cover-image" in (i.get("properties") or "") for i in items.values())
            nav = any("nav" in (i.get("properties") or "") for i in items.values())
            checks.append(
                Check(
                    "EPUB cover + nav",
                    PASS if cover and nav else WARN,
                    f"cover={'yes' if cover else 'no'}, nav={'yes' if nav else 'no'}",
                )
            )
    except zipfile.BadZipFile:
        return [Check("EPUB", FAIL, "not a valid ZIP/EPUB file")]

    size_mb = path.stat().st_size / (1024 * 1024)
    checks.append(Check("EPUB size", PASS if size_mb < 650 else FAIL, f"{size_mb:.1f} MB"))
    return checks


def run_preflight(book) -> list[Check]:
    out = book.build_dir
    checks: list[Check] = []
    geom_path = out / "geometry.json"
    geom = json.loads(geom_path.read_text(encoding="utf-8")) if geom_path.is_file() else {}
    page_count = int(geom.get("page_count", 0))

    checks += check_interior(
        book, out / f"{book.slug}-paperback-interior.pdf", geom
    )
    checks += check_cover(
        book, out / f"{book.slug}-paperback-cover.pdf", page_count
    )
    checks += check_ebook_cover(book, out / f"{book.slug}-kindle-cover.jpg")
    checks += check_epub(out / f"{book.slug}-kindle.epub")
    return checks


def failed(checks: list[Check]) -> bool:
    return any(c.status == FAIL for c in checks)


def write_report(book, checks: list[Check]) -> Path:
    path = book.build_dir / "preflight.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"Preflight: {book.title}",
        f"Trim {book.trim[0]:g} x {book.trim[1]:g} in | {kdp.PAPERS[book.paper].label}",
        "",
        *[c.line() for c in checks],
        "",
        f"{sum(1 for c in checks if c.status == FAIL)} blocking, "
        f"{sum(1 for c in checks if c.status == WARN)} warning(s)",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
