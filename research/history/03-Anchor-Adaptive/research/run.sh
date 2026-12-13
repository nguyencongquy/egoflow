#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
mode="${1:-baseline}"
out="${2:-$(mktemp -d "$root/replay.XXXXXXXX")}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
if [ -e "$out/rollout-A.jsonl" ]; then
  printf 'Choose an empty output directory.\n' >&2
  exit 1
fi
case "$mode" in small|full|baseline) ;; *) printf 'Expected baseline, small or full.\n' >&2; exit 2;; esac
py="${PYTHON:-/opt/anaconda3/bin/python3}"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
set --
if [ "$mode" = small ]; then set -- --small; fi
(
  cd "$root/A"
  export PYTHONPATH=".:$root/research"
  /usr/bin/time -l "$py" -B "$root/research/baseline.py" --out "$out" "$@"
  "$py" -B "$root/research/rollout.py" --out "$out"
  "$py" -B "$root/research/egoprop.py" --out "$out"
  shasum -a 256 "$root/protocol.md" "$out"/edges-*.jsonl.gz > "$out/locked-A.sha"
) > "$out/A.log" 2>&1
if [ "$mode" != baseline ]; then
  (
    cd "$root/B"
    export PYTHONPATH=".:$root/research"
    "$py" -B "$root/research/rollout.py" --experiment --out "$out"
    /usr/bin/time -l "$py" -B "$root/research/review.py" --out "$out" "$@"
    "$py" -B "$root/research/review_selective.py" --out "$out"
    "$py" -B "$root/research/supplement.py" --out "$out"
    PYTHONPATH="$PYTHONPATH:${EGO_DEPS:-$root/.deps}" "$py" -B "$root/research/verify.py" --out "$out"
  ) > "$out/B.log" 2>&1
  (
    cd "$root/A"
    export PYTHONPATH=".:$root/research"
    "$py" -B "$root/research/summarize.py" --out "$out"
    "$py" -B "$root/research/recommendations.py" --out "$out"
    if [ "$mode" = full ]; then
      "$py" -B "$root/research/situations.py" --out "$out"
      "$py" -B "$root/research/detailed_frames.py" --out "$out"
    fi
    "$py" -B "$root/research/demo.py" --out "$out" --html "$out/DEMO_VI.html"
  ) > "$out/report.log" 2>&1
fi
printf '%s\n' "$out"
