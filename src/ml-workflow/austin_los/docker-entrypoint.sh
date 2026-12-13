#!/bin/sh
set -eu
if [ "$#" -eq 0 ]; then
  exec bash
fi
# Accept both `cli.py ...` and `python cli.py ...` for local convenience.
if [ "$1" = "python" ] || [ "$1" = "python3" ]; then shift; fi
exec uv run --no-project --python "${AUSTIN_PYTHON:-/usr/local/bin/python}" python "$@"
