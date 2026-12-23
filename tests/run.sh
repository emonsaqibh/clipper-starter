#!/usr/bin/env bash
# All of Clipper's tests. Nothing is sent, posted or paid for.
cd "$(dirname "$0")/.." || exit 1
.venv/bin/python tests/test_clipper.py && .venv/bin/python tests/test_studio.py && .venv/bin/python tests/test_youtube.py && .venv/bin/python tests/test_start.py && .venv/bin/python tests/test_desk.py && .venv/bin/python tests/test_control.py && .venv/bin/python tests/test_dashboard.py && .venv/bin/python tests/test_chat.py && .venv/bin/python tests/test_settings.py && echo "All tests passed."
