set -e
source env.sh
export PYTHONPATH="$PWD/../V9_cluster:$PYTHONPATH"
export MPLCONFIGDIR="$PWD/../cache"
D=../V9_cluster
for name in run score eval offline validate; do
 py -c "exec(open('$D/$name.py').read())" > "$D/$name.log" 2>&1
done
py "$D/suggest.py" > "$D/suggest.log"
py -c "exec(open('$D/view.py').read())"
