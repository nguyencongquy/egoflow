#!/usr/bin/env bash
set -euo pipefail
study="$(cd "$(dirname "$0")/.." && pwd)"
cd "$study"
export PYTHONPATH="$study/reference/A:$study/research:$study/candidate:$study/reference"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export TMPDIR="$study/scratch" MPLCONFIGDIR="$study/scratch/matplotlib"
py="${PYTHON:-/opt/anaconda3/bin/python3}"
task="${1:-smoke}"
out="${2:-$study/scratch/${task}-$(date +%s)-$$}"
case "$task" in
 smoke)
  "$py" -B research/verify07.py
  "$py" -B research/run07.py pairs --small --out "$out"
  "$py" -B research/evaluate07.py pairs --out "$out"
  ;;
 pairs|roll|intervals)
  test ! -e "$out/$task-predictions.jsonl.gz"
  "$py" -B research/run07.py "$task" --out "$out"
  "$py" -B research/evaluate07.py "$task" --out "$out"
  ;;
 check)
  deps="$study/../EgoFlow-Keyframe-Study-20261213T0246+0700/.deps"
  "$py" -B - "$deps" <<'PY'
import sys
import numpy
import scipy
sys.path.append(sys.argv[1])
from verify07 import independent
independent()
PY
  ;;
 *)
  printf 'Use smoke, pairs, roll, intervals, or check.\n' >&2
  exit 2
esac
