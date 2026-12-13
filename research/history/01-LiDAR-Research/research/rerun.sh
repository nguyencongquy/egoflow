#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$(mktemp -d "$root/replay.XXXXXXXX")}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
if [ -e "$out/A-predictions.jsonl" ]; then
  printf 'Output exists. Choose a fresh directory.\n' >&2
  exit 1
fi
python="${PYTHON:-/opt/anaconda3/bin/python3}"
modules="${EGOFLOW_MODULES:-all}"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1
export EGOFLOW_MINI="${EGOFLOW_MINI:-$(cd "$root/../.." && pwd)/work/nuscenes-mini}"

(
  cd "$root/A"
  export PYTHONPATH=".:$root/research"
  /usr/bin/time -l "$python" -B "$root/research/run.py" A --out "$out"
  "$python" -B "$root/research/score.py" A --out "$out"
  shasum -a 256 "$root/protocol.md" "$out/manifest.json" "$out/A-frames.csv.gz" > "$out/locked-A.sha"
  "$python" -B "$root/research/hermite_reference.py" --out "$out"
  "$python" -B "$root/research/score.py" Hermite --out "$out"
) > "$out/run-A.log" 2>&1
(
  cd "$root/B"
  export PYTHONPATH=".:$root/research"
  /usr/bin/time -l "$python" -B "$root/research/run.py" B --out "$out"
  "$python" -B "$root/research/verify.py" --out "$out"
  if [ "$modules" != none ]; then
    /usr/bin/time -l "$python" -B "$root/research/run.py" B --out "$out" --modules "$modules"
  fi
  if [ "$modules" = all ]; then
    "$python" -B "$root/research/timing.py" --out "$out"
  fi
  EGOFLOW_TEST_MANIFEST="$out/manifest.json" "$python" -B -m unittest discover -s "$root/research" -p 'test_research.py' -v
  "$python" -B -m unittest discover -s tests -v
  node --test tests/*.mjs
) > "$out/run-B.log" 2>&1
if [ "$modules" != none ]; then
  (
    cd "$root/A"
    export PYTHONPATH=".:$root/research"
    "$python" -B "$root/research/score.py" B --out "$out"
    "$python" -B "$root/research/summarize.py" --out "$out"
    if [ "$modules" = all ] || [[ ",$modules," == *,track,* ]]; then
      "$python" -B "$root/research/plots.py" --out "$out"
    fi
  ) > "$out/score-B.log" 2>&1
fi
printf '%s\n' "$out"
