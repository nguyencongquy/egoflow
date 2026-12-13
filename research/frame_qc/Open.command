#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/..:$PWD/../A:$PWD/../helpers:$PWD/../labels"
/opt/anaconda3/bin/python3 -B serve.py start
