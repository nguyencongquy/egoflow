set -e
source env.sh
export PYTHONPATH="$PWD/../V11:$PWD/../V10:$PYTHONPATH"
D=../V11
py "$D/propose11.py"
py "$D/apply11.py"
py -c "exec(open('$D/evaluate11.py').read())" > "$D/results.txt" 2>&1
