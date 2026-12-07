#!/usr/bin/env bash
# Speed gate: instructions retired (user space) per program with build_release, against numbers recorded on the base.
#   tools/speed_gate.sh --record               record HEAD's numbers (on the base, e.g. main, before the change)
#   tools/speed_gate.sh [base [threshold%]]    compare the working tree against base's numbers (default origin/main, 1.0)
# Numbers live in build_release/speed_gate/insn-<sha>.txt. Only build_release is built (never cleaned); no other
# build folder is used or created. To gate a branch: git checkout main && tools/speed_gate.sh --record, then
# git checkout <branch> && tools/speed_gate.sh main.
# Fails (exit 1) if any program needs more than the threshold more instructions than at the base.
set -u
cd "$(dirname "$0")/.."
ROOT=$PWD
lim() { systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 "$@"; }
command -v perf >/dev/null || { echo "speed_gate: perf is needed"; exit 2; }
[ -f build_release/CMakeCache.txt ] || { echo "speed_gate: build_release is not configured"; exit 2; }
DIR=$ROOT/build_release/speed_gate
mkdir -p "$DIR"
if [ "${1:-}" = "--record" ]; then
    MODE=record
    SHA=$(git rev-parse --short HEAD) || exit 2
    git diff --quiet HEAD -- src include CMakeLists.txt 2>/dev/null || echo "speed_gate: warning, the working tree differs from HEAD $SHA"
    TH=0
else
    MODE=compare
    SHA=$(git rev-parse --short "${1:-origin/main}") || exit 2
    TH=${2:-1.0}
    [ -f "$DIR/insn-$SHA.txt" ] || { echo "speed_gate: no numbers for $SHA; run: git checkout $SHA && tools/speed_gate.sh --record"; exit 2; }
fi
lim cmake --build build_release -j4 --target zen >/dev/null 2>&1 || { echo "speed_gate: the build_release build fails"; exit 2; }
exec python3 -I - "$MODE" "$DIR/insn-$SHA.txt" "$ROOT/build_release/bin/zen" "$ROOT" "$TH" "$SHA" <<'PY'
import os, re, subprocess, sys
mode, store, zen, root, th, sha = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5]), sys.argv[6]
progs = ["bench/py/%s.py" % f for f in ("alloc", "calls", "closures", "game_frame", "loops", "objects", "pack_field", "pack_tiles", "strings", "tables")]
progs += ["tests/manual/cross_lang_bench/zen/%s.py" % f for f in ("fib", "for_loop", "for_loop_local", "method_call", "binary_trees")]
progs += ["tests/manual/microbench/%s.py" % f for f in ("call_base", "call_f0", "call_f3", "call_fbig", "call_m_typed", "call_m_dyn", "call_m_void", "typedparam", "selffield", "foreach", "foreach_dict", "forrange", "forrange_empty", "vec_math", "vec_math_class")]
lim = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=4G", "-p", "MemorySwapMax=0", "nice", "-n", "19"]
def inst(p):
    best = None
    for _ in range(2):
        r = subprocess.run(lim + ["perf", "stat", "-x,", "-e", "instructions:u", zen, os.path.basename(p)], cwd=os.path.dirname(os.path.join(root, p)),
                           capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
        m = re.search(r"^(\d+),,instructions", r.stderr, re.M)
        if m:
            n = int(m.group(1))
            best = n if best is None else min(best, n)
    return best
if mode == "record":
    bad = 0
    with open(store, "w") as f:
        for p in progs:
            n = inst(p)
            if not n:
                print("%-52s no data" % p)
                bad += 1
                continue
            f.write("%s %d\n" % (p, n))
            print("%-52s %15d" % (p, n))
    print("speed gate: recorded %d programs for %s in %s" % (len(progs) - bad, sha, store))
    sys.exit(1 if bad else 0)
base = {}
for line in open(store):
    k, v = line.split()
    base[k] = int(v)
print("%-52s %15s %15s %8s   base %s" % ("program", "base", "now", "delta%", sha))
bad = []
worst = -1e9
for p in progs:
    a, b = base.get(p), inst(p)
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
