#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PYTHONPATH="$PWD/A:$PWD/helpers" PYTHONDONTWRITEBYTECODE=1
/opt/anaconda3/bin/python3 -B studio.py A serve
