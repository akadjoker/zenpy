#!/usr/bin/env bash
# zen (release) against CPython and Lua on the programs of bench/py (run by zen and python3) and
# bench/lua (the same programs in Lua): best of 5 wall time and peak memory (maximum resident set,
# the VmHWM of the process, as /usr/bin/time reports it). Each program prints a check value that has
# to be the same in the three. Nothing is measured with a load average of 4 or more.
#
#   bench/run_vs.sh [zen-binary] [program...]
#   PYTHON=python3 LUA=lua RUNS=5
#
# Prints a markdown table (the one kept in bench/vs_python_lua.md). Exit status 1 if a check value
# differs or a program fails, 2 if the machine is too loaded.
export LC_ALL=C
ZEN=""
if [ $# -gt 0 ]; then
    ZEN=$(realpath -- "$1")
    shift
fi
cd "$(dirname "$0")" || exit 1
ZEN=${ZEN:-../build_release/bin/zen}
PYTHON=${PYTHON:-python3}
LUA=${LUA:-lua}
RUNS=${RUNS:-5}
[ -x "$ZEN" ] || { echo "no zen binary at $ZEN" >&2; exit 1; }
[ -x /usr/bin/time ] || { echo "needs /usr/bin/time (GNU time)" >&2; exit 1; }
if [ $# -gt 0 ]; then PROGRAMS="$*"; else PROGRAMS=$(cd py && ls ./*.py | sed 's|./||; s|\.py$||'); fi

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
status=0

check_load() {
    local load
    read -r load _ < /proc/loadavg
    if awk -v l="$load" 'BEGIN { exit !(l >= 4) }'; then
        echo "load average $load: not measuring (needs less than 4)" >&2
        exit 2
    fi
}

# measure <command...>: sets BEST (s), PEAK (MB) and OUT (the output with blanks folded)
measure() {
    BEST=""
    PEAK=0
    OUT=""
    local i start end t kb
    for ((i = 0; i < RUNS; i++)); do
        start=$EPOCHREALTIME
        if ! /usr/bin/time -f '%M' -o "$TMP/mem" timeout 300 "$@" > "$TMP/out" 2> "$TMP/err"; then
            echo "failed: $*" >&2
            tail -5 "$TMP/err" >&2
            BEST="-"
            return 1
        fi
        end=$EPOCHREALTIME
        t=$(awk -v a="$start" -v b="$end" 'BEGIN { printf "%.3f", b - a }')
        kb=$(tail -1 "$TMP/mem")
        if [ -z "$BEST" ] || awk -v a="$t" -v b="$BEST" 'BEGIN { exit !(a < b) }'; then BEST=$t; fi
        [ "$kb" -gt "$PEAK" ] && PEAK=$kb
        OUT=$(tr -s '[:space:]' ' ' < "$TMP/out")
    done
    PEAK=$(awk -v k="$PEAK" 'BEGIN { printf "%.1f", k / 1024 }')
}

ratio() { awk -v a="$1" -v b="$2" 'BEGIN { if (a == "-" || b == "-" || b == 0) print "-"; else printf "%.2f", a / b }'; }

echo "| program | zen s | python s | lua s | zen/python | zen/lua | zen MB | python MB | lua MB | check |"
echo "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"
for p in $PROGRAMS; do
    check_load
    measure "$ZEN" "py/$p.py" || status=1
    zt=$BEST; zm=$PEAK; zo=$OUT
    measure "$PYTHON" -B "py/$p.py" || status=1
    pt=$BEST; pm=$PEAK; po=$OUT
    measure "$LUA" "lua/$p.lua" || status=1
    lt=$BEST; lm=$PEAK; lo=$OUT
    if [ "$zo" = "$po" ] && [ "$po" = "$lo" ]; then
        ok="same"
    else
        ok="DIFFER"
        status=1
        printf '%s\n  zen:    %s\n  python: %s\n  lua:    %s\n' "$p" "$zo" "$po" "$lo" >&2
    fi
    echo "| $p | $zt | $pt | $lt | $(ratio "$zt" "$pt") | $(ratio "$zt" "$lt") | $zm | $pm | $lm | $ok |"
done
read -r load _ < /proc/loadavg
echo
echo "Best of $RUNS wall time; load average at the end $load. $("$LUA" -v 2>&1 | head -1 | cut -d' ' -f1,2), $("$PYTHON" --version)."
exit $status
