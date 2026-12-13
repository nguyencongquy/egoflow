#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
pilot=$(awk 'NR==1 {print $2}' live.log)
if [[ -f "$pilot/events.jsonl" ]]; then
 py score_session.py "$pilot"
 if [[ -f "$pilot/scores.csv" ]]; then open "$pilot/scores.csv"; fi
else
 echo 'Chưa có phiên. Bấm Đo phiên và Kết thúc đo trong Studio.'
fi
