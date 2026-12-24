#!/usr/bin/env bash
# run_tests.sh — Run all Zen VM tests with optional stress GC mode.
#
# Usage:
#   ./run_tests.sh              # normal run
#   ./run_tests.sh --stress-gc  # rebuild with stress GC, then run
#   ./run_tests.sh --switch-dispatch  # rebuild with the switch dispatch (MSVC path), then run
#   ./run_tests.sh --bytecode   # also run each script through --dump + .zbc and compare output
#   ./run_tests.sh --filter 11  # run only tests matching "11"
#   ./run_tests.sh --verbose    # show output of failing tests
#   ./run_tests.sh --skip-missing  # a C++ test binary that is not built is skipped, not a failure
#   ./run_tests.sh --without=net,http  # the build left these modules out: skip the scripts that import them
#
# Binaries: build-release/bin by default (tools/build.sh); ZEN_BIN=dir picks another folder (CI builds into bin), and
# each variable below still names one binary. --stress-gc and --switch-dispatch rebuild into build/, whose binaries go
# to the root bin/, and test those. A binary older than the newest file in libzen (zen: also cli) stops the run
# before any test: rebuild first. A C++ test binary that is missing is a failure unless --skip-missing.
#
# Environment overrides:
#   ZEN=path/to/zen.exe         # interpreter binary to exercise
#   EMBED=path/to/test_embedding
#   ZEN_RUNNER=node             # launcher prefix, e.g. node for the wasm build

set -uo pipefail
shopt -s nullglob 2>/dev/null || true

ROOT="$(cd "$(dirname "$0")" && pwd)"
BUILD="$ROOT/build"
ZEN_RUNNER="${ZEN_RUNNER:-}"


STRESS_GC=0
SWITCH_DISPATCH=0
SKIP_MISSING=0
WITHOUT=""
BYTECODE=0
FILTER=""
VERBOSE=0

for arg in "$@"; do
    case "$arg" in
        --stress-gc) STRESS_GC=1 ;;
        --switch-dispatch) SWITCH_DISPATCH=1 ;;
        --bytecode) BYTECODE=1 ;;
        --verbose|-v) VERBOSE=1 ;;
        --skip-missing) SKIP_MISSING=1 ;;
        --without=*) WITHOUT="${arg#--without=}" ;;
        --filter=*) FILTER="${arg#--filter=}" ;;
        --filter) shift_next=1 ;;
        *)
            if [[ "${shift_next:-0}" == "1" ]]; then
                FILTER="$arg"
                shift_next=0
            fi
            ;;
    esac
done

# --- Where the binaries are ---
if [[ "$STRESS_GC" == "1" || "$SWITCH_DISPATCH" == "1" ]]; then
    BINDIR="$ROOT/bin" # the rebuild below writes there
else
    BINDIR="${ZEN_BIN:-$ROOT/build-release/bin}"
fi
EXT="" # what the platform adds to a program's name
if [[ -f "$BINDIR/zen.js" && -n "$ZEN_RUNNER" ]]; then EXT=".js"
elif [[ -f "$BINDIR/zen.exe" ]]; then EXT=".exe"; fi
ZEN="${ZEN:-$BINDIR/zen$EXT}"
EMBED="${EMBED:-$BINDIR/test_embedding$EXT}"
DEBUGHOOK="${DEBUGHOOK:-$BINDIR/test_debug_hook$EXT}"
INFO="${INFO:-$BINDIR/test_script_info$EXT}"
GCNATIVE="${GCNATIVE:-$BINDIR/test_gc_native$EXT}"
MULTIVM="${MULTIVM:-$BINDIR/test_multi_vm$EXT}"
BINDTEST="${BINDTEST:-$BINDIR/test_bind$EXT}"
NODEENG="${NODEENG:-$BINDIR/test_node_engine$EXT}"
HOSTOUT="${HOSTOUT:-$BINDIR/test_host_output$EXT}"

# With a runner the artifacts are scripts, not executables (node zen.js ...).
if [[ -n "$ZEN_RUNNER" ]]; then
    ZEN_CMD=("$ZEN_RUNNER" "$ZEN")
    have_zen() { [[ -f "$ZEN" ]]; }
else
    ZEN_CMD=("$ZEN")
    have_zen() { [[ -x "$ZEN" ]]; }
fi

# --- Rebuild if needed ---
# On the shared machine every compiler runs in the machine's build turn, in a memory group of its own; elsewhere (CI)
# there is no build-turn and the command runs as it is. A turn ends after 8 minutes (exit 124): ninja goes on from
# where it was in the next one.
BUILD_TURN="$HOME/.local/bin/build-turn"
in_turn() {
    if [[ ! -x "$BUILD_TURN" ]]; then "$@"; return; fi
    local ret=0
    for _ in 1 2 3 4 5 6; do
        "$BUILD_TURN" zenpy-tests systemd-run --user --scope -q -p MemoryMax=2500M -p MemorySwapMax=0 \
            -p CPUQuota=200% -p IOWeight=10 "$@" && return 0
        ret=$?
        [[ $ret -eq 124 ]] || return $ret
    done
    return $ret
}

rebuild() {
    local flags="" jobs=()
    if [[ "$STRESS_GC" == "1" ]]; then flags="-DZEN_DEBUG_STRESS_GC"; fi
    if [[ "$SWITCH_DISPATCH" == "1" ]]; then flags="$flags -DZEN_DISPATCH_MODE=1"; fi
    if [[ -x "$BUILD_TURN" ]]; then jobs=(-j2); fi

    echo "=== Rebuilding (stress_gc=$STRESS_GC, switch_dispatch=$SWITCH_DISPATCH) ==="
    mkdir -p "$ROOT/tmp"
    local log="$ROOT/tmp/rebuild.log"
    if in_turn cmake -S "$ROOT" -B "$BUILD" -G Ninja -DCMAKE_BUILD_TYPE=Debug -DZEN_BIN_DIR="$ROOT/bin" \
            "-DCMAKE_CXX_FLAGS=$flags" "-DCMAKE_C_FLAGS=$flags" > "$log" 2>&1 &&
        in_turn ninja -C "$BUILD" ${jobs[@]+"${jobs[@]}"} >> "$log" 2>&1; then
        grep -E "warning:" "$log" | tail -20
    else
        local ret=$?
        grep -E "error|Error|build-turn" "$log" | tail -20
        echo "run_tests.sh: the rebuild failed (exit $ret), nothing was tested; log: $log" >&2
        exit 1
    fi
    echo ""
}

if [[ "$STRESS_GC" == "1" || "$SWITCH_DISPATCH" == "1" ]]; then
    rebuild
elif ! have_zen; then
    echo "run_tests.sh: no zen binary at $ZEN: build it first (tools/build.sh, or ZEN_BIN=folder)" >&2
    exit 1
fi

# --- The binaries must be newer than the sources ---
# (`-nt` and `date -r`, not stat, find -printf and date -d: those are spelt differently on macOS)
newest_in() { # folders: the newest file in them
    local newest="" f
    while IFS= read -r f; do
        if [[ -z "$newest" || "$f" -nt "$newest" ]]; then newest="$f"; fi
    done < <(find "$@" -type f)
    echo "$newest"
}
newest_src=$(newest_in "$ROOT/libzen/src" "$ROOT/libzen/include" "$ROOT/libzen/stdlib")
newest_cli=$(newest_in "$ROOT/cli")
echo "Binaries: $(dirname "$ZEN") (zen built $(date -r "$ZEN" '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo '?'))"
stale=()
for b in "$ZEN" "$EMBED" "$DEBUGHOOK" "$INFO" "$GCNATIVE" "$MULTIVM" "$BINDTEST" "$NODEENG" "$HOSTOUT"; do
    [[ -f "$b" ]] || continue
    if [[ "$newest_src" -nt "$b" || ( "$b" == "$ZEN" && "$newest_cli" -nt "$b" ) ]]; then stale+=("$b"); fi
done
if [[ ${#stale[@]} -gt 0 ]]; then
    echo "run_tests.sh: these binaries are older than $newest_src or $newest_cli: rebuild them (tools/build.sh)" >&2
    for b in "${stale[@]}"; do echo "  $b" >&2; done
    exit 1
fi

# --- Colors ---
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
BOLD='\033[1m'
NC='\033[0m'

# --- Run Python tests ---
passed=0
failed=0
skipped=0
failures=()

echo -e "${BOLD}=== Zen VM Test Suite ===${NC}"
if [[ "$STRESS_GC" == "1" ]]; then
    echo -e "${YELLOW}  (stress GC mode — GC at every allocation)${NC}"
fi
echo ""

imports_left_out() { # script: true when it imports a module of --without
    [[ -n "$WITHOUT" ]] && grep -qE "^ *(import|from) +(${WITHOUT//,/|})( |,|$)" "$1"
}

for test_file in "$ROOT"/tests/[0-9]*.py; do
    name=$(basename "$test_file")

    # Filter
    if [[ -n "$FILTER" && "$name" != *"$FILTER"* ]]; then
        continue
    fi

    printf "  %-40s" "$name"
    if imports_left_out "$test_file"; then
        echo -e "${YELLOW}SKIPPED${NC} (imports a module left out of this build)"
        skipped=$((skipped + 1))
        continue
    fi

    output=$("${ZEN_CMD[@]}" "$test_file" 2>&1) && ret=0 || ret=$?

    if [[ $ret -eq 0 && "$BYTECODE" == "1" ]]; then
        # Serialisation round trip: dump to .zbc, run the .zbc, same output.
        zbc="$ROOT/tmp/rt_$$.zbc"
        mkdir -p "$ROOT/tmp"
        "${ZEN_CMD[@]}" --dump "$zbc" "$test_file" >/dev/null 2>&1 || ret=3   # --dump compiles and writes, does not run
        out_zbc=$("${ZEN_CMD[@]}" "$zbc" 2>&1) || ret=4
        if [[ $ret -eq 0 && "$out_zbc" != "$output" ]]; then
            ret=5
            output="$out_zbc"
        fi
        rm -f "$zbc"
    fi
    if [[ $ret -eq 0 ]]; then
        echo -e "${GREEN}OK${NC}"
        passed=$((passed + 1))
    else
        echo -e "${RED}FAIL${NC} (exit $ret)"
        failed=$((failed + 1))
        failures+=("$name")
        if [[ "$VERBOSE" == "1" ]]; then
            echo "    --- output ---"
            echo "$output" | head -20 | sed 's/^/    /'
            echo "    ---"
        fi
    fi
done

# --- Expected-error tests: first line `# expect: <substring of the message>` ---
for test_file in "$ROOT"/tests/errors/*.py; do
    [[ -f "$test_file" ]] || continue
    name="errors/$(basename "$test_file")"
    if [[ -n "$FILTER" && "$name" != *"$FILTER"* ]]; then
        continue
    fi
    printf "  %-40s" "$name"
    expect=$(head -1 "$test_file" | sed -n 's/^# expect: *//p')
    output=$("${ZEN_CMD[@]}" "$test_file" 2>&1) && ret=0 || ret=$?
    if [[ $ret -ne 0 && "$output" == *"$expect"* ]]; then
        echo -e "${GREEN}OK${NC}"
        passed=$((passed + 1))
    else
        echo -e "${RED}FAIL${NC} (exit $ret, expected '$expect')"
        failed=$((failed + 1))
        failures+=("$name")
        if [[ "$VERBOSE" == "1" ]]; then
            echo "$output" | head -5 | sed 's/^/    /'
        fi
    fi
done

# --- Compiler regressions: exact exit status, and the message (or the output) ---
mkdir -p "$ROOT/tmp"
printf 'print("a")\n\0print("b")\nraise ValueError("c")\n' > "$ROOT/tmp/nul_byte.py"
# A crash after the message, or a sanitizer report (which also exits 1), must fail.
while IFS='|' read -r name want_status want; do
    [[ -n "$name" ]] || continue
    if [[ -n "$FILTER" && "$name" != *"$FILTER"* ]]; then
        continue
    fi
    printf "  %-40s" "${name#tests/fuzz/}"
    output=$("${ZEN_CMD[@]}" "$ROOT/$name" 2>&1) && ret=0 || ret=$?
    if [[ $ret -eq $want_status && "$output" == *"$want"* &&
          "$output" != *Sanitizer* && "$output" != *": runtime error: "* ]]; then
        echo -e "${GREEN}OK${NC}"
        passed=$((passed + 1))
    else
        echo -e "${RED}FAIL${NC} (exit $ret, expected $want_status and '$want')"
        failed=$((failed + 1))
        failures+=("$name")
        if [[ "$VERBOSE" == "1" ]]; then
            echo "$output" | head -20 | sed 's/^/    /'
        fi
    fi
done <<'EOF'
tests/fuzz/crashes/069_method_defaults_from_fuzz.py|1|source code cannot contain null bytes
tests/fuzz/crashes/069_method_more_than_32_defaults.py|0|39
tests/fuzz/crashes/069_more_than_32_defaults.py|0|0
tests/fuzz/crashes/069_too_many_locals_in_defaults.py|1|Too many local variables.
tests/fuzz/crashes/070_error_after_defaults.py|1|Non-default parameter cannot follow a default parameter.
tests/fuzz/crashes/070_error_after_defaults_min.py|1|Expected function name.
tests/fuzz/crashes/070_method_error_after_defaults.py|1|Non-default parameter cannot follow a default parameter.
tests/fuzz/crashes/070_method_error_after_defaults_from_fuzz.py|1|Expected method name.
tests/fuzz/crashes/084_assignment_inside_assert.py|1|Expected newline or ';' after statement.
tmp/nul_byte.py|1|[line 2] Error: source code cannot contain null bytes
EOF

echo ""

# --- C++ tests: a missing binary is a failure (--skip-missing skips it), except the optional ones ---
run_cpp() { # label binary optional
    local label="$1" bin="$2" optional="${3:-0}" output ret
    local present=0
    if [[ -n "$ZEN_RUNNER" ]]; then [[ -f "$bin" ]] && present=1; else [[ -x "$bin" ]] && present=1; fi
    if [[ "$present" == "0" ]]; then
        if [[ "$optional" == "1" ]]; then return; fi
        printf "  %-40s" "$label (C++)"
        if [[ "$SKIP_MISSING" == "1" ]]; then
            echo -e "${YELLOW}SKIPPED${NC} (not built: $bin)"
            skipped=$((skipped + 1))
        else
            echo -e "${RED}FAIL${NC} (not built: $bin; --skip-missing to run without it)"
            failed=$((failed + 1))
            failures+=("$label (missing)")
        fi
        return
    fi
    printf "  %-40s" "$label (C++)"
    if [[ -n "$ZEN_RUNNER" ]]; then output=$("$ZEN_RUNNER" "$bin" 2>&1) && ret=0 || ret=$?
    else output=$("$bin" 2>&1) && ret=0 || ret=$?; fi
    if [[ $ret -eq 0 ]]; then
        echo -e "${GREEN}OK${NC}"
        passed=$((passed + 1))
    else
        echo -e "${RED}FAIL${NC} (exit $ret)"
        failed=$((failed + 1))
        failures+=("$label")
        if [[ "$VERBOSE" == "1" ]]; then
            echo "$output" | grep -a -B2 -A4 'FAIL' | head -40 | sed 's/^/    /' # the end alone may not show them
            echo "$output" | tail -20 | sed 's/^/    /'
        fi
    fi
}
run_cpp test_embedding "$EMBED"
run_cpp test_debug_hook "$DEBUGHOOK"     # zen_debug
run_cpp test_script_info "$INFO"         # load-time script introspection
run_cpp test_gc_native "$GCNATIVE"       # GC-safe natives
run_cpp test_multi_vm "$MULTIVM"         # several VMs in one process
run_cpp test_bind "$BINDTEST"
run_cpp test_node_engine "$NODEENG"
run_cpp test_host_output "$HOSTOUT" 1    # only built with -DZEN_HOST_OUTPUT=ON

# --- Game script corpus: every script compiles (skipped when the folder is absent) ---
if [[ -z "$ZEN_RUNNER" && -d "${ZEN_GAME_CORPUS:-/media/projectos/projects/cpp/prisma3d-games}" ]]; then
    printf "  %-40s" "game corpus (compile)"
    output=$("$ROOT/tools/game_corpus.sh" "$ZEN" 2>&1) && ret=0 || ret=$?
    if [[ $ret -eq 0 ]]; then
        echo -e "${GREEN}OK${NC}"
        passed=$((passed + 1))
    else
        echo -e "${RED}FAIL${NC}"
        failed=$((failed + 1))
        failures+=("game_corpus")
        echo "$output" | tail -12 | sed 's/^/    /'
    fi
fi

# --- Summary ---
total=$((passed + failed))
echo ""
echo -e "${BOLD}=== Results ===${NC}"
echo -e "  Passed: ${GREEN}${passed}${NC}"
echo -e "  Failed: ${RED}${failed}${NC}"
echo -e "  Total:  ${total}"
if [[ $skipped -gt 0 ]]; then echo -e "  Skipped: ${YELLOW}${skipped}${NC}"; fi

if [[ ${#failures[@]} -gt 0 ]]; then
    echo ""
    echo -e "${RED}Failed tests:${NC}"
    for f in "${failures[@]}"; do
        echo "  - $f"
    done
    exit 1
fi

exit 0
