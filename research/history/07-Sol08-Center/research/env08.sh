study="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$study"
export PYTHONPATH="$study/reference/A:$study/research:$study/candidate:$study/reference"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export TMPDIR="$study/scratch" MPLCONFIGDIR="$study/scratch/mpl"
PY="${PYTHON:-/opt/anaconda3/bin/python3}"
