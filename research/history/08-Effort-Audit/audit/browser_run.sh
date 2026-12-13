#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export TMPDIR="$PWD/scratch" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/scratch/studio"
export NODE_PATH="${NODE_PATH:-artifacts/local/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules}"
rm -f scratch/browser-target.json
python3 -B audit/studio_fixture.py --serve > logs/browser-server.log 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
for i in {1..100}; do
  if test -s scratch/browser-target.json; then break; fi
  if ! kill -0 "$pid" 2>/dev/null; then cat logs/browser-server.log; exit 1; fi
  sleep .1
done
node audit/browser.cjs > logs/browser.log 2>&1
node audit/camera_edges.cjs > logs/camera-edges.log 2>&1
