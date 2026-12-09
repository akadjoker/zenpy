#!/usr/bin/env bash
# Usage: tests/apps/bugs/check.sh [path/to/zen]
# Each bNN_* (bug) / gNN_* (gap) script prints the same as CPython when fixed.
# Also diffs every tests/apps/NN_*.py app against CPython.
DIR="$(cd "$(dirname "$0")" && pwd)"
ZEN="${1:-$DIR/../../../bin/zen}"
pass=0; open=0
for f in "$DIR"/[bg]*.py; do
    exp=$(timeout 60 python3 "$f" 2>&1)
    got=$(timeout 60 "$ZEN" "$f" 2>&1)
    name=$(basename "$f" .py)
    if [ "$exp" = "$got" ]; then echo "FIXED  $name"; pass=$((pass+1))
    else echo "OPEN   $name"; echo "       py:  $(echo "$exp" | head -1)"; echo "       zen: $(echo "$got" | head -1)"; open=$((open+1)); fi
done
echo "bugs/gaps: $pass fixed, $open open"
echo "--- memory safety (x*): OK = clean zen error; OPEN = sanitizer report, crash or bogus result"
for f in "$DIR"/x*.py; do
    out=$(timeout 120 "$ZEN" "$f" 2>&1); rc=$?
    name=$(basename "$f" .py)
    if echo "$out" | grep -q "AddressSanitizer\|runtime error: \|Segmentation" || [ $rc -gt 128 ] || ! echo "$out" | grep -q "zen runtime error"; then
        echo "OPEN   $name (rc=$rc): $(echo "$out" | grep -m1 -o "AddressSanitizer.*\|runtime error: .*\|^[0-9]*$")"
    else echo "OK     $name"; fi
done
echo "--- apps (diff vs CPython; tuple printing differences count as diffs)"
for f in "$DIR"/../[0-9][0-9]_*.py; do
    name=$(basename "$f" .py)
    if diff <(timeout 600 python3 "$f" 2>&1) <(timeout 1200 "$ZEN" "$f" 2>&1) > /dev/null; then echo "SAME   $name"
    else echo "DIFF   $name"; fi
done
