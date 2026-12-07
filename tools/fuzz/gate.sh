#!/bin/sh
# The gate every zenpy task runs before it asks for a merge: 2000 generated programs through CPython, zenpy, zenpy through
# .zbc and the GC stress binary, and 1000 mutants CPython raises on (or runs) that zenpy has to fail (or run) the same way.
# Prints one line. Needs build_release (clang) and the stress build (build/, binary in bin/zen) up to date; both are rebuilt here.
#   usage: gate.sh [seeds [mutants]]
seeds=${1:-2000}
mutants=${2:-1000}
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
start=$(date +%s)
lim="systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19"
for b in build_release build; do
    $lim timeout 1500 cmake --build "$root/$b" -j4 >/dev/null 2>&1 || { echo "gate: the $b build fails"; exit 2; }
done
keep=${GATE_KEEP:-$root/tests/fuzz/found}
a=$($lim timeout 900 python3 -I "$here/run.py" --count "$seeds" --start "${GATE_START:-100000}" --jobs "${GATE_JOBS:-10}" --stress-every "${GATE_STRESS_EVERY:-4}" --keep "$keep" 2>&1)
sa=$?
m=$($lim timeout 600 python3 -I "$here/mutate.py" --count "$mutants" --seed "${GATE_START:-100000}" --gen 60 --jobs "${GATE_JOBS:-10}" --keep "$keep" 2>&1)
sm=$?
printf '%s\n' "$a" | grep -E '^FOUND' | head -${GATE_SHOW:-20}
printf '%s\n' "$m" | grep -E '^FOUND' | head -${GATE_SHOW:-20}
secs=$(( $(date +%s) - start ))
echo "gate: $(printf '%s\n' "$a" | grep '^seeds') | mutants: $(printf '%s\n' "$m" | grep '^TOTAL' | sed 's/TOTAL //') | ${secs}s"
[ $sa -eq 0 ] && [ $sm -eq 0 ]
