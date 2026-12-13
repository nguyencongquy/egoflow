set -e
source env.sh
export PYTHONPATH="$PWD/../V11:$PWD/../V10:$PYTHONPATH"
export OPENBLAS_NUM_THREADS=1 MPLCONFIGDIR="$PWD/../cache"
D=../V11
for name in make11 labels select11; do
 py -c "from pathlib import Path; __file__=str(Path('$D/$name.py').resolve()); exec(open(__file__).read())" > "$D/$name.log" 2>&1
done
