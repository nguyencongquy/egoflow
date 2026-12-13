#!/bin/bash
# From guide_v7, on a disposable copy including V10 and upstream work.
set -e
source env.sh
export PYTHONPATH="$PWD/../V10:$PWD/../V9_cluster:$PYTHONPATH"
export MPLCONFIGDIR="$PWD/../cache"
export OPENBLAS_NUM_THREADS=1
D=../V10
for name in make labels select10 expand policy10 apply10 bench causes check view; do
  py -c "from pathlib import Path; __file__=str(Path('$D/$name.py').resolve()); exec(open(__file__).read())" > "$D/$name.log" 2>&1
done
(cd "$D" && shasum -a 256 -c freeze.txt && shasum -a 256 -c frozen_policy.txt)
