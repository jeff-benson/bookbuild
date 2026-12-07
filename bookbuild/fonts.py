"""Installed font discovery and per-book font choices.

Per-word fonts are written as Markdown spans: ``[text]{.font-georgia}``. The
class name is derived from the font family and the matching CSS is generated at
build time, so the manuscript stays plain Markdown and the EPUB and print
outputs agree.
"""

from __future__ import annotations

import functools
import hashlib
import re
import subprocess

# Always shown at the top of the Content editor's font menu. Chosen to be
# present on macOS, Windows and most e-book reading systems, so a manuscript
# that uses one still resolves when it is built elsewhere. The CSS is generated
# even when the family is not installed on this machine.
SAFE_FONTS = (
    "Arial",
    "Calibri",
    "Cambria",
    "Constantia",
    "Courier New",
    "Georgia",
    "Helvetica",
    "Palatino",
    "Palatino Linotype",
    "Tahoma",
    "Times New Roman",
    "Trebuchet MS",
    "Verdana",
)

# Per-word text sizes, as a percentage of the surrounding paragraph. 100 is
# the default and removes the class. The same list drives the editor buttons,
# the dropdown and the generated CSS.
SIZE_STEPS = (80, 90, 100, 110, 120, 140, 160, 200)

# Used when fontconfig is unavailable (and for names that are referenced in
# book.yaml but not installed on this machine).
FALLBACK_FONTS = (
    "Arial",
    "Avenir Next",
    "Baskerville",
    "Bodoni 72",
    "Charter",
    "Courier New",
    "Georgia",
    "Gill Sans",
    "Helvetica",
    "Hoefler Text",
    "Iowan Old Style",
    "Menlo",
    "Optima",
    "Palatino",
    "SF Mono",
    "Times New Roman",
    "Verdana",
)


@functools.lru_cache(maxsize=1)
def installed_fonts() -> tuple[str, ...]:
    """Font families known to fontconfig, or a conservative fallback list."""
    families: set[str] = set()
    try:
        proc = subprocess.run(
            ["fc-list", "--format=%{family}\n"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.SubprocessError):
        proc = None

    if proc is not None and proc.returncode == 0:
        for line in proc.stdout.splitlines():
            # fontconfig may list localized names separated by commas; the
            # first entry is the primary family name.
            name = line.split(",")[0].strip()
            if name and not name.startswith("."):
                families.add(name)

    if not families:
        families.update(FALLBACK_FONTS)
    return tuple(sorted(families, key=str.casefold))


def font_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")
    return slug or "font"


def inline_font_names(book) -> list[str]:
    raw = book.get("typography.inline_fonts", []) or []
    if isinstance(raw, str):
        raw = [raw]
    names: list[str] = []
    for item in raw:
        name = str(item).strip()
        if name and name not in names:
            names.append(name)
    return names


def _unique_slug(name: str, used: set[str]) -> str:
    """A stable class slug; hash collisions so ordering does not matter much."""
    base = font_slug(name)
    slug = base
    if slug in used:
        digest = hashlib.sha1(str(name).encode("utf-8")).hexdigest()[:4]
        slug = f"{base}-{digest}"
        counter = 2
        while slug in used:
            slug = f"{base}-{digest}-{counter}"
            counter += 1
    used.add(slug)
    return slug


def font_choices(book) -> list[dict[str, str]]:
    """Every font offered by the Content editor's font menu.

    The book roles come first, then pinned families from
    ``typography.inline_fonts``, then every family installed on this machine.
    """
    typo = book.get("typography", {}) or {}
    body = str(typo.get("body_font") or "Arial")
    heading = str(typo.get("heading_font") or "Arial")
    mono = str(typo.get("mono_font") or "Courier New")

    choices: list[dict[str, str]] = []
    used_classes: set[str] = set()
    used_families: set[str] = set()

    def add(key: str, family: str, fallback: str, label: str, group: str) -> None:
        choices.append(
            {
                "key": key,
                "label": label,
                "family": family,
                "fallback": fallback,
                "group": group,
            }
        )

    roles = (
        ("font-body", body, "serif", "Body"),
        ("font-heading", heading, "sans-serif", "Heading"),
        ("font-mono", mono, "monospace", "Mono"),
    )
    # Reserve the role classes so a family called "Body" cannot take them.
    for key, _family, _fallback, _role in roles:
        used_classes.add(key[len("font-") :])

    # Safe fonts are always offered, even when not installed here. A family
    # that is also a book role appears in both groups with a different class.
    for name in SAFE_FONTS:
        folded = name.casefold()
        if folded in used_families:
            continue
        used_families.add(folded)
        add(f"font-{_unique_slug(name, used_classes)}", name, "", name, "Safe fonts")

    for key, family, fallback, role in roles:
        used_families.add(family.casefold())
        add(key, family, fallback, f"{role} · {family}", "Book fonts")

    # Optional favourites; useful for families that are not installed on the
    # build machine but should still resolve in the manuscript.
    for name in inline_font_names(book):
        if name.casefold() in used_families:
            continue
        used_families.add(name.casefold())
        add(f"font-{_unique_slug(name, used_classes)}", name, "", name, "Pinned")

    for name in installed_fonts():
        if name.casefold() in used_families:
            continue
        used_families.add(name.casefold())
        add(f"font-{_unique_slug(name, used_classes)}", name, "", name, "Installed fonts")

    return choices


def font_choice_groups(book) -> list[tuple[str, list[dict[str, str]]]]:
    """The editor menu, in display order, grouped for <optgroup>."""
    order = ("Safe fonts", "Book fonts", "Pinned", "Installed fonts")
    choices = font_choices(book)
    groups: dict[str, list[dict[str, str]]] = {name: [] for name in order}
    for choice in choices:
        groups.setdefault(choice["group"], []).append(choice)
    return [(name, groups[name]) for name in order if groups.get(name)]


def font_options(book=None) -> list[str]:
    """Installed families, safe families, and any this book references."""
    names = set(installed_fonts())
    names.update(SAFE_FONTS)
    if book is not None:
        typo = book.get("typography", {}) or {}
        for key in ("body_font", "heading_font", "mono_font"):
            value = str(typo.get(key, "") or "").strip()
            if value:
                names.add(value)
        names.update(inline_font_names(book))
    return sorted(names, key=str.casefold)


def _css_string(value: str) -> str:
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", " ")
        .replace("\n", " ")
    )


def size_css(prefix: str = "") -> str:
    """CSS for the per-word size classes (``.size-120``, ``.cm-size-120``)."""
    return "\n".join(
        f".{prefix}size-{step} {{ font-size: {step}%; }}"
        for step in SIZE_STEPS
        if step != 100
    )


def font_css(book, prefix: str = "") -> str:
    """CSS rules for the book's font classes.

    ``prefix="cm-"`` produces the selectors used by the live-preview editor.
    """
    rules: list[str] = []
    for choice in font_choices(book):
        family = _css_string(choice["family"])
        stack = f'"{family}"'
        if choice.get("fallback"):
            stack += f", {choice['fallback']}"
        rules.append(f'.{prefix}{choice["key"]} {{ font-family: {stack}; }}')
    return "\n".join(rules)
