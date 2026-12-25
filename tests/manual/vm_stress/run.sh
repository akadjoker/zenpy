#!/bin/bash
# Every program here must print what python3 prints:   tests/manual/vm_stress/run.sh [zen]      (ZEN=path also works)
cd "$(dirname "$0")" || exit 1
zen=${1:-${ZEN:-../../../build-release/bin/zen}}; bad=0; out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
for f in [0-9]*.py; do
  PYTHONHASHSEED=0 timeout 20 python3 -W ignore "$f" >"$out/py" 2>&1; timeout "${SECS:-20}" "$zen" "$f" >"$out/zen" 2>&1; code=$?
  if cmp -s "$out/py" "$out/zen"; then echo "same  $f"; else bad=1; echo "DIFF  $f (exit $code)"; diff "$out/py" "$out/zen" | head -"${LINES_SHOWN:-12}" | cut -c1-300; fi
done
exit $bad
