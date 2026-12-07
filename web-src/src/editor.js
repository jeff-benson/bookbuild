import { EditorState, Compartment } from "@codemirror/state";
import {
  EditorView,
  Decoration,
  WidgetType,
  ViewPlugin,
  keymap,
  drawSelection,
  dropCursor,
} from "@codemirror/view";
import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";
import { syntaxTree, indentOnInput } from "@codemirror/language";
import { GFM } from "@lezer/markdown";

/*
 * A Markdown editor with an Obsidian-like live preview.
 *
 * The document is always the raw Markdown: decorations style it and hide
 * syntax markers on lines the cursor is not on. Nothing is converted to HTML
 * and back, so front matter, callouts, tables, poetry indentation and any
 * other syntax survive untouched.
 */

class FenceLabelWidget extends WidgetType {
  constructor(label) {
    super();
    this.label = label;
  }

  eq(other) {
    return other.label === this.label;
  }

  toDOM() {
    const span = document.createElement("span");
    span.className = "cm-fence-label";
    span.textContent = this.label || "code";
    return span;
  }
}

class ImageWidget extends WidgetType {
  constructor(src, alt, base) {
    super();
    this.src = src;
    this.alt = alt;
    this.base = base;
  }

  eq(other) {
    return other.src === this.src && other.alt === this.alt && other.base === this.base;
  }

  toDOM() {
    const wrap = document.createElement("span");
    wrap.className = "cm-image-widget";
    const img = document.createElement("img");
    try {
      img.src = new URL(this.src, this.base).href;
    } catch {
      img.src = this.src;
    }
    img.alt = this.alt || "";
    img.loading = "lazy";
    wrap.appendChild(img);
    if (this.alt) {
      const caption = document.createElement("span");
      caption.className = "cm-image-caption";
      caption.textContent = this.alt;
      wrap.appendChild(caption);
    }
    return wrap;
  }

  ignoreEvent() {
    return false;
  }
}

function activeLines(state) {
  const lines = new Set();
  for (const range of state.selection.ranges) {
    const first = state.doc.lineAt(range.from).number;
    const last = state.doc.lineAt(range.to).number;
    for (let n = first; n <= last; n += 1) lines.add(n);
  }
  return lines;
}

function buildDecorations(view, imageBase) {
  const { state } = view;
  const doc = state.doc;
  const cursorLines = activeLines(state);
  const ranges = [];
  const replaced = [];

  const addLine = (pos, className) => {
    ranges.push(Decoration.line({ class: className }).range(pos));
  };

  const addMark = (from, to, className) => {
    if (to > from) ranges.push(Decoration.mark({ class: className }).range(from, to));
  };

  const addReplace = (from, to, decoration) => {
    if (to <= from) return;
    for (const [a, b] of replaced) {
      if (from < b && to > a) return; // never overlap two replacements
    }
    replaced.push([from, to]);
    ranges.push((decoration || Decoration.replace({})).range(from, to));
  };

  // Front matter: dim it, but keep it editable and visible.
  let frontMatterEnd = 0;
  if (doc.lines > 1 && doc.line(1).text.trim() === "---") {
    for (let n = 2; n <= doc.lines; n += 1) {
      if (doc.line(n).text.trim() === "---") {
        frontMatterEnd = n;
        break;
      }
    }
    if (frontMatterEnd) {
      for (let n = 1; n <= frontMatterEnd; n += 1) addLine(doc.line(n).from, "cm-frontmatter");
    }
  }

  // Line-level constructs. Scanning every line is cheap for chapters.
  let fence = false;
  let align = null;
  const literalLines = new Set();
  for (let n = 1; n <= frontMatterEnd; n += 1) literalLines.add(n);
  for (let n = frontMatterEnd + 1; n <= doc.lines; n += 1) {
    const line = doc.line(n);
    const text = line.text;
    const active = cursorLines.has(n);

    if (/^\s*(```|~~~)/.test(text)) {
      addLine(line.from, "cm-fence");
      literalLines.add(n);
      const opening = !fence;
      fence = !fence;
      if (!active) {
        if (opening) {
          const label = text.replace(/^\s*(```|~~~)\s*/, "").split(/\s+/)[0];
          addReplace(
            line.from,
            line.to,
            Decoration.replace({ widget: new FenceLabelWidget(label) })
          );
        } else {
          addReplace(line.from, line.to);
        }
      }
      continue;
    }
    if (fence) {
      addLine(line.from, "cm-code");
      literalLines.add(n);
      continue;
    }

    // Alignment fences: ::: center / ::: right / ::: left … :::
    const alignOpen = /^\s*:::\s*(center|right|left)\s*$/.exec(text);
    if (alignOpen) {
      align = alignOpen[1];
      addLine(line.from, "cm-align-fence");
      continue;
    }
    if (align && /^\s*:::\s*$/.test(text)) {
      align = null;
      addLine(line.from, "cm-align-fence");
      continue;
    }
    if (align) addLine(line.from, "cm-align-" + align);

    const heading = /^(#{1,6})\s+/.exec(text);
    if (heading) {
      addLine(line.from, "cm-h" + heading[1].length);
      if (active) addMark(line.from, line.from + heading[0].length, "cm-marker");
      else addReplace(line.from, line.from + heading[0].length);
      continue;
    }

    const quote = /^(>\s?)+/.exec(text);
    if (quote) {
      addLine(line.from, "cm-quote");
      if (active) addMark(line.from, line.from + quote[0].length, "cm-marker");
      else addReplace(line.from, line.from + quote[0].length);
      continue;
    }

    if (/^\s*:::\s*\w*/.test(text)) {
      addLine(line.from, "cm-callout");
      continue;
    }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(text)) {
      addLine(line.from, "cm-hr");
      continue;
    }
    if (/^\s*[-*+]\s+\[[ xX]\]\s+/.test(text)) {
      addLine(line.from, "cm-task");
    }
  }

  // Inline constructs from the syntax tree, limited to what is on screen.
  const tree = syntaxTree(state);
  const inlineCodeRanges = [];
  tree.iterate({
    from: view.viewport.from,
    to: view.viewport.to,
    enter: (node) => {
      if (node.name === "InlineCode") inlineCodeRanges.push([node.from, node.to]);
      const text = doc.sliceString(node.from, node.to);
      const lineNumber = doc.lineAt(node.from).number;
      const active = cursorLines.has(lineNumber);

      if (node.name === "StrongEmphasis") {
        const marker = text.startsWith("**") ? "**" : text.startsWith("__") ? "__" : null;
        if (marker) {
          if (active) addMark(node.from, node.from + 2, "cm-marker");
          else addReplace(node.from, node.from + 2);
          addMark(node.from + 2, node.to - 2, "cm-strong");
          if (active) addMark(node.to - 2, node.to, "cm-marker");
          else addReplace(node.to - 2, node.to);
        }
        return;
      }

      if (node.name === "Emphasis") {
        const marker = text.startsWith("*") ? "*" : text.startsWith("_") ? "_" : null;
        if (marker) {
          if (active) addMark(node.from, node.from + 1, "cm-marker");
          else addReplace(node.from, node.from + 1);
          addMark(node.from + 1, node.to - 1, "cm-em");
          if (active) addMark(node.to - 1, node.to, "cm-marker");
          else addReplace(node.to - 1, node.to);
        }
        return;
      }

      if (node.name === "Strikethrough") {
        if (text.startsWith("~~")) {
          if (active) addMark(node.from, node.from + 2, "cm-marker");
          else addReplace(node.from, node.from + 2);
          addMark(node.from + 2, node.to - 2, "cm-strike");
          if (active) addMark(node.to - 2, node.to, "cm-marker");
          else addReplace(node.to - 2, node.to);
        }
        return;
      }

      if (node.name === "InlineCode") {
        const match = /^(`+)([\s\S]*?)\1$/.exec(text);
        if (match) {
          const ticks = match[1].length;
          if (active) {
            addMark(node.from, node.from + ticks, "cm-marker");
            addMark(node.to - ticks, node.to, "cm-marker");
          } else {
            addReplace(node.from, node.from + ticks);
            addReplace(node.to - ticks, node.to);
          }
          addMark(node.from + ticks, node.to - ticks, "cm-inline-code");
        }
        return;
      }

      if (node.name === "Image") {
        const match = /^!\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+["'][^"']*["'])?\s*\)$/.exec(text);
        if (match && !active) {
          addReplace(
            node.from,
            node.to,
            Decoration.replace({ widget: new ImageWidget(match[2], match[1], imageBase) })
          );
        }
        return;
      }

      if (node.name === "Link") {
        const split = text.indexOf("](");
        if (split > 0) {
          if (active) {
            addMark(node.from, node.from + 1, "cm-marker");
            addMark(node.from + split, node.to, "cm-marker");
          } else {
            addReplace(node.from, node.from + 1);
            addReplace(node.from + split, node.to);
          }
          addMark(node.from + 1, node.from + split, "cm-link");
        }
      }
    },
  });

  // Bracketed spans: [text]{.font-georgia} and [text]{.underline}.
  // Lezer treats the bracket part as a shortcut link, so scan for the span
  // form directly. Skip literal contexts (front matter, code).
  {
    const viewportText = doc.sliceString(view.viewport.from, view.viewport.to);
    const spanRe = /\[([^\[\]\n]+)\]\{([^}\n]+)\}/g;
    let match;
    while ((match = spanRe.exec(viewportText)) !== null) {
      const from = view.viewport.from + match.index;
      if (literalLines.has(doc.lineAt(from).number)) continue;
      if (inlineCodeRanges.some(([a, b]) => from >= a && from < b)) continue;
      const innerFrom = from + 1;
      const innerTo = innerFrom + match[1].length;
      const attrs = match[2].split(/\s+/).filter(Boolean);
      const fontClass = attrs.find((token) => /^\.font-[\w-]+$/.test(token));
      const sizeClass = attrs.find((token) => /^\.size-\d+$/.test(token));
      const underline = attrs.includes(".underline");
      if (!fontClass && !sizeClass && !underline) continue;
      const active = cursorLines.has(doc.lineAt(from).number);
      if (active) {
        addMark(from, innerFrom, "cm-marker");
        addMark(innerTo, from + match[0].length, "cm-marker");
      } else {
        addReplace(from, innerFrom);
        addReplace(innerTo, from + match[0].length);
      }
      if (fontClass) addMark(innerFrom, innerTo, "cm-" + fontClass.slice(1));
      if (sizeClass) addMark(innerFrom, innerTo, "cm-" + sizeClass.slice(1));
      if (underline) addMark(innerFrom, innerTo, "cm-underline");
    }
  }

  return Decoration.set(ranges, true);
}

function livePreview(imageBase) {
  return ViewPlugin.fromClass(
    class {
      constructor(view) {
        this.decorations = buildDecorations(view, imageBase);
      }

      update(update) {
        if (update.docChanged || update.viewportChanged || update.selectionSet) {
          this.decorations = buildDecorations(update.view, imageBase);
        }
      }
    },
    { decorations: (plugin) => plugin.decorations }
  );
}

const theme = EditorView.theme({
  "&": {
    backgroundColor: "#fffefa",
    color: "#1d2426",
    height: "100%",
  },
  ".cm-scroller": {
    fontFamily: 'Arial, "Helvetica Neue", sans-serif',
    fontSize: "17px",
    lineHeight: "1.7",
    overflow: "auto",
    padding: "0",
  },
  ".cm-content": {
    padding: "24px 28px 64px",
    maxWidth: "52rem",
    margin: "0 auto",
    caretColor: "#a8641f",
  },
  ".cm-line": { padding: "0" },
  "&.cm-focused": { outline: "none" },
  "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": {
    backgroundColor: "#f0dcc0 !important",
  },
  ".cm-cursor, .cm-dropCursor": {
    borderLeftColor: "#a8641f",
    borderLeftWidth: "2px",
  },
  ".cm-gutters": { display: "none" },
  ".cm-panels": { background: "#f4f1ea" },
  ".cm-tooltip": {
    border: "1px solid #dcd6c8",
    background: "#fffdf8",
    fontFamily: "inherit",
  },
});

const markdownExtension = markdown({
  base: markdownLanguage,
  extensions: [GFM],
});

export function mount(parent, options = {}) {
  let imageBase = window.location.href;
  try {
    imageBase = new URL(options.imageBase || window.location.href, window.location.href).href;
  } catch {
    imageBase = window.location.href;
  }
  const preview = new Compartment();
  const onChange = options.onChange || (() => {});
  const initialMode = options.mode === "source" ? "source" : "live";

  const view = new EditorView({
    parent,
    state: EditorState.create({
      doc: options.value || "",
      extensions: [
        history(),
        drawSelection(),
        dropCursor(),
        EditorView.lineWrapping,
        indentOnInput(),
        markdownExtension,
        keymap.of([...defaultKeymap, ...historyKeymap, indentWithTab]),
        preview.of(initialMode === "live" ? livePreview(imageBase) : []),
        theme,
        EditorView.updateListener.of((update) => {
          if (update.docChanged) onChange(update.state.doc.toString());
        }),
      ],
    }),
  });

  const setMode = (mode) => {
    view.dispatch({
      effects: preview.reconfigure(mode === "live" ? livePreview(imageBase) : []),
    });
    parent.closest(".editor-shell")?.classList.toggle("source-mode", mode === "source");
  };

  setMode(initialMode);

  return {
    view,
    getValue: () => view.state.doc.toString(),
    setMode,
    focus: () => view.focus(),
  };
}
