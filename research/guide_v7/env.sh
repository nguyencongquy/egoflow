# Source from research/guide_v7, where the benchmark resolves relative inputs.
export PYTHONPATH="$PWD/../../backend:$PWD:$PWD/../..:$PWD/../motion_v2:$PWD/../yaw_qc:$PWD/..:$PWD/../guide_v4:$PWD/../helpers:$PWD/../labels"
export PYTHONDONTWRITEBYTECODE=1
py() { "${PYTHON:-python3}" -B "$@"; }
