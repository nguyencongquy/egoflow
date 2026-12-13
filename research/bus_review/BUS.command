#!/bin/bash
cd "$(dirname "$0")"
export PYTHONPATH="$PWD/..:$PWD/../A:$PWD/../helpers" PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/../cache"
/opt/anaconda3/bin/python3 -B build.py serve
