#!/usr/bin/env bash
# Run one Clipper job: bash scripts/run-job.sh <job> [manual]     for example: round, topics
cd "$(dirname "$0")/.." || exit 1
exec .venv/bin/python scripts/run_job.py "$@"
