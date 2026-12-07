# bookbuild

A small, editable book-production system. You write Markdown; it produces the
files KDP actually wants:

- a print-ready **interior PDF** at a real trim size
- a **wrap cover PDF** whose spine is calculated from the real page count
- a reflowable **EPUB** and a **Kindle cover JPG**
- a **listing sheet** and an **upload checklist** generated from your metadata
- a **preflight report** that catches the mistakes KDP rejects books for

It works for text-heavy books: technical manuals, poetry, essays, documentation,
memoir. It is not a layout program for illustrated children's books.

There is a command line and a local web interface. The web UI is designed to run
as a service on a home Mac; see [WEB.md](WEB.md).

```
books/tech-manual/
├── book.yaml            all metadata, trim size, paper, cover copy, prices
├── content/*.md         the manuscript
├── assets/              images referenced from Markdown
└── build/               generated, safe to delete
```

---

## Install

Requirements:

- Python 3.10+
- [Pandoc](https://pandoc.org/installing.html) 3.x (`brew install pandoc`)
- Pango, for WeasyPrint (macOS: `brew install pango`; Debian/Ubuntu:
  `sudo apt install libpango-1.0-0 libpangoft2-1.0-0`)

Then:

```bash
cd ~/Documents/git/bookbuild
./bookbuild.sh --help
```

The wrapper creates `.venv/` on first use and installs WeasyPrint, PyYAML,
PyMuPDF, Pillow, Flask, Waitress, and ruamel.yaml into it. Nothing is installed
globally.

If WeasyPrint reports `cannot load library 'libgobject-2.0-0'`, the Python
package is installed but the Pango/GLib system libraries are not. Run
`brew install pango` on macOS (or the package listed above on Linux) and retry;
`pip` cannot install these libraries.

---

## Quick start

```bash
# See a finished example, end to end
./bookbuild.sh build examples/tech-manual

# Or run the web interface at http://127.0.0.1:8787
./bookbuild.sh web

# Start your own book
./bookbuild.sh new books/my-book --profile tech \
  --title "My Book" --author "My Name"

# Edit books/my-book/book.yaml and content/*.md, then:
./bookbuild.sh build books/my-book
```

Or with `make`:

```bash
make build BOOK=examples/poetry
make preflight BOOK=books/my-book
make clean BOOK=books/my-book
```

Output lands in `books/my-book/build/`:

| File | What it is |
|---|---|
| `<slug>-paperback-interior.pdf` | Upload as the paperback manuscript |
| `<slug>-paperback-cover.pdf` | Upload as the paperback cover |
| `<slug>-cover-proof.pdf` | Same cover with trim / safe-area / spine guides |
| `<slug>-kindle.epub` | Upload as the eBook manuscript |
| `<slug>-kindle-cover.jpg` | Upload as the eBook cover (1600×2560) |
| `listing.txt` | Description, keywords, categories, prices, print settings |
| `checklist.md` | Step-by-step KDP to-do, pre-filled with your values |
| `preflight.txt` | Human-readable results of the last preflight |
| `metadata.json` | Machine-readable summary of the build |
| `geometry.json` | Page count, margins, spine, cover size used |

---

## Writing

Content is plain Markdown, one chapter (or poem) per `#` heading. Files are read
in filename order, so number them: `01-...md`, `02-...md`.

### Structural conventions

| You write | You get |
|---|---|
| `# Title` | A chapter, starting on a new page (and on a right-hand page if configured) |
| `## Section` | A section, in the TOC and PDF bookmarks |
| `# Title {.unnumbered}` | A chapter with no "Chapter N" label (appendices) |
| `---` front matter with `part: "II. Signals"` | A part divider page before that file |
| `> quote` | A block quote |
| `::: note` … `:::` | A labelled callout (`note`, `tip`, `warning`, `example`) |
| `::: center` … `:::` | A centred block (`center`, `right`) |
| `[text]{.underline}` | Underlined text |
| `[text]{.font-georgia}` | That phrase in a configured extra font |
| `[text]{.size-140}` | Larger or smaller text (80–200%) |

Per-file front matter is how you group chapters into parts:

```markdown
---
part: "II. Signals"
---

# Static
...
```

### Tech profile

Standard Markdown plus:

````markdown
```bash
tcpdump -i en0 -n -s 0 -w capture.pcap
```

| Flag | Meaning |
|---|---|
| `-n` | No name resolution |

![A caption goes here](assets/diagram.png)

::: warning
Anything the reader should not do.
:::

- [ ] A task list item
- [x] A finished one
````

Footnotes become **endnotes** at the end of the chapter. Math is not supported
(WeasyPrint does not render MathML); use an image if you need an equation.

### Poetry profile

The poetry profile turns on hard line breaks, so line endings are preserved
exactly. A blank line starts a new stanza. Leading spaces indent a line.

```markdown
# First Light

The kettle ticks itself awake
  and the window turns from ink
to a blue that has no name yet.

A plane crosses, too high to hear,
  leaving a line that will not last
the way the day will.
```

Stanzas never split across pages. Hyphenation is off. Poems start on a new page;
set `chapter_start: right` if you want each poem on a right-hand page (this adds
blank pages).

---

## `book.yaml`

Only a handful of fields usually need editing. Defaults come from the profile.

| Key | Meaning |
|---|---|
| `profile` | `tech`, `poetry`, or `plain` |
| `title`, `subtitle`, `author` | Must match the cover; used in metadata and headings |
| `year`, `edition`, `publisher`, `isbn` | Copyright page and listing |
| `trim` | `7x10`, `6x9`, `5.5x8.5`, … (must be a KDP trim size) |
| `paper` | `bw-white`, `bw-cream`, `standard-color`, `premium-color` |
| `chapter_start` | `page`, `right`, or `auto` |
| `numbered_chapters` | Adds "Chapter 1", "Chapter 2" above each `#` heading |
| `chapter_label` | The word used for that label |
| `toc_depth` | `1` (chapters only) or `2` (chapters and sections) |
| `pad_to_even` | Add a blank last page when the count is odd |
| `description_html` | The KDP description, with HTML |
| `description_text` | Plain-text fallback; generated from the HTML if omitted |
| `keywords`, `categories` | Copied into `listing.txt` |
| `typography.body_font`, `heading_font`, `mono_font` | Any installed font family |
| `typography.inline_fonts` | Optional pinned families, shown first in the editor’s font menu |
| `typography.body_size`, `line_height`, `align`, `hyphenate` | Type settings |
| `typography.margins_in` | `top`, `bottom`, `outside` (inside gutter is calculated) |
| `typography.running_heads`, `folio` | Headers and page numbers (`center`, `outer`, `none`) |
| `frontmatter.dedication`, `epigraph`, `copyright_extra` | Front matter |
| `backmatter.about_author`, `also_by`, `colophon` | Back matter |
| `cover.*` | Colours, kicker, tagline, back blurb, author bio, pattern |
| `print.price_usd`, `ebook.price_usd` | Used in listing and checklist |

Margins are clamped to KDP's minimums. The gutter is recalculated from the real
page count (0.375 in for 24–150 pages, rising to 0.875 in above 700).

---

## Web interface

```bash
./bookbuild.sh web                    # http://127.0.0.1:8787
./bookbuild.sh web --host 0.0.0.0     # reachable on the LAN
```

The UI wraps the same pipeline: create a book, edit chapters in the browser,
change settings or cover copy, press Build, read preflight, download the ZIP. The
data directory defaults to `~/bookbuild`; `BOOKBUILD_DATA` overrides it.

For a Mac mini that stays up, install the LaunchAgent:

```bash
cp deploy/web.env.example ~/.config/bookbuild/web.env   # set password + bind
./deploy/install-launchd.sh
```

Full deployment, security, backup, and troubleshooting notes: [WEB.md](WEB.md).

## Why page count drives everything

KDP's spine width is page count × paper thickness. For premium colour that is
0.002347 in per page; a 22-page book gets a 0.052 in spine. Add two pages and the
cover is wrong. This is the most common way a self-published cover fails review.

`bookbuild` therefore:

1. renders the interior with provisional margins
2. counts the pages
3. recalculates the gutter from KDP's page-count table
4. re-renders until the page count is stable
5. computes a TOC with the final page numbers
6. builds the cover from the final count
7. re-checks that the cover width matches the interior

Change the text, rebuild, and the cover follows. You never compute a spine by
hand.

---

## Preflight

Every build ends with a report:

```
[  ok  ] interior trim size — 7.000 x 10.000 in (want 7 x 10)
[  ok  ] interior page count — 34 pages
[  ok  ] interior margins — inside 0.950in (min 0.375), outside/top/bottom min 0.700in
[  ok  ] interior fonts embedded — 12 fonts
[  ok  ] cover size — 14.406 x 10.250 in (want 14.406 x 10.250 for 34 pages)
[  ok  ] EPUB mimetype — first entry, stored, correct value
```

Checks:

- trim size matches `book.yaml`
- page count ≥ 24 (KDP's hard minimum) and under the paper's practical ceiling
- gutter meets KDP's minimum for the actual page count
- all fonts are embedded
- raster images are at least ~300 dpi at their placed size
- cover is one page, at the exact wrap size for the page count
- cover fonts embedded; file under 40 MB
- Kindle cover is 1600×2560, RGB, under 50 MB
- EPUB is a valid ZIP, `mimetype` first and uncompressed, container and OPF
  resolve, every manifest file exists, every spine item resolves, every XHTML
  file is well-formed, cover and nav are present

A `FAIL` exits non-zero. A `WARN` does not block, but read it.

Some failures are content problems, not bugs: fewer than 24 pages is real, and
KDP will reject the upload. The report tells you how many pages to add.

---

## Design

Print styles live in `templates/css/`:

- `base.css` — typography, front matter, TOC, tables, code, callouts
- `tech.css` — chapter openers, code density, tables
- `poetry.css` — verse spacing, centred titles, no hyphenation
- `epub.css` — the reflowable eBook
- syntax-highlighting colours are generated by pandoc at build time

Everything is ordinary CSS Paged Media. Change a font size, a colour, or a rule
and rebuild. Page geometry is generated separately in `geometry.css` (in memory)
from your trim size and the real page count, so do not hard-code page sizes in
`base.css`.

Covers are generated from `cover.*` in `book.yaml`. They are intentionally
typographic: a colour field, a subtle pattern, your title, and the back copy. To
use artwork instead, set `cover.front_image: assets/art.png`; it is placed under
the title. Swap `cover.pattern` between `grid`, `rings`, and `none`.

The cover proof (`<slug>-cover-proof.pdf`) draws dashed trim, safe-area, and
spine lines on a copy so you can see where text must not go. The upload file has
no guides.

---

## Uploading

Open `build/checklist.md` and follow it. The short version:

**Paperback** → Create paperback:

1. Details: copy from `listing.txt`; categories and keywords included.
2. Content: choose the ink/paper and trim size from `listing.txt`, then upload
   the interior and cover PDFs. Bleed: No.
3. Rights & pricing: set the list price from `listing.txt`.

**Kindle eBook** → Create eBook:

1. Details: same metadata.
2. Content: upload the EPUB and the JPG cover.
3. Pricing: 70% royalty requires a price between $2.99 and $12.99 and at least
   20% below the print price.

Order a printed proof before publishing. Colours and paper differ from screens.

---

## Sharp edges

- **24-page minimum.** KDP will not accept a thinner paperback. Poetry
  collections and short guides hit this often. Add poems, front matter, or an
  appendix; do not pad with blank pages.
- **Front matter is unnumbered.** Folios start at 1 on the first chapter page.
  TOC numbers match the printed folios.
- **Footnotes are endnotes.** WeasyPrint has no page-bottom footnote support.
- **No interior bleed.** Covers have bleed; interior pages do not. If you need
  full-page colour to the edge, this template is the wrong tool.
- **No MathML.** Use an image for equations.
- **TOC titles do not wrap.** Very long chapter titles can overrun the leaders.
  Shorten the heading or use a shorter TOC label.
- **Part dividers are not in the EPUB navigation.** They render as a styled page
  in the eBook, but the Kindle TOC lists chapters only.
- **Fonts default to Arial** for body and headings, and **Courier New** for code
  and monospace. Change `typography.body_font`, `heading_font`, and `mono_font`
  in Settings or `book.yaml`; any installed family works.
- **Per-word fonts are Pandoc spans** (`[text]{.font-georgia}`). A short
  **safe-font** list (Arial, Georgia, Times New Roman, …) is always at the top
  of the menu, followed by every installed family. Print embeds the font; an
  EPUB reader may substitute one it does not have. Pin a family in
  `typography.inline_fonts` if you build on a machine that lacks it.
- **Page count changes the cover.** Always rebuild the cover after a text change;
  `./bookbuild.sh build` does both.
- **KDP's rules change.** The numbers here are current at the time of writing.
  The checklist repeats them so you can confirm against KDP's own page.
- **The web UI is single-user.** Basic auth is optional and cleartext on the LAN;
  use it only on a trusted network or behind Tailscale/HTTPS.

---

## Layout of the template

```
bookbuild/
├── bookbuild.sh            wrapper: venv + CLI
├── bookbuild/              pipeline and web app
│   ├── cli.py              build / interior / cover / epub / listing / preflight
│   ├── config.py           book.yaml loading, profiles, scaffolding
│   ├── kdp.py              trim sizes, paper thickness, margins, spine, cover size
│   ├── markdown.py         preprocessing, pandoc, heading and part extraction
│   ├── render.py           front matter, TOC, pagination, interior PDF
│   ├── cover.py            wrap cover, ebook cover, proof guides
│   ├── epub.py             reflowable EPUB via pandoc
│   ├── preflight.py        the checks
│   ├── listing.py          listing.txt and checklist.md
│   ├── pipeline.py         one build path for CLI and web
│   └── web/                Flask app: library, editor, build queue, UI
├── templates/css/          editable print and EPUB styles
├── web-src/                live-preview editor source (CodeMirror 6)
├── deploy/                 launchd agent + env file for a Mac mini
├── tests/                  web and pipeline smoke tests
├── examples/tech-manual/   a complete 34-page technical book
├── examples/poetry/        a complete 32-page poetry collection
├── WEB.md                  running it as a home service
└── Makefile
```

Each example is a working book. Copy one and replace the text.

---

## Credits and provenance

- **The workflow shape** — interior PDF, wrap cover, EPUB, Kindle cover, listing
  sheet and upload checklist — follows a KDP export bundle generated by
  **kdpbook.io** for a sample book. That bundle was the reference for what a
  self-published package needs to contain. No kdpbook.io code, files or branding
  are included, and this project is not affiliated with it.
- **Print geometry** — trim sizes, spine widths, gutter minimums, bleed and
  barcode placement follow **Amazon KDP's published documentation**. KDP changes
  these rules occasionally; the preflight report and checklist repeat the values
  so they can be checked against KDP's current pages. Not affiliated with Amazon.
- **Built with open tools** — [Pandoc](https://pandoc.org) for Markdown to HTML
  and EPUB, [WeasyPrint](https://weasyprint.org) for CSS Paged Media PDFs,
  [PyMuPDF](https://pymupdf.readthedocs.io) for page geometry and thumbnails,
  [Flask](https://flask.palletsprojects.com) and
  [Waitress](https://docs.pylonsproject.org/projects/waitress/) for the web UI,
  [ruamel.yaml](https://yaml.dev/doc/ruamel.yaml/) for comment-preserving YAML,
  and [Pillow](https://python-pillow.org) for images.
- **The editor** — the live-preview Markdown editor is built with
  [CodeMirror 6](https://codemirror.net) and Lezer, bundled with
  [esbuild](https://esbuild.github.io). Its interaction is inspired by
  **Obsidian's Live Preview**: the Markdown source stays canonical; styling and
  hidden syntax markers are decorations, not a separate rich-text document.
- **Fonts** are not bundled. The defaults are Arial for text and Courier New for
  monospace; set different families in `book.yaml` elsewhere.

Rebuild the editor after changing `web-src/src/editor.js`:

```bash
cd web-src
npm install
npm run build      # writes bookbuild/web/static/editor.js
```

## No AI in the pipeline

`bookbuild` does not call an AI service and contains no model. It does not write,
rewrite, summarize, translate, illustrate, or "improve" your text. The pipeline
is deterministic: your Markdown, your images, and CSS in; PDF, EPUB and a cover
out. The web editor is a text editor with live styling — every keystroke is
stored as the Markdown you typed, and nothing is generated for you.

The books in `examples/` are demo content used to exercise the layout; they are
not produced while you use the tool and are not meant for publication. Replace
them with your own manuscript.

KDP asks whether AI was used in creating a book. That answer depends on how you
made your text and images, not on this software: the tool itself contributes no
AI-generated content.

## Source of truth

Nothing is uploaded to a service and no binary template is hidden in the
pipeline. The book is Markdown and `book.yaml`; the styles are plain CSS. That
means the manuscript can be rebuilt, diffed, and corrected indefinitely, and the
cover can always be regenerated from the current page count.
