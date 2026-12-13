#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/../yaw_qc:$PWD/..:$PWD/../A:$PWD/../helpers:$PWD/../labels" MPLCONFIGDIR="$PWD/../cache"
for script in bench.py checks.py causal.py stress.py sequential.py seq_check.py render.py; do /opt/anaconda3/bin/python3 -B "$script"; done
NODE_PATH="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules" node test.cjs
