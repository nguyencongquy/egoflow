#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/env08.sh"
run="${1:-smoke}"
out="scratch/${run}-$(date +%s)-$$"
case "$run" in
  smoke)
    "$PY" -B research/test08.py
    "$PY" -B research/audit08.py --smoke --out "$out"
    "$PY" -B research/run08.py pairs --small --out "$out"
    "$PY" -B research/evaluate08.py pairs --out "$out"
    ;;
  audit)
    "$PY" -B research/audit08.py --out "$out"
    ;;
  full)
    for mode in pairs roll intervals; do
      "$PY" -B research/run08.py "$mode" --out "$out"
      shasum -a 256 "$out/$mode-predictions.jsonl.gz" >> "$out/prediction-seals.sha"
      "$PY" -B research/evaluate08.py "$mode" --out "$out"
    done
    ;;
  verify)
    deps="$study/../EgoFlow-Keyframe-Study-20261213T0246+0700/.deps"
    "$PY" -B - "$deps" <<'PY'
import sys
import numpy,scipy
sys.path.append(sys.argv[1])
from verify08 import main
main()
PY
    ;;
  fixture)
    "$PY" -B research/fixture08.py "${2:-inputs/two-anchors-example.json}" "$out.json"
    ;;
  *)
    echo "Choose smoke, audit, full, verify or fixture." >&2
    exit 2
    ;;
esac
