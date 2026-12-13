#!/usr/bin/env bash
set -euo pipefail
run="$(cd "$(dirname "$0")/.." && pwd)"
cd "$run"
mkdir -p "$run/scratch"
py="${PYTHON:-/opt/anaconda3/bin/python3}"
mode="${1:-smoke}"
export PYTHONPATH="$run/reference/A:$run/research:$run/candidate:$run/reference"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export TMPDIR="$run/scratch" MPLCONFIGDIR="$run/scratch/matplotlib"
case "$mode" in
  smoke|baseline|full)
    dst="${2:-$run/scratch/${mode}-$(date +%s)-$$}"
    "$py" -B research/test06.py
    "$py" -B research/run06.py --mode "$mode" --out "$dst"
    "$py" -B research/evaluate06.py "$dst"
    printf '%s\n' "$dst"
    ;;
  replay)
    fixture="${2:-$run/TWO_ANCHOR_FIXTURE.json}"
    dst="${3:-$run/scratch/replay-$(date +%s)-$$.json}"
    "$py" -B research/replay06.py "$fixture" "$dst"
    printf '%s\n' "$dst"
    ;;
  check)
    study="$run/../EgoFlow-Keyframe-Study-20261213T0246+0700"
    # Preload the primary numeric runtime, then expose only the optional checker dependency.
    "$py" -B - "$study/.deps" <<'PY'
import sys
from pathlib import Path
import numpy
import scipy
sys.path.append(sys.argv[1])
from check06 import checked, headline
from io_data import ROOT
print(headline(ROOT/"results/full"))
print(checked(ROOT/"results/repeat",ROOT/"results/full"))
PY
    ;;
  *)
    printf 'Use smoke, baseline, full, replay, or check.\n' >&2
    exit 2
    ;;
esac
