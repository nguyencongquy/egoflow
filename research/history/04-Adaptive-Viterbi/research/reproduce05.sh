#!/usr/bin/env bash
set -euo pipefail
run="$(cd "$(dirname "$0")/.." && pwd)"
mode="${1:-named}"
python="${PYTHON:-/opt/anaconda3/bin/python3}"
export PYTHONPATH="$run/reference/A:$run/research:$run/candidate"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export TMPDIR="$run/scratch" MPLCONFIGDIR="$run/scratch/matplotlib"
cd "$run"
case "$mode" in
  named|full)
    dst="${2:-$(mktemp -d "$run/scratch/${mode}.XXXXXXXX")}"
    mkdir -p "$dst"
    if [ -e "$dst/predictions.jsonl.gz" ]; then printf 'Use an empty run directory.\n' >&2; exit 2; fi
    "$python" -B research/test05.py
    "$python" -B research/run05.py --mode "$mode" --out "$dst"
    "$python" -B research/evaluate05.py --out "$dst"
    if [ "$mode" = full ]; then
      "$python" -B research/check05.py "$dst" > "$dst/headlines-checked.json"
    fi
    printf '%s\n' "$dst"
    ;;
  baseline)
    dst="${2:-$(mktemp -d "$run/scratch/baseline.XXXXXXXX")}"
    mkdir -p "$dst"
    if [ -e "$dst/adaptive-decisions.jsonl.gz" ]; then printf 'Use an empty run directory.\n' >&2; exit 2; fi
    "$python" -B research/run_adaptive04.py --out "$dst"
    printf '%s\n' "$dst"
    ;;
  check)
    "$python" -B research/check05.py "${2:-$run/results/full}"
    ;;
  *)
    printf 'Use named, full, baseline, or check.\n' >&2
    exit 2
    ;;
esac
