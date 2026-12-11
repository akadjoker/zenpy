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
#
# Binaries: build-release/bin by default (ninja -C build-release); ZEN_BIN=dir picks another folder, and each
# variable below still names one binary. --stress-gc and --switch-dispatch rebuild into build/, whose binaries go to
# the root bin/, and test those. A binary older than the newest file in libzen/src, libzen/include or cli/ stops the
# run before any test: rebuild first. A C++ test binary that is missing is a failure unless --skip-missing.
#
# Environment overrides (used by CI to test non-native builds):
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
ZEN="${ZEN:-$BINDIR/zen}"
EMBED="${EMBED:-$BINDIR/test_embedding}"
DEBUGHOOK="${DEBUGHOOK:-$BINDIR/test_debug_hook}"
INFO="${INFO:-$BINDIR/test_script_info}"
GCNATIVE="${GCNATIVE:-$BINDIR/test_gc_native}"
MULTIVM="${MULTIVM:-$BINDIR/test_multi_vm}"
BINDTEST="${BINDTEST:-$BINDIR/test_bind}"
NODEENG="${NODEENG:-$BINDIR/test_node_engine}"
HOSTOUT="${HOSTOUT:-$BINDIR/test_host_output}"

# With a runner the artifacts are scripts, not executables (node zen.js ...).
if [[ -n "$ZEN_RUNNER" ]]; then
    ZEN_CMD=("$ZEN_RUNNER" "$ZEN")
    have_zen() { [[ -f "$ZEN" ]]; }
else
    ZEN_CMD=("$ZEN")
    have_zen() { [[ -x "$ZEN" ]]; }
fi

# --- Rebuild if needed ---
rebuild() {
    local extra_defs=""
    if [[ "$STRESS_GC" == "1" ]]; then
        extra_defs="-DCMAKE_CXX_FLAGS=-DZEN_DEBUG_STRESS_GC -DCMAKE_C_FLAGS=-DZEN_DEBUG_STRESS_GC"
    fi
    if [[ "$SWITCH_DISPATCH" == "1" ]]; then
        extra_defs="-DCMAKE_CXX_FLAGS=-DZEN_DISPATCH_MODE=1 -DCMAKE_C_FLAGS=-DZEN_DISPATCH_MODE=1"
    fi

    echo "=== Rebuilding (stress_gc=$STRESS_GC) ==="
    rm -rf "$BUILD"
    mkdir -p "$BUILD"
    cd "$BUILD"
    cmake .. -G Ninja $extra_defs -DCMAKE_BUILD_TYPE=Debug > /dev/null 2>&1
    ninja 2>&1 | grep -E "error:|warning:|^\[" | tail -20
    cd "$ROOT"
    echo ""
}

if [[ "$STRESS_GC" == "1" || "$SWITCH_DISPATCH" == "1" ]]; then
    rebuild
elif ! have_zen; then
    echo "run_tests.sh: no zen binary at $ZEN: build it first (nice ninja -C build-release)" >&2
    exit 1
fi

# --- The binaries must be newer than the sources ---
newest_src=$(find "$ROOT/libzen/src" "$ROOT/libzen/include" "$ROOT/cli" -type f -printf '%T@ %p\n' 2>/dev/null | sort -n | tail -1)
newest_t=${newest_src%% *}
newest_t=${newest_t%.*}
zen_t=$(stat -c %Y "$ZEN" 2>/dev/null || echo 0)
echo "Binaries: $(dirname "$ZEN") (zen built $(date -d "@$zen_t" '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo '?'))"
stale=()
for b in "$ZEN" "$EMBED" "$DEBUGHOOK" "$INFO" "$GCNATIVE" "$MULTIVM" "$BINDTEST" "$NODEENG" "$HOSTOUT"; do
    [[ -f "$b" ]] || continue
    bt=$(stat -c %Y "$b")
    if [[ -n "$newest_t" && "$bt" -lt "$newest_t" ]]; then stale+=("$b"); fi
done
if [[ ${#stale[@]} -gt 0 ]]; then
    echo "run_tests.sh: these binaries are older than ${newest_src#* }: rebuild them (nice ninja -C build-release)" >&2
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

for test_file in "$ROOT"/tests/[0-9]*.py; do
    name=$(basename "$test_file")

    # Filter
    if [[ -n "$FILTER" && "$name" != *"$FILTER"* ]]; then
        continue
    fi

    printf "  %-40s" "$name"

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
if [[ $skipped -gt 0 ]]; then echo -e "  Skipped: ${YELLOW}${skipped}${NC} (--skip-missing)"; fi

if [[ ${#failures[@]} -gt 0 ]]; then
    echo ""
    echo -e "${RED}Failed tests:${NC}"
    for f in "${failures[@]}"; do
        echo "  - $f"
    done
    exit 1
fi

exit 0
