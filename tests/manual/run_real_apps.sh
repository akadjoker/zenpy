#!/usr/bin/env bash
# run_real_apps.sh BUILD_DIR [--small] [--valgrind] [--only a,b,c]
#
# The real apps of tests/manual against CPython: each app runs under python3 and under BUILD_DIR/bin/zen, the outputs
# are compared, and one line per app says ok, DIFF (with the first lines of the difference), CRASH, MEMERR (valgrind)
# or TIMEOUT, and the time. The gamehost games (pong, shooter, reload.sh) are compared with their reference digests,
# with one VM and with one VM per scene.
#
#   --small     the small level of each app (CHESS_LEVEL=small, SQLDB_LEVEL=small, CPU_LEVEL=small, P3D_LEVEL=small, ECO_LEVEL=small,
#               40 softbody frames, 300 physics2d frames, 1500 gamehost frames): for the GC stress build and valgrind
#   --valgrind  zen and the gamehost run under valgrind (memcheck): any error or a "definitely lost" leak is MEMERR
#
# Every run is under a 4 GB memory ceiling (systemd-run --user --scope, MemoryMax=4G, no swap) and a timeout
# (REAL_APPS_TIMEOUT, 120 s). CPython's output is cached per app, level and source (REAL_APPS_CACHE, by default
# ~/.cache/zen_real_apps). Differences that are deliberate, documented divergences from Python are accepted by the
# rules in real_apps_accepted.txt; nothing else is.
#
# GC stress: run it with BUILD_DIR=build-stress and ZEN_GC_STRESS_EVERY=50 in the environment.
set -uo pipefail
export LC_NUMERIC=C # the times are printed with printf %.1f: a decimal comma locale refuses "1.5"

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
BUILD="${1:-}"
[[ -n "$BUILD" ]] || { echo "usage: run_real_apps.sh BUILD_DIR [--small] [--valgrind] [--only a,b]" >&2; exit 2; }
shift
BUILD="$(cd "$BUILD" 2>/dev/null && pwd)" || { echo "run_real_apps.sh: no build dir" >&2; exit 2; }
SMALL=0
VALGRIND=0
ONLY=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --small) SMALL=1 ;;
        --valgrind) VALGRIND=1 ;;
        --only) ONLY="$2"; shift ;;
        *) echo "run_real_apps.sh: unknown option $1" >&2; exit 2 ;;
    esac
    shift
done
ZEN="$BUILD/bin/zen"
GAMEHOST="$BUILD/bin/gamehost"
[[ -x "$ZEN" ]] || { echo "run_real_apps.sh: no $ZEN" >&2; exit 2; }
TIMEOUT="${REAL_APPS_TIMEOUT:-120}"
CACHE="${REAL_APPS_CACHE:-$HOME/.cache/zen_real_apps}"
ACCEPTED="$HERE/real_apps_accepted.txt"
mkdir -p "$CACHE"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

CEIL=(systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0)
"${CEIL[@]}" true 2>/dev/null || CEIL=() # no user systemd: the timeout still holds
VG=()
if [[ "$VALGRIND" == "1" ]]; then
    VG=(valgrind -q --error-exitcode=99 --leak-check=full --errors-for-leak-kinds=definite --trace-children=yes)
fi

echo "zen: $ZEN (built $(date -r "$ZEN" '+%Y-%m-%d %H:%M:%S'))  level: $([[ $SMALL == 1 ]] && echo small || echo normal)$([[ $VALGRIND == 1 ]] && echo ', valgrind')${ZEN_GC_STRESS_EVERY:+, ZEN_GC_STRESS_EVERY=$ZEN_GC_STRESS_EVERY}"

bad=0
wanted() { [[ -z "$ONLY" || ",$ONLY," == *",$1,"* ]]; }
now() { date +%s.%N; }
secs() { printf "%.1f" "$(echo "$2 - $1" | bc)"; }

# compare FILE_PY FILE_ZEN APP: prints nothing when equal after the accepted rules, else the first lines of the diff
compare() {
    python3 -I - "$1" "$2" "$3" "$ACCEPTED" <<'EOF'
import sys, difflib
py, zen, app, accepted = sys.argv[1:5]
a = open(py, encoding="utf-8", errors="replace").read().splitlines()
b = open(zen, encoding="utf-8", errors="replace").read().splitlines()
rules = set()
for line in open(accepted, encoding="utf-8"):
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    parts = [p.strip() for p in line.split("|")]
    if len(parts) >= 3 and parts[0] in (app, "*"):
        rules.add(parts[1])
def tuple_as_list(x, y):
    # x (CPython) and y (zen) are the same text where each tuple of x is a list in y: '(' <-> '[', ')' <-> ']' and
    # the ',)' of a one-item tuple <-> ']', in matching pairs; every other character equal (a repr's own parentheses too)
    i = j = 0
    stack = []  # True: a '(' of x that is a '[' in y
    while i < len(x) and j < len(y):
        cx, cy = x[i], y[j]
        if cx == "(" and cy == "[":
            stack.append(True)
        elif cx == ")" and cy == "]" and stack and stack[-1]:
            stack.pop()
        elif cx == "," and x[i + 1:i + 2] == ")" and cy == "]" and stack and stack[-1]:
            stack.pop()
            i += 1
        elif cx == cy:
            if cx == "(":
                stack.append(False)
            elif cx == ")":
                if not stack or stack[-1]:
                    return False
                stack.pop()
        else:
            return False
        i += 1
        j += 1
    return i == len(x) and j == len(y) and not stack
def accepted_pair(x, y):
    # tuple-as-list: zen has no tuple type; a tuple prints as a list ((1, 2) -> [1, 2], (1,) -> [1])
    if "tuple-as-list" in rules and tuple_as_list(x, y):
        return True
    return False
if a == b:
    sys.exit(0)
if len(a) == len(b) and all(x == y or accepted_pair(x, y) for x, y in zip(a, b)):
    sys.exit(0)
d = list(difflib.unified_diff(a, b, "python3", "zen", n=0, lineterm=""))
print("\n".join(d[2:8]))
sys.exit(1)
EOF
}

# run_app NAME DIR SCRIPT [ENV=V ...]: SCRIPT in DIR (a copy of DIR in a temp folder when NAME is textserver)
run_app() {
    local name="$1" dir="$2" script="$3"
    shift 3
    wanted "$name" || return 0
    local envs=("$@")
    local key
    key=$( (cat "$dir"/*.py; echo "${envs[*]}") | sha256sum | cut -c1-16)
    local pyout="$CACHE/$name-$key.out"
    local rundir="$dir"
    if [[ "$name" == textserver ]]; then
        rundir="$WORK/$name"
        rm -rf "$rundir"
        mkdir -p "$rundir"
        cp "$dir"/*.py "$rundir"/
    fi
    if [[ ! -s "$pyout" ]]; then
        (cd "$rundir" && env "${envs[@]}" timeout 600 python3 "$script" > "$pyout.tmp" 2>&1) && mv "$pyout.tmp" "$pyout" ||
            { echo "  $(printf '%-16s' "$name") python3 failed: see $pyout.tmp"; bad=$((bad + 1)); return; }
        if [[ "$name" == textserver ]]; then rm -rf "$rundir"; mkdir -p "$rundir"; cp "$dir"/*.py "$rundir"/; fi
    fi
    local t0 t1 ret
    t0=$(now)
    (cd "$rundir" && env "${envs[@]}" "${CEIL[@]}" timeout "$TIMEOUT" "${VG[@]}" "$ZEN" "$script" > "$WORK/$name.out" 2> "$WORK/$name.err")
    ret=$?
    t1=$(now)
    local status detail=""
    if [[ $ret -eq 124 ]]; then status=TIMEOUT
    elif [[ $ret -eq 99 && "$VALGRIND" == "1" ]]; then status=MEMERR; detail=$(grep -m4 "==[0-9]*== [A-Z]" "$WORK/$name.err")
    elif [[ $ret -ge 128 ]]; then status=CRASH; detail=$(tail -3 "$WORK/$name.err")
    elif detail=$(compare "$pyout" "$WORK/$name.out" "$name"); then status=ok
    else status=DIFF
    fi
    printf "  %-24s %-8s %6s s\n" "$name" "$status" "$(secs "$t0" "$t1")"
    if [[ "$status" != ok ]]; then
        bad=$((bad + 1))
        [[ -n "$detail" ]] && echo "$detail" | sed 's/^/      /'
        [[ -s "$WORK/$name.err" && "$status" == DIFF ]] && head -3 "$WORK/$name.err" | sed 's/^/      stderr: /'
    fi
}

# the gamehost games against their reference digests (10000 frames; 1500 with --small, from the Release build)
run_game() {
    local name="$1" dir="$2" mode="$3" want="$4"
    shift 4
    wanted "$name" || return 0
    [[ -x "$GAMEHOST" ]] || { printf "  %-16s %-8s (no %s)\n" "$name$mode" MISSING "$GAMEHOST"; bad=$((bad + 1)); return; }
    local t0 t1 ret got status
    t0=$(now)
    (cd "$dir" && "${CEIL[@]}" timeout "$TIMEOUT" "${VG[@]}" "$@" $mode > "$WORK/g.out" 2> "$WORK/g.err")
    ret=$?
    t1=$(now)
    got=$(grep '^digest ' "$WORK/g.out" | cut -d' ' -f2)
    if [[ $ret -eq 124 ]]; then status=TIMEOUT
    elif [[ $ret -eq 99 && "$VALGRIND" == "1" ]]; then status=MEMERR
    elif [[ $ret -ne 0 ]]; then status=CRASH
    elif [[ "$got" == "$want" ]]; then status=ok
    else status=DIFF
    fi
    printf "  %-24s %-8s %6s s\n" "$name${mode:+ $mode}" "$status" "$(secs "$t0" "$t1")"
    if [[ "$status" != ok ]]; then
        bad=$((bad + 1))
        [[ "$status" == DIFF ]] && echo "      digest $got, want $want"
        [[ "$status" != DIFF ]] && grep -m4 "==[0-9]*== [A-Z]\|error\|Error" "$WORK/g.err" | sed 's/^/      /'
    fi
}

M="$HERE"
if [[ "$SMALL" == "1" ]]; then
    run_app chess "$M/chess" chess.py CHESS_LEVEL=small
    run_app sqldb "$M/sqldb" sqldb.py SQLDB_LEVEL=small
else
    run_app chess "$M/chess" chess.py
    run_app sqldb "$M/sqldb" sqldb.py
fi
run_app interp "$M/interp" interp.py
run_app cas "$M/cas" cas.py
run_app codec "$M/codec" codec.py
run_app sheet "$M/sheet" sheet.py
run_app textkit "$M/textkit" textkit.py
run_app logpipe "$M/logpipe" logpipe.py
if [[ "$SMALL" == "1" ]]; then run_app softbody "$M/softbody" softbody.py SOFT_FRAMES=40
else run_app softbody "$M/softbody" softbody.py; fi
if [[ "$SMALL" == "1" ]]; then run_app physics2d "$M/physics2d" physics.py P2D_FRAMES=300
else run_app physics2d "$M/physics2d" physics.py; fi
run_app physics2d-engine "$M/physics2d" engine.py
run_app physics2d-spatial "$M/physics2d" spatial.py
if [[ "$SMALL" == "1" ]]; then run_app physics3d "$M/physics3d" main.py P3D_LEVEL=small
else run_app physics3d "$M/physics3d" main.py; fi
run_app game "$M/game" headless.py
if [[ "$SMALL" == "1" ]]; then run_app cpu "$M/cpu" cpu.py CPU_LEVEL=small
else run_app cpu "$M/cpu" cpu.py; fi
run_app textserver "$M/textserver" server.py
run_app natural-strategy "$M/natural" strategy.py
run_app natural-level-editor "$M/natural" level_editor.py
if [[ "$SMALL" == "1" ]]; then run_app natural-ecosystem "$M/natural" ecosystem.py ECO_LEVEL=small
else run_app natural-ecosystem "$M/natural" ecosystem.py; fi

G="$M/gamehost"
if [[ "$SMALL" == "1" ]]; then
    F=1500 PONG=25d1cc217bbb82c6 SHOOTER=2ed97e123a2e129f RELOAD=16f1e6e07c95fb8d
else
    F=10000 PONG=00f532be206ecd5e SHOOTER=1306f9c1ecab38a4 RELOAD=e9e6614fccb3769d
fi
for mode in "" --vm-per-scene; do
    run_game pong "$G/pong" "$mode" "$PONG" "$GAMEHOST" --frames $F --digest-every 500 --input input.txt . scenes/menu.scene
    run_game shooter "$G/shooter" "$mode" "$SHOOTER" ./run.sh "$GAMEHOST" --frames $F --digest-every 500
    run_game reload "$G/pong" "$mode" "$RELOAD" ./reload.sh "$GAMEHOST" --frames $F --digest-every 500
done

if [[ $bad -gt 0 ]]; then
    echo "$bad not ok"
    exit 1
fi
echo "all ok"
