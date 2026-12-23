#!/usr/bin/env bash
# Open Clipper in this terminal, with its own sign-ins and the models chosen on the Team page.
#   bash scripts/clipper.sh                  open it
#   bash scripts/clipper.sh login notion     sign in to a connector
cd "$(dirname "$0")/.." || exit 1
if [ "${1:-}" = "login" ]; then shift; exec .venv/bin/python scripts/engine.py login "$@"; fi
exec .venv/bin/python scripts/engine.py open "$@"
