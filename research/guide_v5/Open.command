#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
./Launch.command >live.log 2>live.err &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for i in {1..100}; do
  if grep -q '^http://' live.log; then break; fi
  sleep .2
done
py start.py
open "$PWD/START.html"
wait "$pid"
