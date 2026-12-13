#!/bin/bash
# Run from guide_v7 on a disposable copy.
set -e
bash ../V11/run.sh
bash ../V11/check.sh
source env.sh
export PYTHONPATH="$PWD/../V11:$PWD/../V10:$PYTHONPATH"
D=../V11
py "$D/additive.py"
py -c "exec(open('$D/verify.py').read())" > "$D/verify.log"
py "$D/finalize.py" > "$D/final.log"
py -c "exec(open('$D/view.py').read())"
(cd "$D" && shasum -a 256 -c freeze.txt && shasum -a 256 -c frozen_policy.txt && shasum -a 256 -c additive.sha256)
