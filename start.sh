#!/usr/bin/env sh
# Job Hunt - local job board (macOS / Linux). Keep this terminal open while you use the site.
set -e
cd "$(dirname "$0")"
PORT="${PORT:-8000}"
PY=""
for c in python3.13 python3.12 python3.11 python3; do    # newest 3.11+ first; plain python3 may be older
  if command -v "$c" >/dev/null && "$c" -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || { echo "Python 3.11 or newer is needed: https://www.python.org/downloads/"; exit 1; }
[ -x .venv/bin/python ] || { echo "Setting up for the first time with $PY, this takes a minute..."; "$PY" -m venv .venv; }
# Install when requirements.txt is new or changed since the last successful install (also after an update).
if ! cmp -s requirements.txt .venv/installed-requirements.txt; then
  .venv/bin/python -m pip install -q -r requirements.txt
  cp requirements.txt .venv/installed-requirements.txt
fi
[ -n "$JOBHUNT_NO_BROWSER" ] || ( sleep 3; (open "http://127.0.0.1:$PORT" || xdg-open "http://127.0.0.1:$PORT") >/dev/null 2>&1 || true ) &
exec .venv/bin/python -m uvicorn jobhunt.app:create_app --factory --app-dir src --host 127.0.0.1 --port "$PORT"
