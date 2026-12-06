#!/bin/sh
# Shared POSIX bootstrap; no activation, bash, conda, or fixed working directory.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
if [ -x "$ROOT/.venv/bin/python" ]; then
    exec "$ROOT/.venv/bin/python" "$SCRIPT_DIR/manage.py" "$@"
fi
if [ -n "${REBOT_PYTHON:-}" ]; then
    exec "$REBOT_PYTHON" "$SCRIPT_DIR/manage.py" "$@"
fi
for candidate in python3.13 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 &&
       "$candidate" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 13))' >/dev/null 2>&1; then
        exec "$candidate" "$SCRIPT_DIR/manage.py" "$@"
    fi
done
echo "Python 3.13 is required. Install it from https://www.python.org/downloads/." >&2
echo "Or set REBOT_PYTHON to the full path of your Python 3.13 executable." >&2
exit 1
