"""Flask application for the bookbuild web UI."""

from __future__ import annotations

import hmac
import json
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

from .. import __version__, kdp
from ..fonts import SIZE_STEPS, font_choice_groups, font_css, font_options, inline_font_names, size_css
from ..markdown import _protect_verse_indent, highlighting_css, run_pandoc
from ..pipeline import build_all
from .jobs import JobQueue
from .storage import EXAMPLES, Library, PROFILE_LABELS, default_data_dir

PREFLIGHT_RE = re.compile(r"^\[\s*(ok|warn|FAIL|skip)\s*\]\s*(.*?)(?:\s+—\s+(.*))?$")
STATUS_MAP = {"ok": "PASS", "warn": "WARN", "FAIL": "FAIL", "skip": "SKIP"}
TRIM_OPTIONS = sorted(kdp.TRIM_WIDTHS.items(), key=lambda item: (item[1][0], item[1][1]))


def parse_preflight(text: str) -> list[dict]:
    checks = []
    for line in text.splitlines():
        match = PREFLIGHT_RE.match(line.strip())
        if match:
            checks.append(
                {
                    "status": STATUS_MAP[match.group(1)],
                    "name": match.group(2).strip(),
                    "detail": (match.group(3) or "").strip(),
                }
            )
    return checks


def create_app(data_dir: Path | None = None, password: str | None = None) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024

    library = Library(data_dir)
    app.config["LIBRARY"] = library
    app.secret_key = library.secret()

    required = password if password is not None else os.environ.get("BOOKBUILD_PASSWORD", "")
    app.config["PASSWORD"] = required.strip()

    def runner(slug: str, log) -> dict:
        book = library.get_book(slug)
        try:
            result = build_all(book, log=log).to_dict()
            library.record_build(slug, {"state": "success", **result})
            return result
        except Exception as exc:
            library.record_build(slug, {"state": "failed", "error": f"{type(exc).__name__}: {exc}"})
            raise

    jobs = JobQueue(library.jobs_dir, runner)
    app.config["JOBS"] = jobs

    # ------------------------------------------------------------ hooks
    @app.before_request
    def guard():
        required_password = app.config["PASSWORD"]
        if required_password:
            auth = request.authorization
            if not auth or not (
                hmac.compare_digest(auth.password or "", required_password)
                and hmac.compare_digest(auth.username or "", "bookbuild")
            ):
                return (
                    "Authentication required.\n",
                    401,
                    {"WWW-Authenticate": 'Basic realm="bookbuild", charset="UTF-8"'},
                )
        if request.method == "POST":
            origin = request.headers.get("Origin")
            if origin:
                if urlparse(origin).netloc != request.host:
                    abort(403)
        return None

    @app.context_processor
    def inject():
        return {
            "app_version": __version__,
            "lib_root": str(library.root),
            "profiles": PROFILE_LABELS,
            "now": datetime.now(),
        }

    @app.template_filter("pretty_time")
    def pretty_time(value):
        if not value:
            return "—"
        try:
            stamp = datetime.fromtimestamp(float(value))
        except (TypeError, ValueError):
            return "—"
        return stamp.strftime("%b %-d, %H:%M")

    @app.template_filter("filesize")
    def filesize(value):
        size = float(value or 0)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024 or unit == "GB":
                return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} GB"

    # ---------------------------------------------------------- helpers
    def book_page_context(slug: str, **extra):
        entry = next((e for e in library.list() if e.slug == slug), None)
        if entry is None:
            abort(404)
        book = None
        book_error = entry.error
        if not book_error:
            try:
                book = library.get_book(slug)
            except Exception as exc:  # noqa: BLE001
                book_error = str(exc)
        job = jobs.latest(slug)
        preflight_checks = []
        if job and job.result and job.result.get("checks"):
            preflight_checks = job.result["checks"]
        else:
            report = library.resolve(slug) / "build" / "preflight.txt"
            if report.is_file():
                preflight_checks = parse_preflight(report.read_text(encoding="utf-8"))
        try:
            files = library.build_files(slug)
        except Exception:  # noqa: BLE001 - an unreadable book simply has no files
            files = []
        metadata = {}
        meta_path = library.resolve(slug) / "build" / "metadata.json"
        if meta_path.is_file():
            try:
                metadata = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                metadata = {}
        try:
            library_yaml = library.read_yaml(slug)
        except Exception:  # noqa: BLE001
            library_yaml = ""
        context = {
            "entry": entry,
            "library_yaml": library_yaml,
            "book": book,
            "book_error": book_error,
            "job": job,
            "checks": preflight_checks,
            "files": files,
            "metadata": metadata,
            "last_build": library.last_build(slug),
            "thumb_url": url_for("thumb", slug=slug) if library.thumbnail(slug) else None,
            "tab": extra.pop("tab", "overview"),
            "trim_options": TRIM_OPTIONS,
            "paper_options": [(key, paper.label) for key, paper in kdp.PAPERS.items()],
            "chapter_starts": ["page", "right", "auto"],
            "folios": ["center", "outer", "none"],
            "layouts": ["justify", "left"],
            "patterns": ["auto", "grid", "rings", "none"],
            "font_choice_groups": font_choice_groups(book) if book else [],
            "editor_font_css": (
                font_css(book, prefix="cm-") + "\n" + size_css(prefix="cm-")
                if book
                else ""
            ),
            "size_steps": SIZE_STEPS,
            "font_options": font_options(book),
            "inline_fonts": inline_font_names(book) if book else [],
        }
        context.update(extra)
        return context

    # ----------------------------------------------------------- pages
    @app.get("/")
    def index():
        entries = library.list()
        stats = {
            "books": len(entries),
            "ready": sum(1 for e in entries if e.status == "ready"),
            "issues": sum(1 for e in entries if e.status == "issues"),
            "pages": sum(e.pages or 0 for e in entries),
        }
        return render_template("index.html", entries=entries, stats=stats)

    @app.route("/new", methods=["GET", "POST"])
    def new_book():
        example_profiles = [
            profile for profile, folder in {"tech": "tech-manual", "poetry": "poetry"}.items()
            if (EXAMPLES / folder / "book.yaml").is_file()
        ]
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            author = request.form.get("author", "").strip()
            profile = request.form.get("profile", "tech")
            from_example = request.form.get("from_example") == "1"
            trim = request.form.get("trim") or None
            if not title:
                flash("A title is required.", "error")
            else:
                try:
                    slug = library.create(title, author, profile, from_example, trim)
                    flash(f"Created “{title}”.", "ok")
                    return redirect(url_for("book", slug=slug))
                except Exception as exc:  # noqa: BLE001
                    flash(f"Could not create the book: {exc}", "error")
        return render_template("new.html", example_profiles=example_profiles)

    @app.get("/b/<slug>")
    def book(slug: str):
        tab = request.args.get("tab", "overview")
        if tab not in {"overview", "content", "meta", "cover", "assets"}:
            tab = "overview"
        context = book_page_context(slug, tab=tab)
        context["content_files"] = library.content_files(slug)
        context["assets"] = library.assets(slug)
        current_file = request.args.get("file") or (
            context["content_files"][0]["name"] if context["content_files"] else None
        )
        context["current_file"] = current_file
        context["current_text"] = ""
        if current_file:
            try:
                context["current_text"] = library.read_content(slug, current_file)
            except FileNotFoundError:
                context["current_file"] = None
        return render_template("book.html", **context)

    @app.post("/b/<slug>/build")
    def build(slug: str):
        try:
            library.resolve(slug)
            job, _created = jobs.submit(slug)
            flash("Build queued." if job.state == "queued" else "A build is already running.", "ok")
        except FileNotFoundError:
            abort(404)
        return redirect(url_for("book", slug=slug, tab="overview"))

    @app.get("/b/<slug>/thumb.png")
    def thumb(slug: str):
        path = library.thumbnail(slug)
        if not path:
            abort(404)
        return send_file(path, mimetype="image/png", max_age=30, conditional=True)

    @app.get("/b/<slug>/download/<kind>")
    def download(slug: str, kind: str):
        try:
            if kind == "all":
                path = library.zip_build(slug)
                return send_file(path, as_attachment=True, download_name=f"{slug}-kdp-files.zip")
            path = library.build_file(slug, kind)
        except FileNotFoundError:
            abort(404)
        inline = (
            request.args.get("inline") == "1"
            and path.suffix.lower() in {".pdf", ".txt", ".md", ".json"}
        )
        return send_file(
            path,
            as_attachment=not inline,
            conditional=True,
            download_name=path.name,
            mimetype={
                ".pdf": "application/pdf",
                ".epub": "application/epub+zip",
                ".jpg": "image/jpeg",
                ".txt": "text/plain; charset=utf-8",
                ".md": "text/plain; charset=utf-8",
                ".json": "application/json",
            }.get(path.suffix.lower()),
        )

    @app.get("/b/<slug>/assets/<name>")
    @app.get("/b/<slug>/asset/<name>")
    def asset(slug: str, name: str):
        path = library.resolve(slug) / "assets" / name
        if Path(name).name != name or not path.is_file():
            abort(404)
        response = send_file(path, max_age=60, conditional=True)
        # Uploaded SVGs could carry scripts; neutralise them when opened directly.
        response.headers["Content-Security-Policy"] = "sandbox"
        return response

    # ------------------------------------------------------------- api
    @app.get("/api/jobs/<job_id>")
    def job_status(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            abort(404)
        offset = request.args.get("offset", type=int, default=0)
        return jsonify(job.to_dict(offset))

    @app.get("/api/books/<slug>/job")
    def book_job(slug: str):
        job = jobs.latest(slug)
        if job is None:
            return jsonify({"state": "none"})
        offset = request.args.get("offset", type=int, default=0)
        return jsonify(job.to_dict(offset))

    @app.get("/healthz")
    def healthz():
        return jsonify(
            {
                "ok": True,
                "version": __version__,
                "books": len(library.list()),
                "worker": "up",
            }
        )

    # --------------------------------------------------------- mutations
    def mutate(slug: str, action, success: str, tab: str, **redirect_args):
        try:
            action()
            flash(success, "ok")
        except Exception as exc:  # noqa: BLE001 - shown to the author
            flash(str(exc), "error")
        return redirect(url_for("book", slug=slug, tab=tab, **redirect_args))

    @app.post("/b/<slug>/meta")
    def save_meta(slug: str):
        form = request.form

        def action():
            updates: dict[str, object] = {
                "title": form.get("title", "").strip() or "Untitled",
                "subtitle": form.get("subtitle", "").strip(),
                "author": form.get("author", "").strip() or "Anonymous",
                "language": form.get("language", "en").strip() or "en",
                "edition": form.get("edition", "").strip(),
                "publisher": form.get("publisher", "").strip(),
                "isbn": form.get("isbn", "").strip(),
                "description_html": form.get("description_html", ""),
                "description_text": form.get("description_text", ""),
                "trim": form.get("trim", "6x9"),
                "paper": form.get("paper", "bw-white"),
                "chapter_start": form.get("chapter_start", "page"),
                "numbered_chapters": form.get("numbered_chapters") == "on",
                "pad_to_even": form.get("pad_to_even") == "on",
                "toc_depth": int(form.get("toc_depth", 2) or 2),
                "keywords": [line.strip() for line in form.get("keywords", "").splitlines() if line.strip()],
                "categories": [line.strip() for line in form.get("categories", "").splitlines() if line.strip()],
                "print.price_usd": _float(form.get("print_price"), 0),
                "ebook.price_usd": _float(form.get("ebook_price"), 0),
                "typography.body_font": form.get("body_font", "").strip() or "Arial",
                "typography.heading_font": form.get("heading_font", "").strip() or "Arial",
                "typography.mono_font": form.get("mono_font", "").strip() or "Courier New",
                "typography.inline_fonts": [
                    name.strip() for name in form.getlist("inline_fonts") if name.strip()
                ],
                "typography.body_size": _float(form.get("body_size"), 10.5),
                "typography.line_height": _float(form.get("line_height"), 1.5),
                "typography.align": form.get("align", "justify"),
                "typography.hyphenate": form.get("hyphenate") == "on",
                "typography.running_heads": form.get("running_heads") == "on",
                "typography.folio": form.get("folio", "center"),
                "typography.margins_in.top": _float(form.get("margin_top"), 0.8),
                "typography.margins_in.bottom": _float(form.get("margin_bottom"), 0.8),
                "typography.margins_in.outside": _float(form.get("margin_outside"), 0.7),
            }
            if form.get("year"):
                updates["year"] = int(form.get("year"))
            library.update_yaml(slug, updates)

        return mutate(slug, action, "Book settings saved.", "meta")

    @app.post("/b/<slug>/yaml")
    def save_yaml(slug: str):
        def action():
            library.write_yaml_raw(slug, request.form.get("yaml", ""))

        return mutate(slug, action, "book.yaml saved.", "meta")

    @app.post("/b/<slug>/cover")
    def save_cover(slug: str):
        def action():
            updates: dict[str, object] = {
                "cover.background": request.form.get("background", "").strip(),
                "cover.background_2": request.form.get("background_2", "").strip(),
                "cover.ink": request.form.get("ink", "").strip(),
                "cover.accent": request.form.get("accent", "").strip(),
                "cover.kicker": request.form.get("kicker", "").strip(),
                "cover.tagline": request.form.get("tagline", "").strip(),
                "cover.back_blurb": request.form.get("back_blurb", ""),
                "cover.author_bio": request.form.get("author_bio", ""),
                "cover.pattern": request.form.get("pattern", "auto"),
                "cover.spine_text": request.form.get("spine_text", "auto"),
                "cover.front_image": request.form.get("front_image", "").strip(),
            }
            upload = request.files.get("front_image_file")
            if upload and upload.filename:
                name = library.save_asset(slug, upload.filename, upload)
                updates["cover.front_image"] = f"assets/{name}"
            library.update_yaml(slug, updates)

        return mutate(slug, action, "Cover settings saved.", "cover")

    @app.post("/b/<slug>/content")
    def save_content(slug: str):
        name = request.form.get("name", "")
        new_name = request.form.get("new_name", "").strip() or None
        text = request.form.get("text", "")

        try:
            final = library.write_content(slug, name, text, new_name)
            flash(f"Saved {final}.", "ok")
        except Exception as exc:  # noqa: BLE001
            flash(str(exc), "error")
            final = name
        return redirect(url_for("book", slug=slug, tab="content", file=final))

    @app.post("/b/<slug>/content/new")
    def new_content(slug: str):
        name = request.form.get("name", "").strip() or "chapter.md"
        try:
            created = library.create_content(slug, name)
            flash(f"Created {created}.", "ok")
            return redirect(url_for("book", slug=slug, tab="content", file=created))
        except Exception as exc:  # noqa: BLE001
            flash(str(exc), "error")
            return redirect(url_for("book", slug=slug, tab="content"))

    @app.post("/b/<slug>/content/delete")
    def delete_content(slug: str):
        name = request.form.get("name", "")
        try:
            library.delete_content(slug, name)
            flash(f"Deleted {name}.", "ok")
        except Exception as exc:  # noqa: BLE001
            flash(str(exc), "error")
        return redirect(url_for("book", slug=slug, tab="content"))

    @app.post("/b/<slug>/content/preview")
    def preview_content(slug: str):
        try:
            book = library.get_book(slug)
            text = request.json.get("text", "") if request.is_json else ""
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 400
        from ..markdown import FRONT_MATTER_RE

        text = FRONT_MATTER_RE.sub("", text)
        if book.profile == "poetry":
            text = _protect_verse_indent(text)
        try:
            fragment = run_pandoc(book, text)
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 400
        return preview_document(book, fragment), 200, {
            "Content-Type": "text/html; charset=utf-8"
        }

    @app.post("/b/<slug>/assets")
    def upload_assets(slug: str):
        files = request.files.getlist("files")
        saved = []
        for upload in files:
            if not upload or not upload.filename:
                continue
            try:
                saved.append(library.save_asset(slug, upload.filename, upload))
            except Exception as exc:  # noqa: BLE001
                flash(f"{upload.filename}: {exc}", "error")
        if saved:
            flash(f"Uploaded {', '.join(saved)}.", "ok")
        return redirect(url_for("book", slug=slug, tab="assets"))

    @app.post("/b/<slug>/assets/delete")
    def delete_asset(slug: str):
        name = request.form.get("name", "")
        try:
            library.delete_asset(slug, name)
            flash(f"Deleted {name}.", "ok")
        except Exception as exc:  # noqa: BLE001
            flash(str(exc), "error")
        return redirect(url_for("book", slug=slug, tab="assets"))

    @app.post("/b/<slug>/delete")
    def delete_book(slug: str):
        try:
            library.delete(slug)
            flash("Book deleted.", "ok")
            return redirect(url_for("index"))
        except Exception as exc:  # noqa: BLE001
            flash(str(exc), "error")
            return redirect(url_for("book", slug=slug))

    @app.after_request
    def headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        if response.mimetype == "text/html":
            response.headers["Cache-Control"] = "no-store"
        return response

    # ------------------------------------------------------------ errors
    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, message="That page does not exist."), 404

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("error.html", code=403, message="Request blocked."), 403

    @app.errorhandler(413)
    def too_large(_error):
        return render_template("error.html", code=413, message="Upload is too large."), 413

    return app


def preview_document(book, fragment: str) -> str:
    """A self-contained, sandboxed preview page for one Markdown file."""
    from flask import url_for

    highlight = "" if book.profile == "poetry" else highlighting_css()
    verse = (
        ".chapters p { margin: 0; } .chapters p + p { margin-top: 1.2em; }"
        if book.profile == "poetry"
        else ""
    )
    body_font = _font_name(book.get("typography.body_font"), "Arial")
    heading_font = _font_name(book.get("typography.heading_font"), "Arial")
    mono_font = _font_name(book.get("typography.mono_font"), "Courier New")
    base = url_for("book", slug=book.root.name) + "/"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<base href="{base}">
<style>
  body {{
    max-width: 46rem; margin: 48px auto; padding: 0 28px;
    font-family: "{body_font}", "Helvetica Neue", Arial, sans-serif;
    font-size: 17px; line-height: 1.6; color: #1d2426; background: #fffdf8;
  }}
  h1, h2, h3 {{ font-family: "{heading_font}", "Helvetica Neue", Arial, sans-serif; line-height: 1.2; }}
  h1 {{ font-size: 2em; margin: 0 0 1em; }}
  h2 {{ font-size: 1.35em; margin: 1.8em 0 .5em; }}
  h3 {{ font-size: 1.1em; margin: 1.4em 0 .4em; }}
  p {{ margin: 0 0 .75em; }}
  u {{ text-decoration: underline; }}
  .center, .center p, .center h1, .center h2, .center h3, .center blockquote {{ text-align: center; }}
  .right, .right p, .right h1, .right h2, .right h3, .right blockquote {{ text-align: right; }}
  {verse}
  blockquote {{ margin: 1.2em 0; padding-left: 1em; border-left: 2px solid #ccc; color: #444; font-style: italic; }}
  code, pre {{ font-family: "{mono_font}", "Courier New", Courier, monospace; font-size: .86em; }}
  code {{ background: #f1eee6; padding: 1px 4px; border-radius: 3px; }}
  pre {{ background: #f6f5ef; border-left: 3px solid #c9a227; padding: 12px 14px; overflow: auto; white-space: pre-wrap; }}
  pre code {{ background: none; padding: 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: .9em; margin: 1em 0; }}
  th, td {{ border-bottom: 1px solid #ddd; padding: 6px 8px; text-align: left; }}
  img {{ max-width: 100%; }}
  figure {{ margin: 1.2em 0; }}
  figcaption {{ font-size: .85em; color: #666; font-style: italic; }}
  ul, ol {{ padding-left: 1.4em; }}
  .note, .tip, .warning, .example {{ border-left: 3px solid #888; background: #f4f6f7; padding: 10px 12px; margin: 1em 0; font-size: .95em; }}
  .note::before, .tip::before, .warning::before, .example::before {{
    display: block; font-family: sans-serif; font-size: .7em; font-weight: 700;
    letter-spacing: .12em; text-transform: uppercase; margin-bottom: .4em;
  }}
  .note::before {{ content: "Note"; color: #2f6f8f; }}
  .tip::before {{ content: "Tip"; color: #2e7d5b; }}
  .warning::before {{ content: "Warning"; color: #a1442a; }}
  .example::before {{ content: "Example"; color: #6a5b8a; }}
  {font_css(book)}
  {size_css()}
  {highlight}
</style></head>
<body class="chapters">{fragment}</body></html>"""


def _font_name(value: str | None, default: str) -> str:
    name = str(value or default).replace("\\", "").replace('"', "").strip()
    return name or default


def _float(value: str | None, default: float) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def run_server(host: str | None = None, port: int | None = None, data: str | None = None) -> int:
    import waitress

    host = host or os.environ.get("BOOKBUILD_HOST", "127.0.0.1")
    port = port or int(os.environ.get("BOOKBUILD_PORT", "8787"))
    data_path = Path(data).expanduser() if data else None
    app = create_app(data_path)
    library: Library = app.config["LIBRARY"]
    print(f"bookbuild web · http://{host}:{port}", flush=True)
    print(f"data: {library.root}", flush=True)
    if app.config["PASSWORD"]:
        print("auth: HTTP basic (user “bookbuild”)", flush=True)
    else:
        print(
            "auth: none — set BOOKBUILD_PASSWORD before exposing this to a network",
            flush=True,
        )
    waitress.serve(app, host=host, port=port, threads=6, ident="bookbuild")
    return 0
