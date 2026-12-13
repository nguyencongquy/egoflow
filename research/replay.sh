#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
base=$PWD
dest=$(mktemp -d ../Sol-LiDAR-replay-XXXXXX)
echo "$dest"
cp -R helpers *.py *.tpl *.cjs *.command observer.html "$dest/"
cd "$dest"
mkdir cache manifests results
cp "$base"/manifests/{roll*,pairs*,protocol.txt,freeze.sha} manifests/
export PYTHONPATH="$PWD/A:$PWD/helpers" PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/cache" OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 TMPDIR="$PWD/cache"
p=/opt/anaconda3/bin/python3
trap '"$p" -B integrity.py after' EXIT
"$p" -B integrity.py before
"$p" -B mine.py
shasum -a256 -c manifests/freeze.sha
"$p" -B bench.py results >results/timing.log
PYTHONPATH="$PWD/B:$PWD/helpers" "$p" -B bench.py check
"$p" -B summarize.py
"$p" -B studio.py A
PYTHONPATH="$PWD/B:$PWD/helpers" "$p" -B studio.py B
"$p" -B verify.py |tee results/verification.txt
"$p" -B manual.py results/standardA.json scene-0916 lab >results/example.jsonl
"$p" -B extra.py
"$p" -B view.py
NODE_PATH="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules" node smoke.cjs >cache/browser.log
cmp results/paired.csv "$base/results/paired.csv"
