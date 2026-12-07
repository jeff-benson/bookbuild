/* bookbuild web UI interactions */
(function () {
  "use strict";

  // Confirm destructive forms.
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var message = form.getAttribute("data-confirm") || "Are you sure?";
      if (!window.confirm(message)) event.preventDefault();
    });
  });

  // Filter long font multi-selects.
  document.querySelectorAll("input[data-filter]").forEach(function (input) {
    var select = document.getElementById(input.getAttribute("data-filter"));
    if (!select) return;
    input.addEventListener("input", function () {
      var query = input.value.trim().toLowerCase();
      Array.prototype.forEach.call(select.options, function (option) {
        var match = !query || option.value.toLowerCase().indexOf(query) !== -1;
        option.style.display = match ? "" : "none";
      });
    });
  });

  // Copy Markdown snippets.
  document.querySelectorAll("[data-copy]").forEach(function (button) {
    button.addEventListener("click", function () {
      var value = button.getAttribute("data-copy");
      var done = function () {
        var old = button.textContent;
        button.textContent = "Copied";
        setTimeout(function () { button.textContent = old; }, 1400);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(value).then(done, function () {});
      }
    });
  });

  // Auto-dismiss flashes.
  document.querySelectorAll(".flash").forEach(function (flash) {
    setTimeout(function () {
      flash.style.transition = "opacity .4s";
      flash.style.opacity = "0";
      setTimeout(function () { flash.remove(); }, 450);
    }, 7000);
  });

  // Build log polling.
  var panel = document.getElementById("build-panel");
  if (panel) {
    var jobId = panel.getAttribute("data-job-id");
    var state = panel.getAttribute("data-job-state");
    var log = document.getElementById("job-log");
    var offset = parseInt(panel.getAttribute("data-log-count"), 10) || 0;
    var badge = panel.querySelector(".state");
    var finished = false;

    var paint = function (job) {
      if (job.log && job.log.length) {
        log.textContent += (log.textContent ? "\n" : "") + job.log.join("\n");
        offset = job.offset;
        log.scrollTop = log.scrollHeight;
      }
      if (badge) {
        badge.textContent = job.state;
        badge.className = "state state-" + job.state;
      }
    };

    var poll = function () {
      fetch("/api/jobs/" + jobId + "?offset=" + offset)
        .then(function (response) { return response.ok ? response.json() : null; })
        .then(function (job) {
          if (!job) return;
          paint(job);
          if (!job.active && !finished) {
            finished = true;
            setTimeout(function () { window.location.reload(); }, 900);
            return;
          }
          setTimeout(poll, 1200);
        })
        .catch(function () { setTimeout(poll, 2500); });
    };

    if (state === "queued" || state === "running") poll();
  }

  // --------------------------------------------------------------- editor
  // The live-preview editor edits the Markdown source directly. The hidden
  // textarea is the form value (and the fallback when the bundle is missing).
  var textarea = document.getElementById("editor-text");
  var editorHost = document.getElementById("markdown-editor");
  var shell = document.getElementById("editor-shell");
  var counter = document.getElementById("char-count");
  var editor = null;

  function updateCount() {
    if (counter && textarea) {
      counter.textContent = textarea.value.length.toLocaleString() + " chars";
    }
  }

  if (editorHost && textarea && window.BookbuildEditor) {
    var storedMode = "live";
    try {
      var stored = window.localStorage.getItem("bookbuild-editor-mode");
      if (stored === "source" || stored === "live") storedMode = stored;
    } catch (error) {}

    editor = window.BookbuildEditor.mount(editorHost, {
      value: textarea.value,
      imageBase: shell ? shell.getAttribute("data-image-base") : undefined,
      mode: storedMode,
      onChange: function (value) {
        textarea.value = value;
        updateCount();
      }
    });
    textarea.hidden = true;
    if (shell) shell.classList.add("enhanced");

    var modeButtons = document.querySelectorAll("[data-editor-mode]");
    var applyMode = function (mode) {
      editor.setMode(mode);
      modeButtons.forEach(function (button) {
        var active = button.getAttribute("data-editor-mode") === mode;
        button.classList.toggle("is-active", active);
        button.setAttribute("aria-pressed", active ? "true" : "false");
      });
      try {
        window.localStorage.setItem("bookbuild-editor-mode", mode);
      } catch (error) {}
    };
    modeButtons.forEach(function (button) {
      button.setAttribute("aria-pressed", button.classList.contains("is-active") ? "true" : "false");
      button.addEventListener("click", function () {
        applyMode(button.getAttribute("data-editor-mode"));
        editor.focus();
      });
    });
    applyMode(storedMode);
    window.__bookbuildEditor = editor;

    var editorForm = document.getElementById("editor-form");
    if (editorForm) {
      editorForm.addEventListener("submit", function () {
        textarea.value = editor.getValue();
      });
    }
  }

  updateCount();

  function currentText() {
    if (editor) return editor.getValue();
    return textarea ? textarea.value : "";
  }

  // Rendered preview (pandoc) for the current file, including unsaved edits.
  var previewButton = document.getElementById("preview-btn");
  if (previewButton && textarea) {
    var wrap = document.getElementById("preview-wrap");
    var frame = document.getElementById("preview-frame");
    var close = document.getElementById("preview-close");

    previewButton.addEventListener("click", function () {
      previewButton.disabled = true;
      previewButton.textContent = "Rendering…";
      fetch(previewButton.getAttribute("data-url"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: currentText() })
      })
        .then(function (response) {
          return response.text().then(function (body) {
            if (!response.ok) throw new Error(body);
            return body;
          });
        })
        .then(function (html) {
          wrap.hidden = false;
          frame.srcdoc = html;
          wrap.scrollIntoView({ behavior: "smooth", block: "start" });
        })
        .catch(function (error) {
          window.alert("Preview failed:\n" + error.message);
        })
        .then(function () {
          previewButton.disabled = false;
          previewButton.textContent = "Rendered";
        });
    });

    if (close) {
      close.addEventListener("click", function () {
        wrap.hidden = true;
        frame.srcdoc = "";
      });
    }
  }

  // Cmd/Ctrl-S saves.
  document.addEventListener("keydown", function (event) {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      var form = document.getElementById("editor-form");
      if (form) {
        if (editor) textarea.value = editor.getValue();
        if (form.requestSubmit) form.requestSubmit();
        else form.submit();
      }
    }
  });

  // Fallback textarea: count characters and make Tab indent. The CodeMirror
  // editor handles both itself when it is mounted.
  if (textarea && !editor) {
    textarea.addEventListener("input", updateCount);
    textarea.addEventListener("keydown", function (event) {
      if (event.key === "Tab" && !event.metaKey && !event.ctrlKey && !event.altKey) {
        event.preventDefault();
        var start = textarea.selectionStart;
        var end = textarea.selectionEnd;
        textarea.value = textarea.value.slice(0, start) + "  " + textarea.value.slice(end);
        textarea.selectionStart = textarea.selectionEnd = start + 2;
      }
    });
  }

  // ------------------------------------------------------------- theme
  var themeToggle = document.getElementById("theme-toggle");

  function applyTheme(theme, persist) {
    document.documentElement.setAttribute("data-theme", theme);
    if (themeToggle) {
      var next = theme === "dark" ? "light" : "dark";
      themeToggle.setAttribute("aria-label", "Switch to " + next + " mode");
      themeToggle.setAttribute("title", "Switch to " + next + " mode");
    }
    if (persist) {
      try { localStorage.setItem("bookbuild-theme", theme); } catch (error) {}
    }
  }

  if (themeToggle) {
    applyTheme(
      document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light",
      false
    );
    themeToggle.addEventListener("click", function () {
      var current = document.documentElement.getAttribute("data-theme");
      applyTheme(current === "dark" ? "light" : "dark", true);
    });
  }

  // ------------------------------------------------- formatting toolbar
  // Every command edits the Markdown source. Nothing is stored as rich text.
  var formatBar = document.getElementById("format-bar");

  function docValue() {
    if (editor) return editor.getValue();
    return textarea ? textarea.value : "";
  }

  function docSelection() {
    if (editor) {
      var range = editor.view.state.selection.main;
      return { start: range.from, end: range.to };
    }
    if (!textarea) return { start: 0, end: 0 };
    return { start: textarea.selectionStart, end: textarea.selectionEnd };
  }

  // Replace the document while preserving a selection. For CodeMirror we
  // dispatch only the changed middle so undo history stays granular.
  function applyDoc(value, start, end) {
    if (end == null) end = start;
    start = Math.max(0, Math.min(start, value.length));
    end = Math.max(start, Math.min(end, value.length));

    if (editor) {
      var view = editor.view;
      var old = view.state.doc.toString();
      var prefix = 0;
      var shared = Math.min(old.length, value.length);
      while (prefix < shared && old.charAt(prefix) === value.charAt(prefix)) prefix += 1;
      var suffix = 0;
      while (
        suffix < shared - prefix &&
        old.charAt(old.length - 1 - suffix) === value.charAt(value.length - 1 - suffix)
      ) {
        suffix += 1;
      }
      view.dispatch({
        changes: {
          from: prefix,
          to: old.length - suffix,
          insert: value.slice(prefix, value.length - suffix)
        },
        selection: { anchor: start, head: end },
        scrollIntoView: true
      });
      view.focus();
    } else if (textarea) {
      textarea.value = value;
      textarea.focus();
      textarea.selectionStart = start;
      textarea.selectionEnd = end;
      updateCount();
    }
  }

  function lineBlock() {
    var value = docValue();
    var selection = docSelection();
    var start = selection.start;
    var end = selection.end;
    if (end > start && value.charAt(end - 1) === "\n") end -= 1;
    var lineStart = start === 0 ? 0 : value.lastIndexOf("\n", start - 1) + 1;
    var nextBreak = value.indexOf("\n", end);
    var lineEnd = nextBreak === -1 ? value.length : nextBreak;
    return { value: value, start: lineStart, end: lineEnd };
  }

  function applyBlock(block, text) {
    applyDoc(
      block.value.slice(0, block.start) + text + block.value.slice(block.end),
      block.start,
      block.start + text.length
    );
  }

  function toggleInline(open, close) {
    var value = docValue();
    var selection = docSelection();
    var start = selection.start;
    var end = selection.end;
    var selected = value.slice(start, end);

    if (start === end) {
      applyDoc(
        value.slice(0, start) + open + close + value.slice(end),
        start + open.length,
        start + open.length
      );
      return;
    }
    if (
      selected.length >= open.length + close.length &&
      selected.slice(0, open.length) === open &&
      selected.slice(selected.length - close.length) === close
    ) {
      var inner = selected.slice(open.length, selected.length - close.length);
      applyDoc(value.slice(0, start) + inner + value.slice(end), start, start + inner.length);
      return;
    }
    if (
      value.slice(start - open.length, start) === open &&
      value.slice(end, end + close.length) === close
    ) {
      var unwrapped = value.slice(0, start - open.length) + selected + value.slice(end + close.length);
      applyDoc(unwrapped, start - open.length, end - open.length);
      return;
    }
    applyDoc(
      value.slice(0, start) + open + selected + close + value.slice(end),
      start + open.length,
      end + open.length
    );
  }

  function toggleUnderline() {
    var value = docValue();
    var selection = docSelection();
    var start = selection.start;
    var end = selection.end;
    var selected = value.slice(start, end);
    var suffix = "]{.underline}";

    if (start === end) {
      var placeholder = "text";
      applyDoc(
        value.slice(0, start) + "[" + placeholder + suffix + value.slice(end),
        start + 1,
        start + 1 + placeholder.length
      );
      return;
    }
    if (value.charAt(start - 1) === "[" && value.slice(end, end + suffix.length) === suffix) {
      applyDoc(value.slice(0, start - 1) + selected + value.slice(end + suffix.length), start - 1, end - 1);
      return;
    }
    var span = /^\[([\s\S]*)\]\{\.underline\}$/.exec(selected);
    if (span) {
      applyDoc(value.slice(0, start) + span[1] + value.slice(end), start, start + span[1].length);
      return;
    }
    applyDoc(
      value.slice(0, start) + "[" + selected + suffix + value.slice(end),
      start + 1,
      end + 1
    );
  }

  function stripFontClasses(attrs) {
    return attrs
      .split(/\s+/)
      .filter(function (token) { return token && !/^\.font-/.test(token); })
      .join(" ");
  }

  function addFontClass(attrs, className) {
    var rest = stripFontClasses(attrs);
    if (!className) return rest;
    return (rest ? rest + " " : "") + "." + className;
  }

  function enclosingSpan(value, start, end) {
    var lineStart = start === 0 ? 0 : value.lastIndexOf("\n", start - 1) + 1;
    var open = -1;
    for (var i = lineStart; i < start; i += 1) {
      if (value.charAt(i) === "[") open = i;
    }
    if (open === -1 || value.charAt(open - 1) === "!") return null;
    var closeBracket = value.indexOf("]", end);
    if (closeBracket === -1 || value.charAt(closeBracket + 1) !== "{") return null;
    var closeBrace = value.indexOf("}", closeBracket + 2);
    if (closeBrace === -1) return null;
    return {
      open: open,
      innerStart: open + 1,
      innerEnd: closeBracket,
      attrsStart: closeBracket + 2,
      attrsEnd: closeBrace,
      end: closeBrace + 1
    };
  }

  function applyFontSpan(className) {
    var value = docValue();
    var selection = docSelection();
    var start = selection.start;
    var end = selection.end;
    var selected = value.slice(start, end);

    // The selection is exactly one span: [text]{attrs}
    var whole = /^\[([\s\S]*)\]\{([^}]*)\}$/.exec(selected);
    if (whole) {
      var attrs = addFontClass(whole[2], className);
      var replacement = attrs ? "[" + whole[1] + "]{" + attrs + "}" : whole[1];
      applyDoc(
        value.slice(0, start) + replacement + value.slice(end),
        start,
        start + replacement.length
      );
      return;
    }

    // The selection sits inside an existing [text]{attrs} span.
    var span = enclosingSpan(value, start, end);
    if (span) {
      var nextAttrs = addFontClass(value.slice(span.attrsStart, span.attrsEnd), className);
      var inner = value.slice(span.innerStart, span.innerEnd);
      var nextText = nextAttrs ? "[" + inner + "]{" + nextAttrs + "}" : inner;
      var offset = nextAttrs ? 1 : 0;
      applyDoc(
        value.slice(0, span.open) + nextText + value.slice(span.end),
        span.open + offset + (start - span.innerStart),
        span.open + offset + (end - span.innerStart)
      );
      return;
    }

    if (start === end) {
      if (!className) return;
      var placeholder = "text";
      applyDoc(
        value.slice(0, start) + "[" + placeholder + "]{." + className + "}" + value.slice(end),
        start + 1,
        start + 1 + placeholder.length
      );
      return;
    }

    if (!className) return;
    applyDoc(
      value.slice(0, start) + "[" + selected + "]{." + className + "}" + value.slice(end),
      start + 1,
      end + 1
    );
  }

  function stripSizeClasses(attrs) {
    return attrs
      .split(/\s+/)
      .filter(function (token) { return token && !/^\.size-\d+$/.test(token); })
      .join(" ");
  }

  function setSizeClass(attrs, step) {
    var rest = stripSizeClasses(attrs);
    if (!step || step === 100) return rest;
    return (rest ? rest + " " : "") + ".size-" + step;
  }

  function currentSize(attrs) {
    var match = /(?:^|\s)\.size-(\d+)(?:\s|$)/.exec(attrs);
    return match ? parseInt(match[1], 10) : 100;
  }

  function sizeSteps() {
    var tools = document.getElementById("size-tools");
    var raw = tools ? tools.getAttribute("data-sizes") || "" : "";
    var steps = raw
      .split(",")
      .map(function (value) { return parseInt(value, 10); })
      .filter(function (value) { return value > 0; });
    return steps.length ? steps : [80, 90, 100, 110, 120, 140, 160, 200];
  }

  // The span containing the selection: either the whole [text]{attrs} form or
  // a selection that sits inside it.
  function spanForSelection(value, start, end) {
    var whole = /^\[([\s\S]*)\]\{([^}]*)\}$/.exec(value.slice(start, end));
    if (whole) {
      return {
        open: start,
        innerStart: start + 1,
        innerEnd: start + 1 + whole[1].length,
        attrs: whole[2],
        end: end
      };
    }
    var span = enclosingSpan(value, start, end);
    if (!span) return null;
    return {
      open: span.open,
      innerStart: span.innerStart,
      innerEnd: span.innerEnd,
      attrs: value.slice(span.attrsStart, span.attrsEnd),
      end: span.end
    };
  }

  function writeSpan(value, target, attrs) {
    var inner = value.slice(target.innerStart, target.innerEnd);
    var replacement = attrs ? "[" + inner + "]{" + attrs + "}" : inner;
    var updated = value.slice(0, target.open) + replacement + value.slice(target.end);
    var innerStart = target.open + (attrs ? 1 : 0);
    applyDoc(updated, innerStart, innerStart + inner.length);
  }

  function setSelectionSize(step) {
    var value = docValue();
    var selection = docSelection();
    var target = spanForSelection(value, selection.start, selection.end);

    if (target) {
      writeSpan(value, target, setSizeClass(target.attrs, step));
      return;
    }
    if (!step || step === 100) return;

    var selected = value.slice(selection.start, selection.end);
    if (selection.start === selection.end) selected = "text";
    var insert = "[" + selected + "]{.size-" + step + "}";
    var updated =
      value.slice(0, selection.start) + insert + value.slice(selection.end);
    var innerStart = selection.start + 1;
    applyDoc(updated, innerStart, innerStart + selected.length);
  }

  function stepSelectionSize(direction) {
    var value = docValue();
    var selection = docSelection();
    var target = spanForSelection(value, selection.start, selection.end);
    var current = target ? currentSize(target.attrs) : 100;
    var steps = sizeSteps();
    var index = 0;
    var best = Infinity;
    for (var i = 0; i < steps.length; i += 1) {
      var distance = Math.abs(steps[i] - current);
      if (distance < best) {
        best = distance;
        index = i;
      }
    }
    var next = steps[index + direction];
    if (next == null) return;
    setSelectionSize(next);
  }

  function headingLevel(line) {
    var match = /^(#{1,6})\s+/.exec(line);
    return match ? match[1].length : 0;
  }

  function setHeading(level) {
    var block = lineBlock();
    var lines = block.value.slice(block.start, block.end).split("\n");
    var allSame = lines.every(function (line) {
      return !line.trim() || headingLevel(line) === level;
    });
    var out = lines.map(function (line) {
      if (!line.trim()) return line;
      var stripped = line.replace(/^(#{1,6})\s+/, "");
      return level && !allSame ? new Array(level + 1).join("#") + " " + stripped : stripped;
    }).join("\n");
    applyBlock(block, out);
  }

  function toggleQuote() {
    var block = lineBlock();
    var lines = block.value.slice(block.start, block.end).split("\n");
    var all = lines.every(function (line) {
      return !line.trim() || /^>\s?/.test(line);
    });
    var out = lines.map(function (line) {
      if (!line.trim()) return line;
      return all ? line.replace(/^>\s?/, "") : "> " + line;
    }).join("\n");
    applyBlock(block, out);
  }

  function isBullet(line) {
    return /^\s*[-*+]\s+/.test(line) && !/^\s*[-*+]\s+\[[ xX]\]/.test(line);
  }

  function toggleBullets() {
    var block = lineBlock();
    var lines = block.value.slice(block.start, block.end).split("\n");
    var all = lines.every(function (line) { return !line.trim() || isBullet(line); });
    var out = lines.map(function (line) {
      if (!line.trim()) return line;
      if (all) return line.replace(/^(\s*)[-*+]\s+/, "$1");
      return "- " + line;
    }).join("\n");
    applyBlock(block, out);
  }

  function toggleNumbers() {
    var block = lineBlock();
    var lines = block.value.slice(block.start, block.end).split("\n");
    var all = lines.every(function (line) {
      return !line.trim() || /^\s*\d+\.\s+/.test(line);
    });
    var n = 0;
    var out = lines.map(function (line) {
      if (!line.trim()) return line;
      if (all) return line.replace(/^(\s*)\d+\.\s+/, "$1");
      n += 1;
      return n + ". " + line;
    }).join("\n");
    applyBlock(block, out);
  }

  function toggleTasks() {
    var block = lineBlock();
    var lines = block.value.slice(block.start, block.end).split("\n");
    var all = lines.every(function (line) {
      return !line.trim() || /^\s*[-*+]\s+\[[ xX]\]\s+/.test(line);
    });
    var out = lines.map(function (line) {
      if (!line.trim()) return line;
      if (all) return line.replace(/^(\s*)[-*+]\s+\[[ xX]\]\s+/, "$1");
      return "- [ ] " + line.replace(/^\s*[-*+]\s+/, "");
    }).join("\n");
    applyBlock(block, out);
  }

  function changeIndent(direction) {
    var block = lineBlock();
    var lines = block.value.slice(block.start, block.end).split("\n");
    var out = lines.map(function (line) {
      if (!line.trim()) return line;
      if (direction > 0) return "  " + line;
      return line.replace(/^(\t| {1,2})/, "");
    }).join("\n");
    applyBlock(block, out);
  }

  function insertLink() {
    var value = docValue();
    var selection = docSelection();
    var selected = value.slice(selection.start, selection.end);
    var text = selected || "link text";
    var url = "https://";
    var insert = "[" + text + "](" + url + ")";
    var urlStart = selection.start + text.length + 3;
    applyDoc(
      value.slice(0, selection.start) + insert + value.slice(selection.end),
      urlStart,
      urlStart + url.length
    );
  }

  function insertImage() {
    var value = docValue();
    var selection = docSelection();
    var selected = value.slice(selection.start, selection.end);
    var alt = selected || "caption";
    var path = "assets/";
    var insert = "![" + alt + "](" + path + ")";
    var pathStart = selection.start + alt.length + 4;
    applyDoc(
      value.slice(0, selection.start) + insert + value.slice(selection.end),
      pathStart,
      pathStart + path.length
    );
  }

  function insertRule() {
    var value = docValue();
    var selection = docSelection();
    var before = value.slice(0, selection.start);
    var after = value.slice(selection.end);
    var lead = before && !/\n\n$/.test(before) ? (/\n$/.test(before) ? "\n" : "\n\n") : "";
    var tail = after && !/^\n\n/.test(after) ? (/^\n/.test(after) ? "\n" : "\n\n") : "";
    var insert = lead + "---" + tail;
    var at = selection.start + insert.length;
    applyDoc(before + insert + after, at, at);
  }

  function linesWithOffsets(value) {
    var lines = [];
    var pos = 0;
    for (;;) {
      var nextBreak = value.indexOf("\n", pos);
      var stop = nextBreak === -1 ? value.length : nextBreak;
      lines.push({ start: pos, end: stop, text: value.slice(pos, stop) });
      if (nextBreak === -1) break;
      pos = nextBreak + 1;
    }
    return lines;
  }

  function lineIndexAt(lines, pos) {
    for (var i = 0; i < lines.length; i += 1) {
      if (pos >= lines[i].start && pos <= lines[i].end) return i;
    }
    return lines.length - 1;
  }

  function alignBlockAt(lines, index) {
    var open = null;
    for (var i = 0; i <= index && i < lines.length; i += 1) {
      var match = /^:::\s*(center|right|left)\s*$/.exec(lines[i].text);
      if (match) {
        open = { index: i, kind: match[1] };
        continue;
      }
      if (open && /^:::\s*$/.test(lines[i].text)) open = null;
    }
    if (!open) {
      var self = /^:::\s*(center|right|left)\s*$/.exec(lines[index].text);
      if (!self) return null;
      open = { index: index, kind: self[1] };
    }
    for (var j = open.index + 1; j < lines.length; j += 1) {
      if (/^:::\s*$/.test(lines[j].text)) {
        return { open: open.index, close: j, kind: open.kind };
      }
    }
    return null;
  }

  function isParagraphLine(text) {
    return (
      text.trim() !== "" &&
      !/^\s*(#{1,6}\s|>|:::|[-*+]\s|\d+\.\s|\||```|~~~|---)/.test(text)
    );
  }

  function setAlignment(kind) {
    var block = lineBlock();
    var value = block.value;
    var lines = linesWithOffsets(value);
    var startIndex = lineIndexAt(lines, block.start);
    var endIndex = lineIndexAt(lines, block.end);

    // A paragraph in Markdown may be hard-wrapped across several source lines.
    // Selecting one line should align the whole paragraph.
    if (isParagraphLine(lines[startIndex].text)) {
      while (startIndex > 0 && isParagraphLine(lines[startIndex - 1].text)) startIndex -= 1;
      while (endIndex + 1 < lines.length && isParagraphLine(lines[endIndex + 1].text)) {
        endIndex += 1;
      }
      block.start = lines[startIndex].start;
      block.end = lines[endIndex].end;
    }

    var found = alignBlockAt(lines, startIndex);

    if (found) {
      var openLine = lines[found.open];
      var closeLine = lines[found.close];
      var inner = value.slice(openLine.end + 1, closeLine.start).replace(/\n$/, "");
      var replacement =
        kind === "left" || found.kind === kind
          ? inner
          : "::: " + kind + "\n" + inner + "\n:::";
      var regionStart = openLine.start;
      var regionEnd = closeLine.end;
      var updated = value.slice(0, regionStart) + replacement + value.slice(regionEnd);
      applyDoc(updated, regionStart, regionStart + replacement.length);
      return;
    }

    if (kind === "left") return;

    var text = value.slice(block.start, block.end);
    var prefix = block.start > 0 && !/\n\n$/.test(value.slice(0, block.start)) ? "\n" : "";
    var open = "::: " + kind + "\n";
    var insert = prefix + open + text + "\n:::\n";
    var selectionStart = block.start + prefix.length + open.length;
    applyDoc(
      value.slice(0, block.start) + insert + value.slice(block.end),
      selectionStart,
      selectionStart + text.length
    );
  }

  function editorScaleStep(delta) {
    editorScale = Math.min(1.6, Math.max(0.8, editorScale + delta));
    applyEditorScale();
    try { localStorage.setItem("bookbuild-editor-scale", String(editorScale)); } catch (error) {}
  }

  function runFormatCommand(command) {
    switch (command) {
      case "bold": toggleInline("**", "**"); break;
      case "italic": toggleInline("*", "*"); break;
      case "underline": toggleUnderline(); break;
      case "strike": toggleInline("~~", "~~"); break;
      case "code": toggleInline("`", "`"); break;
      case "h1": setHeading(1); break;
      case "h2": setHeading(2); break;
      case "h3": setHeading(3); break;
      case "paragraph": setHeading(0); break;
      case "quote": toggleQuote(); break;
      case "ul": toggleBullets(); break;
      case "ol": toggleNumbers(); break;
      case "task": toggleTasks(); break;
      case "link": insertLink(); break;
      case "image": insertImage(); break;
      case "hr": insertRule(); break;
      case "align-left": setAlignment("left"); break;
      case "align-center": setAlignment("center"); break;
      case "align-right": setAlignment("right"); break;
      case "indent": changeIndent(1); break;
      case "outdent": changeIndent(-1); break;
      case "size-smaller": stepSelectionSize(-1); break;
      case "size-larger": stepSelectionSize(1); break;
    }
  }

  // Keep the editor selection when a toolbar button is pressed.
  if (formatBar) {
    formatBar.addEventListener("mousedown", function (event) {
      if (event.target.closest("button")) event.preventDefault();
    });
    formatBar.addEventListener("click", function (event) {
      var button = event.target.closest("button[data-cmd]");
      if (!button) return;
      runFormatCommand(button.getAttribute("data-cmd"));
    });
  }

  // Apply a font family to the selection: [words]{.font-georgia}
  var fontSelect = document.getElementById("font-select");
  if (fontSelect) {
    fontSelect.addEventListener("change", function () {
      var choice = fontSelect.value;
      fontSelect.value = "";
      if (!choice) return;
      applyFontSpan(choice === "__clear" ? "" : choice);
    });
  }

  // Set an absolute size for the selection: [words]{.size-120}
  var sizeSelect = document.getElementById("size-select");
  if (sizeSelect) {
    sizeSelect.addEventListener("change", function () {
      var choice = sizeSelect.value;
      sizeSelect.value = "";
      if (!choice) return;
      if (choice === "__clear") {
        setSelectionSize(null);
        return;
      }
      var match = /^size-(\d+)$/.exec(choice);
      if (match) setSelectionSize(parseInt(match[1], 10));
    });
  }

  // Editor zoom lives in the file bar, separate from content size.
  var viewBar = document.getElementById("view-size");
  if (viewBar) {
    viewBar.addEventListener("click", function (event) {
      var button = event.target.closest("button[data-view]");
      if (!button) return;
      var direction = button.getAttribute("data-view") === "larger" ? 0.08 : -0.08;
      editorScaleStep(direction);
    });
  }

  // Editor text size, remembered across visits.
  var editorScale = 1;
  try {
    var savedScale = parseFloat(localStorage.getItem("bookbuild-editor-scale"));
    if (savedScale >= 0.8 && savedScale <= 1.6) editorScale = savedScale;
  } catch (error) {}

  function applyEditorScale() {
    document.documentElement.style.setProperty("--editor-scale", editorScale.toFixed(2));
  }
  applyEditorScale();

  // Formatting shortcuts. Only when focus is inside the editor.
  document.addEventListener("keydown", function (event) {
    if (!(event.metaKey || event.ctrlKey)) return;
    var key = event.key.toLowerCase();
    var command = null;
    if (event.shiftKey && key === "x") command = "strike";
    else if (key === "b") command = "bold";
    else if (key === "i") command = "italic";
    else if (key === "k") command = "link";
    if (!command) return;
    var active = document.activeElement;
    if (!shell || !active || !shell.contains(active)) return;
    event.preventDefault();
    runFormatCommand(command);
  });
})();
