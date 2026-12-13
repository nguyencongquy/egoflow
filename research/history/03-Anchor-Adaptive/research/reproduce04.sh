#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
mode="${1:-smoke}"
out="${2:-$(mktemp -d "$root/sol04-replay.XXXXXXXX")}"
py="${PYTHON:-/opt/anaconda3/bin/python3}"
study="$root/../EgoFlow-Keyframe-Study-20261213T0246+0700"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export EGO_DEPS="${EGO_DEPS:-$study/.deps}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
mkdir "$out/results"
cd "$root"
case "$mode" in
  smoke)
    bash research/run.sh small "$out/baseline"
    limit=1
    ;;
  full)
    bash research/run.sh full "$out/baseline"
    limit=20
    ;;
  *)
    printf 'Expected smoke or full.\n' >&2
    exit 2
    ;;
esac
export PYTHONPATH="$root/A:$root/B:$root/research"
"$py" -B research/verify04.py --tests-only
"$py" -B research/run_adaptive04.py --limit "$limit" --out "$out/results"
if [ "$mode" = smoke ]; then
  "$py" -B research/anchor04.py --limit 1 --out "$out/results"
  "$py" -B research/policy04.py --stage review --smoke --out "$out/results"
else
  "$py" -B research/anchor04.py --out "$out/results"
  for stage in rank jump review; do
    "$py" -B research/policy04.py --stage "$stage" --base "$out/baseline" --out "$out/results"
  done
  "$py" -B research/verify04.py --base "$out/baseline" --out "$out/results"
fi
printf 'Results: %s\n' "$out"
