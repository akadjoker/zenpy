#!/usr/bin/env bash
# Speed gate: instructions retired (user space) per program, a base commit against the working tree, same compiler and options.
#   tools/speed_gate.sh [base-commit [threshold-percent]]     default: origin/main, 1.0
# The base is built once in build-speedgate/, the only folder this script owns (sources from `git archive`, objects, one zen
# binary per commit). build_release is only brought up to date, never cleaned; no other build folder is touched.
# Fails (exit 1) if any program needs more than the threshold more instructions than at the base.
set -u
cd "$(dirname "$0")/.."
ROOT=$PWD
BASE=${1:-origin/main}
TH=${2:-1.0}
SHA=$(git rev-parse --short "$BASE") || exit 2
OWN=$ROOT/build-speedgate
CACHE=$ROOT/build_release/CMakeCache.txt
lim() { systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 "$@"; }
command -v perf >/dev/null || { echo "speed_gate: perf is needed"; exit 2; }
[ -f "$CACHE" ] || { echo "speed_gate: build_release is not configured"; exit 2; }
mkdir -p "$OWN"
BIN=$OWN/zen-$SHA
if [ ! -x "$BIN" ]; then
    rm -rf "$OWN/src" "$OWN/obj"
    mkdir -p "$OWN/src"
    git archive "$BASE" | tar -x -C "$OWN/src" || exit 2
    args=()
    while IFS= read -r line; do
        k=${line%%:*}; v=${line#*=}
        case $k in
            CMAKE_BUILD_TYPE|CMAKE_C_COMPILER|CMAKE_CXX_COMPILER|CMAKE_CXX_FLAGS|CMAKE_C_FLAGS|ZEN_*) args+=("-D$k=$v") ;;
        esac
    done < <(grep -E '^(CMAKE_BUILD_TYPE|CMAKE_C_COMPILER|CMAKE_CXX_COMPILER|CMAKE_CXX_FLAGS|CMAKE_C_FLAGS|ZEN_[A-Z_]+):' "$CACHE")
    args=("${args[@]/-DZEN_BIN_DIR=*/-DZEN_BIN_DIR=$OWN/obj/bin}")
    lim cmake -S "$OWN/src" -B "$OWN/obj" -G Ninja "${args[@]}" >"$OWN/configure.log" 2>&1 || { echo "speed_gate: configure fails (build-speedgate/configure.log)"; exit 2; }
    lim cmake --build "$OWN/obj" -j4 --target zen >"$OWN/build.log" 2>&1 || { echo "speed_gate: the base build fails (build-speedgate/build.log)"; exit 2; }
    cp "$OWN/obj/bin/zen" "$BIN"
fi
lim cmake --build build_release -j4 --target zen >/dev/null 2>&1 || { echo "speed_gate: the build_release build fails"; exit 2; }
exec python3 -I - "$BIN" "$ROOT/build_release/bin/zen" "$ROOT" "$TH" "$SHA" <<'PY'
import os, re, subprocess, sys
base, new, root, th, sha = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5]
progs = ["bench/py/%s.py" % f for f in ("alloc", "calls", "closures", "game_frame", "loops", "objects", "pack_field", "pack_tiles", "strings", "tables")]
progs += ["tests/manual/cross_lang_bench/zen/%s.py" % f for f in ("fib", "for_loop", "for_loop_local", "method_call", "binary_trees")]
progs += ["tests/manual/microbench/%s.py" % f for f in ("call_base", "call_f0", "call_f3", "call_fbig", "call_m_typed", "call_m_dyn", "call_m_void", "typedparam", "selffield", "foreach", "foreach_dict", "forrange", "forrange_empty", "vec_math", "vec_math_class")]
lim = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=4G", "-p", "MemorySwapMax=0", "nice", "-n", "19"]
def inst(b, p):
    best = None
    for _ in range(2):
        r = subprocess.run(lim + ["perf", "stat", "-x,", "-e", "instructions:u", b, os.path.basename(p)], cwd=os.path.dirname(os.path.join(root, p)),
                           capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
        m = re.search(r"^(\d+),,instructions", r.stderr, re.M)
        if m:
            n = int(m.group(1))
            best = n if best is None else min(best, n)
    return best
print("%-52s %15s %15s %8s   base %s" % ("program", "base", "now", "delta%", sha))
bad = []
worst = -1e9
for p in progs:
    a, b = inst(base, p), inst(new, p)
    if not a or not b:
        print("%-52s no data" % p)
        bad.append(p)
        continue
    d = (b - a) * 100.0 / a
    worst = max(worst, d)
    flag = "  <-- SLOWER" if d > th else ""
    if d > th:
        bad.append(p)
    print("%-52s %15d %15d %+7.2f%s" % (p, a, b, d, flag))
print("speed gate: %d programs, worst %+.2f%% (limit %.2f%%) %s" % (len(progs), worst, th, "FAIL" if bad else "ok"))
sys.exit(1 if bad else 0)
PY
