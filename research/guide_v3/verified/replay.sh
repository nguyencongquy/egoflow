set -eu
cd "$(dirname "$0")"
export PYTHONPATH="$PWD/../../motion_v2:$PWD/../../yaw_qc:$PWD/../..:$PWD/../../A:$PWD/../../helpers:$PWD/../../labels"
export PYTHONDONTWRITEBYTECODE=1
/opt/anaconda3/bin/python3 run.py
/opt/anaconda3/bin/python3 summary.py > stats.txt
/opt/anaconda3/bin/python3 build.py
