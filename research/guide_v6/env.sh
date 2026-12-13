export PYTHONPATH="$PWD:$PWD/studio:$PWD/../motion_v2:$PWD/../yaw_qc:$PWD/..:$PWD/../guide_v4:$PWD/../helpers:$PWD/../labels"
export PYTHONDONTWRITEBYTECODE=1
export NODE_PATH="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"
function py { /opt/anaconda3/bin/python3 -B "$@"; }
