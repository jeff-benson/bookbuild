# Web UI

`bookbuild` can run as a small local web service: a library of books, a Markdown
editor, structured settings, a cover editor, build jobs, preflight results, and
download links. It is designed to live on a home Mac and stay up under launchd.

```
┌────────────────────────────────────────────────────────────┐
│  bookbuild          Library                  [New book]    │
├────────────────────────────────────────────────────────────┤
│  Your books                    ┌──────────┐  ┌──────────┐  │
│  1 book · 1 ready · …          │ cover    │  │ cover    │  │
│                                │          │  │          │  │
│                                └──────────┘  └──────────┘  │
└────────────────────────────────────────────────────────────┘
```

## Run it

```bash
cd ~/Documents/git/bookbuild
./bookbuild.sh web            # http://127.0.0.1:8787
```

or

```bash
make web
```

Options:

```bash
./bookbuild.sh web --host 0.0.0.0 --port 8787 --data ~/bookbuild
```

Environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `BOOKBUILD_HOST` | `127.0.0.1` | Bind address. `0.0.0.0` for the LAN. |
| `BOOKBUILD_PORT` | `8787` | Port. |
| `BOOKBUILD_DATA` | `~/bookbuild` | Where books, build output, and jobs live. |
| `BOOKBUILD_PASSWORD` | empty | Enables HTTP basic auth (user `bookbuild`). |
| `BOOKBUILD_ENV_FILE` | `~/.config/bookbuild/web.env` | Env file used by the launchd wrapper. |

Books created in the UI are separate from the read-only `examples/` in the repo.
“Start from the example” copies one into the data directory.

The moon/sun button in the top bar switches between light and dark themes. The
choice is remembered per browser and defaults to the operating system setting.

## What the UI does

- **Library** — every book, its cover, page count, spine, and preflight status.
- **Overview** — build button, live build log, preflight table, generated files,
  inline PDF proof, ZIP download.
- **Content** — chapter list, a live-preview Markdown editor, rename, create,
  delete, and a rendered preview of unsaved text. Preview is the default and is
  editable: headings, emphasis, code, links and images render in place, while
  the Markdown source stays exactly as typed. The Markdown button shows the raw
  source. A formatting toolbar covers bold, italic, underline, strikethrough,
  headings, quotes, lists, links, images, rules, alignment, indentation and
  editor text size; buttons insert Markdown rather than storing rich text. The
  Font menu starts with safe fonts, then book roles, pinned favourites, and
  every installed family; choosing one applies it to a word or selection.
  **A− / A+** and the Size menu change the selected text’s size. The separate
  **View A− / A+** in the file bar changes only the editor zoom. Tab indents;
  Cmd/Ctrl-B/I/K format; Cmd/Ctrl-S saves.
- **Settings** — identity, trim, paper, pagination, typography, description,
  keywords, categories, and prices. Body, heading and mono fonts are dropdowns
  built from the fonts installed on the machine; an optional filterable
  multi-select pins favourites to the top of the Content editor’s font menu.
  Raw `book.yaml` editing is one click away.
- **Cover** — kicker, tagline, back copy, author bio, colors, pattern, spine text,
  optional front image upload, and links to the cover PDF and guides proof.
- **Images** — upload PNG/JPG/GIF/SVG/WebP, copy the Markdown snippet, delete.

Builds run in a single background worker: a queue, one book at a time. The page
polls the job and reloads when it finishes. If the service restarts mid-build,
the job is lost; press Build again.

## Put it on the Mac mini

### 1. Decide the data directory

The default is `~/bookbuild`. To use an external disk:

```bash
mkdir -p /Volumes/Books/bookbuild
```

and set `BOOKBUILD_DATA` in the env file below.

### 2. Configure it

```bash
mkdir -p ~/.config/bookbuild
cp deploy/web.env.example ~/.config/bookbuild/web.env
chmod 600 ~/.config/bookbuild/web.env
$EDITOR ~/.config/bookbuild/web.env
```

Set a long password if the Mac is reachable from other devices:

```
BOOKBUILD_HOST=0.0.0.0
BOOKBUILD_PORT=8787
BOOKBUILD_PASSWORD=something-long
BOOKBUILD_DATA=/Users/jeff/bookbuild
```

### 3. Install the LaunchAgent

```bash
./deploy/install-launchd.sh
```

That writes `~/Library/LaunchAgents/com.bookbuild.web.plist`, starts the service,
and keeps it alive. It runs on login and restarts after a crash.

```bash
launchctl print gui/$(id -u)/com.bookbuild.web   # status
launchctl kickstart -k gui/$(id -u)/com.bookbuild.web
launchctl bootout gui/$(id -u)/com.bookbuild.web # stop
tail -f ~/Library/Logs/bookbuild-web.log
```

### 4. Keep the Mac awake

A sleeping Mac serves nothing. For a headless mini:

```bash
sudo pmset -a sleep 0 disksleep 0 displaysleep 10
```

If you would rather not change the power policy permanently:

```bash
caffeinate -s
```

### 5. Reach it from your laptop

- Same network: `http://mac-mini.local:8787` (Bonjour) or the LAN IP.
- macOS will ask whether to allow incoming connections for Python; allow it, or
  add the port in System Settings → Network → Firewall.
- Do **not** port-forward this to the internet. For remote access use Tailscale,
  WireGuard, or an authenticated reverse proxy with HTTPS.

## No AI

The web app and the build pipeline contain no AI model and call no AI service.
Content is never sent anywhere for generation or rewriting. See the README's
"No AI in the pipeline" section.

## Security and trust model

This is a single-user authoring tool, not a multi-tenant service.

- HTTP basic auth is optional and, without TLS, is only as private as your LAN.
  Use it only on a trusted network, or put Tailscale/HTTPS in front.
- The server binds to localhost by default. Changing that is an explicit choice.
- Mutating requests check the `Origin` header; responses set `nosniff` and
  `SAMEORIGIN`.
- The data directory is created with mode `0700`. Uploaded images are limited to
  30 MB and validated by extension; content files are limited to 4 MB.
- Book content is rendered by pandoc, and previews run in a sandboxed iframe
  without scripts. Your own Markdown can still contain raw HTML by design.

## Data and backups

Everything that matters is plain files:

```
~/bookbuild/
├── books/<slug>/
│   ├── book.yaml
│   ├── content/*.md
│   ├── assets/
│   └── build/            generated, safe to delete
├── .cache/               thumbnails and zips
├── .jobs/                job logs
└── .secret               session key
```

Back up `books/`. Time Machine is enough. Generated files can always be rebuilt.

## Workflow

1. New book → choose a profile (or start from the example).
2. Content → edit chapters, add images.
3. Settings → confirm trim, paper, typography, description.
4. Cover → write the back copy and pick colors; upload art if you have it.
5. Build all files → wait for preflight.
6. Fix anything marked FAIL. Warnings are advisory.
7. Download the ZIP, open `checklist.md`, upload to KDP.
8. After any text change, build again: the cover spine depends on page count.

## Troubleshooting

**Port already in use**

```bash
lsof -nP -iTCP:8787 -sTCP:LISTEN
```

**LaunchAgent does not start**

```bash
launchctl print gui/$(id -u)/com.bookbuild.web
tail -50 ~/Library/Logs/bookbuild-web.err.log
```

Under launchd the `PATH` matters. The plist includes Homebrew paths so pandoc is
found; if your pandoc lives elsewhere, edit the plist.

**“pandoc was not found”**

Install it (`brew install pandoc`) and confirm `which pandoc` works in a login
shell, then reinstall the LaunchAgent.

**Build fails at cover or PDF stage**

Run the same book from the CLI to see the full traceback:

```bash
./bookbuild.sh build ~/bookbuild/books/<slug>
```

**Forgot the password**

Edit `~/.config/bookbuild/web.env`, then `launchctl kickstart -k …`.

## Limitations

- One build at a time; a queue rather than parallel workers.
- No accounts, comments, or simultaneous editing. Two browsers editing the same
  file will overwrite each other on save.
- Build jobs do not survive a restart (build output does).
- No version history inside the app; use git or Time Machine for the data dir.
- The server is designed for a trusted network. Treat exposure accordingly.
