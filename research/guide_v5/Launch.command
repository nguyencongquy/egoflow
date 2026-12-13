#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
exec /opt/anaconda3/bin/python3 -B launch.py "$@"
