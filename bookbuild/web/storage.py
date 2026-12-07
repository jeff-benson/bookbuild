"""Filesystem library for the web app: books, content, assets, thumbnails."""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
from PIL import Image
from ruamel.yaml import YAML

from ..config import PROFILE_PRESETS, load_book, scaffold
from ..markdown import FRONT_MATTER_RE

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
EXAMPLES = REPO_ROOT / "examples"

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
CONTENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,120}\.md$")
ASSET_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}
MAX_ASSET_BYTES = 30 * 1024 * 1024
MAX_CONTENT_BYTES = 4 * 1024 * 1024

PROFILE_LABELS = {"tech": "Technical", "poetry": "Poetry", "plain": "Plain"}


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:80] or "book"


def default_data_dir() -> Path:
    raw = os.environ.get("BOOKBUILD_DATA")
    return Path(raw).expanduser() if raw else Path.home() / "bookbuild"


@dataclass
class BookEntry:
    slug: str
    path: Path
    title: str = ""
    author: str = ""
    profile: str = "plain"
    trim: str = ""
    paper: str = ""
    pages: int | None = None
    spine: float | None = None
    status: str = "unbuilt"  # ready | issues | unbuilt | error
    blocking: int = 0
    warnings: int = 0
    updated: float = 0.0
    error: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def profile_label(self) -> str:
        return PROFILE_LABELS.get(self.profile, self.profile.title())

    @property
    def status_label(self) -> str:
        return {
            "ready": "Ready",
            "issues": "Needs attention",
            "unbuilt": "Not built",
            "error": "Config error",
            "failed": "Build failed",
        }.get(self.status, self.status)

    @property
    def trim_label(self) -> str:
        return self.trim.replace("x", " × ")


def _yaml() -> YAML:
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.width = 1000
    return yaml


class Library:
    def __init__(self, root: Path | None = None):
        self.root = Path(root).expanduser() if root else default_data_dir()
        self.books_dir = self.root / "books"
        self.jobs_dir = self.root / ".jobs"
        self.cache_dir = self.root / ".cache"
        self.ensure()

    def ensure(self) -> None:
        for path in (self.root, self.books_dir, self.jobs_dir, self.cache_dir):
            path.mkdir(parents=True, exist_ok=True)
        try:
            self.root.chmod(0o700)
        except OSError:
            pass

    # ------------------------------------------------------------- books
    def resolve(self, slug: str) -> Path:
        if not SLUG_RE.match(slug):
            raise FileNotFoundError("invalid book name")
        path = self.books_dir / slug
        if not (path / "book.yaml").is_file():
            raise FileNotFoundError(f"no such book: {slug}")
        return path

    def get_book(self, slug: str):
        return load_book(self.resolve(slug))

    def list(self) -> list[BookEntry]:
        entries: list[BookEntry] = []
        if not self.books_dir.is_dir():
            return entries
        for path in sorted(self.books_dir.iterdir()):
            if not path.is_dir() or path.name.startswith("."):
                continue
            if not (path / "book.yaml").is_file():
                continue
            entry = self._entry(path)
            entries.append(entry)
        entries.sort(key=lambda e: e.updated, reverse=True)
        return entries

    def _entry(self, path: Path) -> BookEntry:
        entry = BookEntry(
            slug=path.name,
            path=path,
            updated=max(
                (p.stat().st_mtime for p in [path / "book.yaml", path / "build"] if p.exists()),
                default=path.stat().st_mtime,
            ),
        )
        try:
            book = load_book(path)
            entry.title = book.title
            entry.author = book.author
            entry.profile = book.profile
            entry.trim = f"{book.trim[0]:g}x{book.trim[1]:g}"
            entry.paper = book.paper
        except Exception as exc:  # noqa: BLE001 - surfaced to the user
            entry.status = "error"
            entry.error = str(exc)
            entry.title = path.name
            return entry

        meta_path = path / "build" / "metadata.json"
        if meta_path.is_file():
            try:
                import json

                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                entry.pages = meta.get("page_count")
                entry.spine = meta.get("spine_in")
            except Exception:  # noqa: BLE001
                pass

        last = self.last_build(path.name)
        build_failed = bool(last and last.get("state") == "failed")
        if last:
            entry.updated = max(entry.updated, last.get("mtime", 0))

        preflight = path / "build" / "preflight.txt"
        if preflight.is_file():
            text = preflight.read_text(encoding="utf-8", errors="replace")
            match = re.search(r"(\d+) blocking, (\d+) warning", text)
            if match:
                entry.blocking = int(match.group(1))
                entry.warnings = int(match.group(2))
                entry.status = "issues" if entry.blocking else "ready"
            else:
                entry.status = "unbuilt"
        else:
            entry.status = "unbuilt"
        if build_failed:
            entry.status = "failed"
            entry.error = str((last or {}).get("error", "build failed"))
        return entry

    def create(
        self,
        title: str,
        author: str,
        profile: str = "tech",
        from_example: bool = False,
        trim: str | None = None,
    ) -> str:
        if profile not in PROFILE_PRESETS:
            raise ValueError("unknown profile")
        title = title.strip() or "Untitled"
        author = author.strip() or "Anonymous"

        base = slugify(title)
        slug = base
        counter = 2
        while (self.books_dir / slug).exists():
            slug = f"{base}-{counter}"
            counter += 1
        dest = self.books_dir / slug

        example_name = {"tech": "tech-manual", "poetry": "poetry"}.get(profile, profile)
        example = EXAMPLES / example_name
        if from_example and example.is_dir():
            shutil.copytree(
                example,
                dest,
                ignore=shutil.ignore_patterns("build", "__pycache__", ".DS_Store"),
            )
            self._patch_identity(dest / "book.yaml", title, author)
        else:
            scaffold(dest, profile, title, author)
        if trim:
            self.update_yaml(slug, {"trim": trim})
        return slug

    def _patch_identity(self, yaml_path: Path, title: str, author: str) -> None:
        yaml = _yaml()
        with yaml_path.open("r", encoding="utf-8") as handle:
            data = yaml.load(handle)
        data["title"] = title
        data["author"] = author
        with yaml_path.open("w", encoding="utf-8") as handle:
            yaml.dump(data, handle)

    def delete(self, slug: str) -> None:
        path = self.resolve(slug)
        shutil.rmtree(path)
        thumb = self.cache_dir / f"{slug}.png"
        thumb.unlink(missing_ok=True)

    def last_build(self, slug: str) -> dict | None:
        path = self.resolve(slug) / ".last-build.json"
        if not path.is_file():
            return None
        try:
            import json

            data = json.loads(path.read_text(encoding="utf-8"))
            data["mtime"] = path.stat().st_mtime
            return data
        except Exception:  # noqa: BLE001
            return None

    def record_build(self, slug: str, payload: dict) -> None:
        import json
        from datetime import datetime

        payload = dict(payload)
        payload.setdefault("finished", datetime.now().isoformat(timespec="seconds"))
        path = self.resolve(slug) / ".last-build.json"
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    # ------------------------------------------------------------- yaml
    def read_yaml(self, slug: str) -> str:
        return (self.resolve(slug) / "book.yaml").read_text(encoding="utf-8")

    def write_yaml_raw(self, slug: str, text: str) -> None:
        path = self.resolve(slug) / "book.yaml"
        if len(text.encode("utf-8")) > 512 * 1024:
            raise ValueError("book.yaml is unreasonably large")
        original = path.read_text(encoding="utf-8")
        path.write_text(text, encoding="utf-8")
        try:
            load_book(path.parent)
        except Exception:
            path.write_text(original, encoding="utf-8")
            raise

    def update_yaml(self, slug: str, updates: dict[str, object]) -> None:
        """Set dotted keys, preserving comments and order."""
        path = self.resolve(slug) / "book.yaml"
        yaml = _yaml()
        original = path.read_text(encoding="utf-8")
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.load(handle)
        for dotted, value in updates.items():
            node = data
            parts = dotted.split(".")
            for part in parts[:-1]:
                if part not in node or node[part] is None:
                    node[part] = {}
                node = node[part]
            node[parts[-1]] = value
        with path.open("w", encoding="utf-8") as handle:
            yaml.dump(data, handle)
        try:
            load_book(path.parent)
        except Exception:
            path.write_text(original, encoding="utf-8")
            raise

    # ---------------------------------------------------------- content
    def content_files(self, slug: str) -> list[dict]:
        root = self.resolve(slug) / "content"
        items = []
        for path in sorted(root.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="replace")
            body = FRONT_MATTER_RE.sub("", text)
            title = ""
            for line in body.splitlines():
                if line.startswith("# "):
                    title = line[2:].strip()
                    break
            words = len(re.findall(r"\b[\w'’-]+\b", body))
            items.append(
                {
                    "name": path.name,
                    "title": title or path.stem.replace("-", " ").title(),
                    "words": words,
                    "mtime": path.stat().st_mtime,
                }
            )
        return items

    def content_path(self, slug: str, name: str) -> Path:
        if not CONTENT_RE.match(name) or Path(name).name != name:
            raise FileNotFoundError("invalid content file name")
        path = self.resolve(slug) / "content" / name
        if not path.is_file():
            raise FileNotFoundError(f"no such file: {name}")
        return path

    def read_content(self, slug: str, name: str) -> str:
        return self.content_path(slug, name).read_text(encoding="utf-8")

    def write_content(self, slug: str, name: str, text: str, new_name: str | None = None) -> str:
        if len(text.encode("utf-8")) > MAX_CONTENT_BYTES:
            raise ValueError("file is too large (4 MB limit)")
        path = self.content_path(slug, name)
        target = path
        if new_name and new_name != name:
            if not CONTENT_RE.match(new_name) or Path(new_name).name != new_name:
                raise ValueError("invalid file name")
            target = path.parent / new_name
            if target.exists():
                raise ValueError(f"{new_name} already exists")
        target.write_text(text, encoding="utf-8")
        if target != path:
            path.unlink()
        return target.name

    def create_content(self, slug: str, name: str) -> str:
        if not name.endswith(".md"):
            name += ".md"
        if not CONTENT_RE.match(name) or Path(name).name != name:
            raise ValueError("use letters, numbers, spaces, dots, dashes and underscores")
        path = self.resolve(slug) / "content" / name
        if path.exists():
            raise ValueError(f"{name} already exists")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Untitled\n\n", encoding="utf-8")
        return name

    def delete_content(self, slug: str, name: str) -> None:
        self.content_path(slug, name).unlink()

    # ----------------------------------------------------------- assets
    def assets(self, slug: str) -> list[dict]:
        root = self.resolve(slug) / "assets"
        if not root.is_dir():
            return []
        items = []
        for path in sorted(root.iterdir()):
            if path.is_file() and path.suffix.lower() in ASSET_EXTS:
                items.append(
                    {
                        "name": path.name,
                        "size": path.stat().st_size,
                        "mtime": path.stat().st_mtime,
                    }
                )
        return items

    def save_asset(self, slug: str, filename: str, stream) -> str:
        from werkzeug.utils import secure_filename

        raw = secure_filename(filename or "image")
        suffix = Path(raw).suffix.lower()
        if suffix not in ASSET_EXTS:
            raise ValueError("images must be png, jpg, gif, svg or webp")
        name = raw or f"image{suffix}"
        root = self.resolve(slug) / "assets"
        root.mkdir(exist_ok=True)
        target = root / name
        counter = 2
        while target.exists():
            target = root / f"{Path(name).stem}-{counter}{suffix}"
            counter += 1
        stream.save(target)
        if target.stat().st_size > MAX_ASSET_BYTES:
            target.unlink()
            raise ValueError("image is larger than 30 MB")
        return target.name

    def delete_asset(self, slug: str, name: str) -> None:
        if Path(name).name != name or Path(name).suffix.lower() not in ASSET_EXTS:
            raise FileNotFoundError("invalid asset")
        path = self.resolve(slug) / "assets" / name
        if not path.is_file():
            raise FileNotFoundError(f"no such image: {name}")
        path.unlink()

    # -------------------------------------------------------- thumbnails
    def thumbnail(self, slug: str) -> Path | None:
        """A portrait thumbnail of the front cover, cached in the data dir."""
        build = self.resolve(slug) / "build"
        if not build.is_dir():
            return None

        ebook = sorted(build.glob("*-kindle-cover.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
        cover_pdf = sorted(build.glob("*-paperback-cover.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
        if ebook:
            source = ebook[0]
        elif cover_pdf:
            source = cover_pdf[0]
        else:
            return None

        cache = self.cache_dir / f"{slug}.png"
        if cache.is_file() and cache.stat().st_mtime >= source.stat().st_mtime:
            return cache

        try:
            if ebook:
                with Image.open(source) as image:
                    image = image.convert("RGB")
                    image.thumbnail((480, 960), Image.LANCZOS)
                    image.save(cache, "PNG")
            else:
                import json

                trim_w = 6.0
                trim_h = 9.0
                spine = 0.05
                meta_path = build / "metadata.json"
                if meta_path.is_file():
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    trim_w, trim_h = meta.get("trim_in", [trim_w, trim_h])
                    spine = meta.get("spine_in", spine)
                doc = pymupdf.open(str(source))
                page = doc[0]
                x0 = (0.125 + float(trim_w) + float(spine)) * 72
                clip = pymupdf.Rect(x0, 0, page.rect.width, page.rect.height)
                zoom = 480 / max(clip.width, 1)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
                pix.save(str(cache))
                doc.close()
            return cache
        except Exception:  # noqa: BLE001 - a missing thumbnail is not fatal
            return None

    # ------------------------------------------------------------ files
    def build_files(self, slug: str) -> list[dict]:
        path = self.resolve(slug)
        build = path / "build"
        if not build.is_dir():
            return []
        prefix = load_book(path).slug
        known = [
            ("interior", f"{prefix}-paperback-interior.pdf", "Paperback interior", "pdf"),
            ("cover", f"{prefix}-paperback-cover.pdf", "Paperback cover", "pdf"),
            ("proof", f"{prefix}-cover-proof.pdf", "Cover with guides", "pdf"),
            ("epub", f"{prefix}-kindle.epub", "Kindle EPUB", "epub"),
            ("ebook_cover", f"{prefix}-kindle-cover.jpg", "Kindle cover", "jpg"),
            ("listing", "listing.txt", "Listing sheet", "txt"),
            ("checklist", "checklist.md", "Upload checklist", "md"),
            ("metadata", "metadata.json", "Build metadata", "json"),
            ("preflight", "preflight.txt", "Preflight report", "txt"),
        ]
        items = []
        for key, name, label, kind in known:
            file = build / name
            if file.is_file():
                items.append(
                    {
                        "key": key,
                        "name": name,
                        "label": label,
                        "kind": kind,
                        "size": file.stat().st_size,
                    }
                )
        return items

    def build_file(self, slug: str, kind: str) -> Path:
        for item in self.build_files(slug):
            if item["key"] == kind:
                return self.resolve(slug) / "build" / item["name"]
        raise FileNotFoundError("file has not been built yet")

    def zip_build(self, slug: str) -> Path:
        import zipfile

        build = self.resolve(slug) / "build"
        target = self.cache_dir / f"{slug}-kdp-files.zip"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for item in self.build_files(slug):
                if item["key"] in {"metadata", "preflight", "proof"}:
                    continue
                archive.write(build / item["name"], arcname=item["name"])
        return target

    def secret(self) -> str:
        path = self.root / ".secret"
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
        import secrets

        value = secrets.token_hex(32)
        path.write_text(value, encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return value
