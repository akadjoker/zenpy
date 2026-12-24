#!/bin/bash
# Programs written as plain Python 3, before any of them ran in zen: SAME/DIFF of the output and exit code of each against python3.
# usage: run.sh [zen-binary] [-v]   (default: build-release/bin/zen; -v shows the first lines that differ)
HERE=$(cd "$(dirname "$0")" && pwd)
ZEN=$(realpath "${1:-$HERE/../../../build-release/bin/zen}")
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
ulimit -v 4000000
ulimit -c 0
export PYTHONDONTWRITEBYTECODE=1
same=0
total=0
for f in "$HERE"/n[0-9]*.py; do
    n=$(basename "$f")
    total=$((total + 1))
    mkdir -p "$W/py" "$W/zen"
    cp "$f" "$W/py/"
    cp "$f" "$W/zen/"
    (cd "$W/py" && timeout 20 python3 "$n" > ../py.txt 2> ../py.err; echo "exit $?" >> ../py.txt)
    (cd "$W/zen" && timeout 20 "$ZEN" "$n" > ../zen.txt 2> ../zen.err; echo "exit $?" >> ../zen.txt)
    if cmp -s "$W/py.txt" "$W/zen.txt"; then
        echo "SAME $n"
        same=$((same + 1))
    else
        echo "DIFF $n"
        if [ "$2" = -v ]; then
            head -12 "$W/zen.err"
            diff "$W/py.txt" "$W/zen.txt" | head -12
        fi
    fi
done
echo "$same of $total the same"
[ "$same" = "$total" ]
