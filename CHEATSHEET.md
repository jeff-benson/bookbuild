# Writing cheat sheet

Everything here is ordinary Markdown with a few small conventions. Pandoc does
the parsing; nothing is proprietary.

## Chapters and sections

```markdown
# Chapter title

## Section

### Subsection
```

- `#` starts a new page. With `numbered_chapters: true`, it also prints
  "Chapter 1", "Chapter 2", and so on.
- `# Appendix: Data {.unnumbered}` opts out of the chapter number.
- Headings get stable IDs and become PDF bookmarks automatically.
- `##` appears in the TOC when `toc_depth: 2`.

## Parts

Add front matter to the first file of the part:

```markdown
---
part: "II. Signals"
---

# Static
...
```

A divider page is inserted once per unique part name. Every `part:` value needs
its own file boundary, but a part can contain many chapters.

## Emphasis and inline code

```markdown
**bold**  *italic*  `code`  ~~struck~~  H~2~O  10^6^
```

## Lists

```markdown
- item
- item
  - nested

1. first
2. second

- [ ] open task
- [x] done task
```

Task lists print as checkbox glyphs.

## Quotes

```markdown
> A quotation.
> A second line of the same quotation.
```

In the poetry profile a block quote is styled as an epigraph inside a poem.

## Tables

```markdown
| Flag | Meaning |
|------|---------|
| `-n` | No name resolution |
| `-s` | Snaplen |
```

The first row is the header and repeats if a table breaks across pages. Keep
cells short; wide tables will wrap.

## Code

````markdown
```bash
tcpdump -i en0 -n -s 0 -w capture.pcap
```
````

Syntax highlighting uses the language name. Long lines wrap; keep code under
about 70 characters for a 7×10 book. Use `text` for unhighlighted output.

## Callouts

```markdown
::: note
Useful context.
:::

::: tip
A shortcut or a better way.
:::

::: warning
Something that can break production.
:::

::: example
A worked example.
:::
```

Available classes: `note`, `tip`, `warning`, `example`. They are styled in both
print and EPUB.

## Images

```markdown
![Figure 1. The capture point](assets/capture-point.png)
```

- Put files in the book's `assets/` directory.
- Use PNG for diagrams and line art, JPEG for photographs.
- Supply images at 300 dpi at their printed size. A 3-inch-wide image should be
  at least 900 px wide.
- An image alone in a paragraph becomes a figure with a caption.
- A caption written in the alt text is used verbatim, so do not repeat "Figure
  1" in the surrounding prose.

## Footnotes

```markdown
A claim that needs a note.[^1]

[^1]: The note itself.
```

Footnotes are collected as endnotes at the end of the chapter. That is a print
limitation, not a bug.

## Poetry

```
# Poem title

A line as written.
  An indented line keeps its indent.
A third line.

A new stanza begins after a blank line.
```

Rules:

- Line breaks are preserved exactly.
- Blank lines separate stanzas; stanzas never split across a page.
- Leading spaces indent. Two spaces is the convention used in the example.
- Hyphenation is off.
- A `>` block before the first stanza becomes an epigraph.
- Each poem starts on a new page. `chapter_start: right` puts poems on
  right-hand pages and inserts blanks where needed.
- Long lines will run past the margin. Keep verse under about 60 characters in
  the 5.5×8.5 trim, or shorten the line.

## Front and back matter

Front matter is generated from `book.yaml`:

```yaml
frontmatter:
  dedication: "For M."
  epigraph: "A line worth putting before the book."
  epigraph_source: "— Someone"
  copyright_extra: |
    A disclaimer, a licence note, or a printing history.
```

Back matter:

```yaml
backmatter:
  about_author: |
    Two paragraphs about you.
  also_by:
    - "Another Book (2024)"
  colophon: "Set in Iowan Old Style. Built from Markdown."
```

## Things that need a rebuild

Every content change needs `./bookbuild.sh build <book>`. There is no watch
mode, because a full rebuild is only a few seconds and because the cover depends
on the final page count.

If you change only the styles, `./bookbuild.sh interior <book>` is enough. If
you change the text, build everything so the spine stays correct.
