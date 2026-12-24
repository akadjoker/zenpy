#!/bin/bash
# SAME/DIFF of the final versions (NAME.py) between python3 and zen.
# usage: run.sh [zen-binary]   (default: build-release/bin/zen.45e63c1)
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
ZEN=$(realpath "${1:-$ROOT/build-release/bin/zen.45e63c1}")
W="$HERE/.run"
rm -rf "$W"
mkdir -p "$W/py" "$W/zen"
trap 'rm -rf "$W"' EXIT
# copies of the zen modules live only in the zen folder, so python3 never sees them
cp "$ROOT"/libzen/stdlib/*.py "$W/zen/"
ulimit -v 4000000
ulimit -c 0
fail=0
for f in "$HERE"/t[0-9]_*.py; do
    n=$(basename "$f")
    case "$n" in *.first.py) continue ;; esac
    cp "$f" "$W/py/"
    cp "$f" "$W/zen/"
    (cd "$W/py" && PYTHONDONTWRITEBYTECODE=1 timeout 10 python3 "$n" > out.txt 2>&1)
    a=$?
    (cd "$W/zen" && nice -n 19 timeout 10 "$ZEN" "$n" > out.txt 2>&1)
    b=$?
    if [ $a = $b ] && cmp -s "$W/py/out.txt" "$W/zen/out.txt"; then
        echo "SAME $n"
    else
        echo "DIFF $n (python3 $a, zen $b)"
        fail=1
    fi
done
exit $fail
