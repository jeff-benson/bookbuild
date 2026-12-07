"""Command line interface for bookbuild."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import PROFILE_PRESETS, load_book, scaffold


def _missing_pango() -> None:
    print(
        "WeasyPrint needs the Pango/GLib system libraries, which pip cannot "
        "install.\n"
        "\n"
        "  macOS:          brew install pango\n"
        "  Debian/Ubuntu:  sudo apt install libpango-1.0-0 libpangoft2-1.0-0 "
        "libcairo2\n"
        "  Fedora:         sudo dnf install pango cairo\n"
        "\n"
        "Then run the command again.",
        file=sys.stderr,
    )
    raise SystemExit(1)


try:
    from .cover import render_ebook_cover, render_print_cover
    from .epub import build_epub
    from .listing import write_listing
    from .pipeline import build_all
    from .preflight import FAIL, run_preflight, write_report
    from .render import render_interior
except OSError as exc:
    message = str(exc).lower()
    if "libgobject" in message or "pango" in message or "cairo" in message:
        _missing_pango()
    raise


def _say(message: str = "") -> None:
    print(message, flush=True)


def _book(path: str):
    return load_book(Path(path))


def cmd_build(args) -> int:
    book = _book(args.dir)
    summary = build_all(book, log=_say)

    _say("")
    _say(f"Output: {book.build_dir}")
    for path in summary.files.values():
        if path.is_file():
            _say(f"  {path.name}")

    if not summary.ok:
        _say("")
        _say("Preflight found blocking problems (see FAIL above).")
        return 2
    _say("")
    _say("Preflight passed. Next: open checklist.md and upload to KDP.")
    return 0


def cmd_interior(args) -> int:
    book = _book(args.dir)
    result = render_interior(book)
    _say(f"{result.pdf_path} ({result.page_count} pages, spine {result.geometry.spine:.3f} in)")
    return 0


def cmd_cover(args) -> int:
    book = _book(args.dir)
    geom_path = book.build_dir / "geometry.json"
    if not geom_path.is_file():
        _say("Build the interior first (geometry.json missing).")
        return 1
    pages = json.loads(geom_path.read_text(encoding="utf-8"))["page_count"]
    path, spine_text = render_print_cover(book, pages)
    _say(f"{path} (spine text: {spine_text})")
    jpg = render_ebook_cover(book)
    _say(f"{jpg}")
    return 0


def cmd_epub(args) -> int:
    book = _book(args.dir)
    jpg = book.build_dir / f"{book.slug}-kindle-cover.jpg"
    if not jpg.is_file():
        jpg = render_ebook_cover(book)
    path = build_epub(book, jpg)
    _say(str(path))
    return 0


def cmd_listing(args) -> int:
    book = _book(args.dir)
    listing, checklist = write_listing(book)
    _say(str(listing))
    _say(str(checklist))
    return 0


def cmd_preflight(args) -> int:
    book = _book(args.dir)
    checks = run_preflight(book)
    write_report(book, checks)
    for check in checks:
        _say(check.line())
    blockers = sum(1 for c in checks if c.status == FAIL)
    warnings = sum(1 for c in checks if c.status == "WARN")
    _say("")
    _say(f"{blockers} blocking, {warnings} warning(s), {len(checks) - blockers - warnings} ok")
    return 2 if blockers else 0


def cmd_new(args) -> int:
    target = Path(args.dir)
    scaffold(target, args.profile, args.title, args.author)
    _say(f"Created {target}")
    _say("Next: edit book.yaml and content/, then run:")
    _say(f"  ./bookbuild.sh build {target}")
    return 0


def cmd_web(args) -> int:
    from .web import run_server

    return run_server(host=args.host, port=args.port, data=args.data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bookbuild",
        description="Build KDP-ready print and Kindle files from Markdown.",
    )
    sub = parser.add_subparsers(dest="command")

    build = sub.add_parser("build", help="build everything and run preflight")
    build.add_argument("dir", nargs="?", default=".")
    build.set_defaults(func=cmd_build)

    interior = sub.add_parser("interior", help="render the print interior PDF only")
    interior.add_argument("dir", nargs="?", default=".")
    interior.set_defaults(func=cmd_interior)

    cover = sub.add_parser("cover", help="render the print and Kindle covers only")
    cover.add_argument("dir", nargs="?", default=".")
    cover.set_defaults(func=cmd_cover)

    epub = sub.add_parser("epub", help="build the Kindle EPUB only")
    epub.add_argument("dir", nargs="?", default=".")
    epub.set_defaults(func=cmd_epub)

    listing = sub.add_parser("listing", help="regenerate listing.txt and checklist.md")
    listing.add_argument("dir", nargs="?", default=".")
    listing.set_defaults(func=cmd_listing)

    preflight = sub.add_parser("preflight", help="check built files against KDP rules")
    preflight.add_argument("dir", nargs="?", default=".")
    preflight.set_defaults(func=cmd_preflight)

    new = sub.add_parser("new", help="scaffold a new book")
    new.add_argument("dir")
    new.add_argument("--profile", choices=sorted(PROFILE_PRESETS), default="tech")
    new.add_argument("--title", default="Untitled")
    new.add_argument("--author", default="Anonymous")
    new.set_defaults(func=cmd_new)

    web = sub.add_parser("web", help="run the local web interface")
    web.add_argument("--host", default=None, help="bind address (default 127.0.0.1)")
    web.add_argument("--port", type=int, default=None, help="port (default 8787)")
    web.add_argument("--data", default=None, help="data directory for books")
    web.set_defaults(func=cmd_web)

    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return args.func(args)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        _say(f"error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
