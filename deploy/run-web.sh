#!/usr/bin/env bash
# Launch the bookbuild web UI under launchd (or by hand).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${BOOKBUILD_ENV_FILE:-$HOME/.config/bookbuild/web.env}"

if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck source=/dev/null
  . "$ENV_FILE"
  set +a
fi

cd "$ROOT"
exec "$ROOT/bookbuild.sh" web \
  --host "${BOOKBUILD_HOST:-127.0.0.1}" \
  --port "${BOOKBUILD_PORT:-8787}"
