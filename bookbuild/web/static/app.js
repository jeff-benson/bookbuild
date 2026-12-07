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
})();
