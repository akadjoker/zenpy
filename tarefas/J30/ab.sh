#!/usr/bin/env bash
# A/B of zen binaries on bench/py: runs interleaved, best wall time and peak RSS (MB) per binary,
# and the change of every binary against the first. Refuses to measure with a load of 4 or more.
#
#   tarefas/J30/ab.sh base-zen new-zen [more...]      (PROGRAMS="strings alloc" RUNS=5)
export LC_ALL=C
[ $# -ge 2 ] || { echo "usage: $0 base-zen new-zen [more...]" >&2; exit 1; }
BINS=()
for b in "$@"; do BINS+=("$(realpath -- "$b")"); done
cd "$(dirname "$0")/../../bench/py" || exit 1
RUNS=${RUNS:-5}
PROGRAMS=${PROGRAMS:-$(ls ./*.py | sed 's|./||; s|\.py$||')}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

printf '| program |'
for b in "${BINS[@]}"; do printf ' %s s | MB |' "$(basename "$b")"; done
printf ' change vs first |\n'
status=0
for p in $PROGRAMS; do
    read -r load _ < /proc/loadavg
    awk -v l="$load" 'BEGIN { exit !(l >= 4) }' && { echo "load $load: not measuring" >&2; exit 2; }
    best=(); peak=(); out=()
    for ((r = 0; r < RUNS; r++)); do
        for i in "${!BINS[@]}"; do
            start=$EPOCHREALTIME
            /usr/bin/time -f '%M' -o "$TMP/mem" timeout 300 "${BINS[$i]}" "$p.py" > "$TMP/out" 2>&1 || { echo "failed: ${BINS[$i]} $p" >&2; exit 1; }
            end=$EPOCHREALTIME
            t=$(awk -v a="$start" -v b="$end" 'BEGIN { printf "%.3f", b - a }')
            kb=$(tail -1 "$TMP/mem")
            if [ -z "${best[$i]:-}" ] || awk -v a="$t" -v b="${best[$i]}" 'BEGIN { exit !(a < b) }'; then best[$i]=$t; fi
            [ "$kb" -gt "${peak[$i]:-0}" ] && peak[$i]=$kb
            out[$i]=$(cat "$TMP/out")
        done
    done
    printf '| %s |' "$p"
    for i in "${!BINS[@]}"; do
        printf ' %s | %s |' "${best[$i]}" "$(awk -v k="${peak[$i]}" 'BEGIN { printf "%.1f", k / 1024 }')"
        [ "${out[$i]}" = "${out[0]}" ] || { echo "output differs: ${BINS[$i]} $p" >&2; status=1; }
    done
    for i in "${!BINS[@]}"; do
        [ "$i" = 0 ] || printf ' %s' "$(awk -v a="${best[$i]}" -v b="${best[0]}" 'BEGIN { printf "%+.1f%%", (a / b - 1) * 100 }')"
    done
    printf ' |\n'
done
read -r load _ < /proc/loadavg
echo "load at the end $load"
exit $status
