#!/bin/bash
set -e
source env.sh
D=../Audit_before_V12
for s in audit stages source_check; do
 py -c "exec(open('$D/$s.py').read())" > "$D/$s.log"
done
cd "$D"
py stats.py > stats.txt
py view.py
