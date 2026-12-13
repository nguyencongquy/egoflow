#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
shasum -a 256 -c lock.txt
py run.py
py audit.py
py transfer.py
py qc.py
py sensitivity.py >sensitivity.log
py verify.py
py compare.py >stats.txt
py paired.py >> stats.txt
py results.py >> stats.txt
py review.py
py build.py
node test.cjs
