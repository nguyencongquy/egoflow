#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p scratch logs results
export TMPDIR="$PWD/scratch" PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/reference:$PWD/audit"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export NODE_PATH="${NODE_PATH:-artifacts/local/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules}"
python="${PYTHON:-/opt/anaconda3/bin/python3}"
case "${1:-kit}" in
  kit)
    "$python" -B audit/dry_run.py
    "$python" -B test/test_effort.py
    "$python" -B audit/effort.py --events pilot/events.blank.jsonl --quality pilot/quality.blank.jsonl --assignments pilot/assignments.csv --parity pilot/parity.json --out results/blank-analysis.json
    node audit/observer_check.cjs
    ;;
  studio)
    src="$PWD/../EgoFlow-CVAT-P0-Recovery/source/"
    mkdir -p scratch/studio
    rsync -a --exclude .git --exclude node_modules --exclude '__pycache__' --exclude '*.sqlite*' "$src" scratch/studio/
    PYTHONPATH="$PWD/scratch/studio" python3 -B audit/studio_fixture.py
    bash audit/browser_run.sh
    node audit/camera_check.mjs "$PWD/scratch/studio/n1_02b/web/js/camera-projection.js" ../EgoFlow-Keyframe-Study-20261213T0246+0700/results/camera-input.json
    ;;
  geometry)
    "$python" -B audit/tasks.py
    "$python" -B audit/preview_geometry.py
    "$python" -B audit/cvat_fixture.py --task T06 --out scratch/cvat-T06.zip
    s="$PWD/../EgoFlow-Sol06-Forward-Interpolation-20261213T045513+0700"
    PYTHONPATH="$PWD/scratch/studio:$s/research:$s/candidate:$s/reference" "$python" -B audit/correction_replay.py
    ;;
  *)
    printf '%s\n' 'Use kit, studio or geometry.' >&2
    exit 2
    ;;
esac
