#!/usr/bin/env bash
# Wrapper: keeps dependencies in .venv, then runs bookbuild.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
VENV="$ROOT/.venv"

if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
fi

if [ ! -f "$VENV/.deps" ] || [ "$ROOT/requirements.txt" -nt "$VENV/.deps" ]; then
  "$VENV/bin/pip" install -q --upgrade pip >/dev/null 2>&1 || true
  "$VENV/bin/pip" install -q -r "$ROOT/requirements.txt"
  touch "$VENV/.deps"
fi

exec "$VENV/bin/python" -m bookbuild.cli "$@"
