#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PYTHONPATH="$PWD/../motion_v2:$PWD/../yaw_qc:$PWD/..:$PWD/../A:$PWD/../helpers:$PWD/../labels"
export PYTHONDONTWRITEBYTECODE=1
py=/opt/anaconda3/bin/python3
(cd ../guide_v3/verified && shasum -a 256 -c hashes.txt)
"$py" run.py
"$py" audit.py
"$py" compare.py
"$py" paired.py
"$py" results.py
"$py" verify.py
"$py" build.py
NODE_PATH="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules" node test.cjs
