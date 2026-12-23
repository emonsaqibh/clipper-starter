#!/usr/bin/env bash
# Gets a fresh clone ready: Python packages, your own settings file, and Clipper paused. Safe to run again.
#   bash setup.sh
set -u
cd "$(dirname "$0")" || exit 1
[ "$(uname)" = Darwin ] || { echo "Clipper needs a Mac: it keeps its keys in the macOS Keychain."; exit 1; }

new=0; [ -f clipper.env ] || new=1
if [ ! -x .venv/bin/python ]; then
  py=""
  for p in python3.13 python3.12 python3.11 python3; do
    if command -v "$p" >/dev/null && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then py="$p"; break; fi
  done
  [ -n "$py" ] || { echo "Python 3.11 or newer is missing. Install it with: brew install python@3.12"; exit 1; }
  "$py" -m venv .venv || exit 1
fi
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt || { echo "The Python packages could not be installed."; exit 1; }

if [ "$new" = 1 ]; then
  cp clipper.env.example clipper.env && chmod 600 clipper.env || exit 1
  touch PAUSED
  echo "Made clipper.env, your own settings. Clipper is paused and in dry run."
else
  echo "clipper.env is already there, so it was left as it is."
fi

command -v ffmpeg >/dev/null || echo "Still missing: ffmpeg (brew install ffmpeg)"
[ -d "/Applications/Google Chrome.app" ] || [ -d "/Applications/Chromium.app" ] || echo "Still missing: Google Chrome (brew install --cask google-chrome)"
command -v claude >/dev/null || echo "Still missing: Claude Code (https://claude.com/claude-code)"
[ -d "/Applications/Blender.app" ] || [ -d "$HOME/Applications/Blender.app" ] || echo "Optional: Blender, only for the style Faceless 3D (brew install --cask blender)"
echo "Ready. Next: bash tests/run.sh, then docs/SETUP.md"
