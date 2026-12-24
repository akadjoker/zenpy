#!/usr/bin/env bash
# Runs every program here under python3 (real standard library) and under zen (the modules
# of libzen/stdlib copied beside the script) and prints SAME or DIFF.
#   tests/manual/modapps/run.sh [zen binary]
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../.." && pwd)"
zen="${1:-$root/build-release/bin/zen.45e63c1}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir "$work/py" "$work/zen"
cp "$here"/*.py "$work/py/"
cp "$here"/*.py "$root"/libzen/stdlib/*.py "$work/zen/"
ulimit -v 4000000
failed=0
for f in "$work"/py/*.py; do
    name="$(basename "$f")"
    (cd "$work/py" && nice -n 19 timeout 10 python3 -B "$name" >"$work/expected" 2>&1)
    py=$?
    (cd "$work/zen" && nice -n 19 timeout 10 "$zen" "$name" >"$work/got" 2>&1)
    z=$?
    if [ $py -eq 0 ] && [ $z -eq 0 ] && cmp -s "$work/expected" "$work/got"; then
        echo "SAME $name ($(wc -l <"$work/got") lines)"
    else
        failed=1
        echo "DIFF $name (python3 exit $py, zen exit $z)"
        diff "$work/expected" "$work/got" | head -12
    fi
done
exit $failed
