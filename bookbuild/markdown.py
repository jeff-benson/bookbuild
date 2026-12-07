"""Read the book's Markdown, preprocess it, and convert it with pandoc."""

from __future__ import annotations

import html
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import yaml

PANDOC = "pandoc"

BASE_EXTENSIONS = (
    "markdown"
    "+fenced_divs"
    "+pipe_tables"
    "+footnotes"
    "+definition_lists"
    "+task_lists"
    "+strikeout"
    "+superscript"
    "+subscript"
    "+smart"
    "+implicit_figures"
    "+auto_identifiers"
    "-tex_math_dollars"
)

POETRY_EXTENSIONS = BASE_EXTENSIONS + "+hard_line_breaks"

FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.S)
VERSE_SKIP_RE = re.compile(r"^\s*(#|>|:::|```|~~~|\||-{1,3}\s|\d+\.\s)")


@dataclass
class SourceFile:
    path: Path
    meta: dict = field(default_factory=dict)
    body: str = ""


def read_sources(book) -> list[SourceFile]:
    files: list[SourceFile] = []
    for path in book.content_files:
        text = path.read_text(encoding="utf-8")
        meta: dict = {}
        m = FRONT_MATTER_RE.match(text)
        if m:
            meta = yaml.safe_load(m.group(1)) or {}
            text = text[m.end():]
        files.append(SourceFile(path=path, meta=meta, body=text))
    return files


def _protect_verse_indent(text: str, in_fence: bool = False) -> str:
    """Turn leading spaces into no-break spaces so pandoc keeps poem indents.

    Markdown strips leading whitespace (and 4+ spaces would make a code block),
    so verse indentation has to be encoded before pandoc sees it.
    """
    out: list[str] = []
    for line in text.splitlines():
        if line.strip().startswith("```") or line.strip().startswith("~~~"):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence or not line.strip() or VERSE_SKIP_RE.match(line):
            out.append(line)
            continue
        leading = len(line) - len(line.lstrip(" "))
        if leading:
            out.append("\u00a0" * leading + line[leading:])
        else:
            out.append(line)
    return "\n".join(out)


def part_page_html(book, part: str, index: int) -> str:
    """A part divider as a raw HTML block.

    Pandoc parses Markdown inside <section>/<div>, which turns a title like
    "II. Signals" into an ordered list. The {=html} fence keeps it verbatim.
    """
    number = index
    block = (
        f'<section class="part-page" id="part-{number}">\n'
        f'  <div class="part-number">{number:02d}</div>\n'
        f'  <div class="part-rule"></div>\n'
        f'  <div class="part-title">{html.escape(part)}</div>\n'
        f"</section>"
    )
    return f"\n\n```{{=html}}\n{block}\n```\n\n"


def assemble_markdown(book, sources: list[SourceFile]) -> str:
    chunks: list[str] = []
    seen_parts: set[str] = set()
    part_index = 0
    for src in sources:
        part = src.meta.get("part")
        if part and part not in seen_parts:
            part_index += 1
            seen_parts.add(part)
            chunks.append(part_page_html(book, str(part), part_index))
        body = src.body
        if book.profile == "poetry" and src.meta.get("verse", True):
            body = _protect_verse_indent(body)
        chunks.append(body.strip("\n"))
    return "\n\n".join(chunks) + "\n"


def run_pandoc(book, markdown: str) -> str:
    fmt = POETRY_EXTENSIONS if book.profile == "poetry" else BASE_EXTENSIONS
    highlight = (
        ["--no-highlight"] if book.profile == "poetry" else ["--syntax-highlighting=tango"]
    )
    cmd = [
        PANDOC,
        "--from",
        fmt,
        "--to",
        "html5",
        "--wrap=none",
        "--markdown-headings=atx",
        *highlight,
    ]
    try:
        proc = subprocess.run(
            cmd,
            input=markdown,
            text=True,
            capture_output=True,
            cwd=str(book.root),
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "pandoc was not found. Install it with `brew install pandoc` "
            "(or see pandoc.org/installing)."
        ) from exc
    if proc.returncode != 0:
        raise RuntimeError(f"pandoc failed:\n{proc.stderr.strip()}")
    return proc.stdout


def highlighting_css() -> str:
    """Pandoc's token CSS, extracted from its standalone output."""
    probe = "```python\nx = 1  # probe\n```\n"
    proc = subprocess.run(
        [PANDOC, "-f", "markdown", "-t", "html5", "--standalone",
         "--syntax-highlighting=tango"],
        input=probe,
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        return ""
    style = re.search(r"<style>(.*?)</style>", proc.stdout, re.S)
    if not style:
        return ""
    css = style.group(1)
    start = css.find("pre > code.sourceCode")
    return css[start:] if start >= 0 else ""


HEADING_RE = re.compile(r"<h([12])\b([^>]*)>(.*?)</h\1>", re.S)
PART_RE = re.compile(r'<section class="part-page" id="([^"]+)">.*?<div class="part-title">(.*?)</div>', re.S)
ID_RE = re.compile(r'id="([^"]+)"')
TAG_RE = re.compile(r"<[^>]+>")


@dataclass
class Heading:
    level: int
    id: str
    title: str
    kind: str = "heading"  # heading | part


def collect_headings(body_html: str, toc_depth: int) -> list[Heading]:
    items: list[tuple[int, Heading]] = []
    for m in HEADING_RE.finditer(body_html):
        level = int(m.group(1))
        attrs = m.group(2)
        if "no-toc" in attrs or level > toc_depth:
            continue
        id_m = ID_RE.search(attrs)
        if not id_m:
            continue
        label = html.unescape(TAG_RE.sub("", m.group(3))).strip()
        items.append((m.start(), Heading(level, id_m.group(1), label)))
    for m in PART_RE.finditer(body_html):
        label = html.unescape(TAG_RE.sub("", m.group(2))).strip()
        items.append((m.start(), Heading(0, m.group(1), label, kind="part")))
    items.sort(key=lambda pair: pair[0])
    return [h for _, h in items]
