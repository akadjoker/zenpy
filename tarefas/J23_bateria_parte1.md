# J23 (zenpy): test battery, part 1: the GC crash, stress GC, ASAN and the CPython differential

Branch `j23-bateria` from `main`. One agent (Sonnet). Claude reviews and merges.
Work in the original project folder `/media/projectos/projects/cpp/zenpy`, not in the animator's submodule.

## Why
Round 12 of `bugs.md` (read sections 15, 16, 16b and 17 before starting). The decision is to keep zenpy and make it
work. The animator pushes zenpy much harder than the games do, and the tests do not cover those paths. This part is
about **finding** bugs and writing them down. Only bug 15, a known crash, gets fixed here.

**zenpy is not meant to be 100% CPython.** It is a fast language for game engines, and speed comes first. The CPython
differential is a tool for finding bugs. Matching CPython is not the goal. No task makes zenpy slower to be more like
Python. A new language feature or a change in semantics is only made when the user asks for it.

## 1. Fix bug 15 (the GC passes `nullptr` to native destructors)
- The destructors get the real VM during the sweep in `gc_collect` (`libzen/src/memory.cpp`, ~1669, ~2107, ~2137,
  ~2287). The sweep only frees and never allocates, so it cannot start another collection. Confirm this in the code
  before changing it.
- As a safeguard, add `if (!vm)` to the destructors that use the VM (`file_dtor` in `builtin_io.cpp`, `base_file_dtor`
  in `builtin_base.cpp`; `grep` for `_dtor` to find the others).
- New test in `tests/` with the case from `bugs.md` (files opened without `close` plus allocations that trigger
  collections). It must crash before the fix and pass after it. Run it once before changing the code, to confirm the
  crash.

## 2. The whole `run_tests.sh` under stress GC and with ASAN
- `./run_tests.sh --stress-gc` (a collection on every allocation). If the script rebuilds over `build/`, use a
  separate build folder (for example `build-stress/`) and add it to `.gitignore`.
- A Debug build with `ZEN_SANITIZE=ON` (ASan and UBSan) in its own folder (`build-asan/`), and `run_tests.sh` with
  `ZEN=` pointing at it. Then the same with stress GC and ASAN together.
- Every test that fails, crashes or raises an ASan/UBSan report is a finding (see "How to write the findings").
- Build with `nice -n 19 -j4`.

## 3. The CPython differential
`tools/diff_cpython.py` already exists (default corpus `tests/diff/*.py`, compared chunk by chunk).
- Run it as it is and note the result.
- Write new scripts in `tests/diff/` for the areas where bugs have been showing up. Write at least one file per area,
  each with many small cases, and `print` every result:
  - keyword and default arguments, including classes with methods that share a name (bug 8);
  - closures and nested functions (bug 9, and capturing locals declared inside `try`, 17);
  - nested `try`/`except`/`else`/`finally`/`with`, with new locals declared inside the blocks (J19);
  - exceptions: the types, `raise ... from`, and the messages of `NameError`, `KeyError` and `ValueError` (bug 13);
  - modules: assigning attributes (bug 10) and `import ... as`;
  - dicts and sets;
  - slices with steps and negative indices;
  - strings and f-strings (nested, formats like `:>8.2f`, `!r`);
  - big ints and division (`//`, and `%` with negatives);
  - generators, `next`, `list(gen)`, tuples;
  - very long expressions (bug 12);
  - `json` and `os.path` (11, 14).
- Also run the scripts in `tests/` that use plain Python only. Use `--whole` or chunk mode, whichever gives less noise.
- Sort every difference into one of three kinds. Do not list the same thing twice: group differences that have the
  same cause.
  - **Bug:** a crash, or something zen accepts and then gets wrong without an error (bug 8: a keyword argument goes
    to the wrong parameter; bug 9; J19). It goes into Round 13.
  - **By design:** zen does it differently on purpose, usually for speed (for example, if strings are bytes on
    purpose). It goes into `docs/zenpy_python_compat.md` as a deviation. It is not a bug, and nothing is proposed.
  - **Missing:** something zen does not support, which it reports with a clear error. It goes into a short list at the
    end of Round 13, "Missing, not proposed". Note how often the pack scripts use it, and whether supporting it would
    cost anything on the hot path (the dispatch loop, calls, attribute access, arithmetic). It is not a bug, and
    nothing gets done about it unless the user asks.

## 4. The items in 17
Reproduce each one with a minimal script and write down the result. If it is a bug, it goes into Round 13. If it is
not, say why.

## How to write the findings
Add a new section to `bugs.md`, **"Round 13 — the battery, part 1 (2026-12-05)"**, and number the findings after 17.
Each finding has the minimal script that shows it, what zen prints, what CPython prints, and where it seems to be in
the code (file and function, if it can be seen without a long investigation). Mark each one **GRAVE** (crash, or a
wrong value with no error) or **menor** (a message, a missing name).
**Nothing is fixed in this task except bug 15.** The fixes come in later tasks, after Claude and the user choose the
order.

## Rules
- Never work around a failure silently. Anything that fails goes into "Falhas encontradas" or into Round 13.
- Build only what changed. Run the normal `run_tests.sh` once at the end, with the fix for 15 in.
- The fix for 15 must not make zenpy slower. Run `tools/speed_gate.sh` against the latest baseline in
  `tests/manual/baseline/` before and after the fix, and put both results in "Onde ficou". Never run benchmarks at the
  same time as a build.
- `git add` by file name only. Commit messages in Portuguese without accents. Push the branch, do not merge.
- The new tests go into git (`tests/`, `tests/diff/`). The separate build folders go into `.gitignore`.
- At the end of this file, fill in "Falhas encontradas" (failures found) and "Onde ficou" (where it stands), with
  numbers: tests run, failures in each mode, differential cases and differences, and how many findings are GRAVE and
  how many are menor.

## Falhas encontradas

(in progress, see "Onde ficou")

- Bug 15 confirmed before the fix, on `bin/zen` (Debug, ASAN+UBSan): `tests/110_file_gc_dtor.py` and
  `tests/111_io_file_gc_dtor.py` both ended in SIGSEGV, in `base_file_dtor` (`builtin_base.cpp`) and `file_dtor`
  (`builtin_io.cpp`), called from `free_obj` <- `gc_sweep` <- `gc_collect`. Fixed; both pass in Debug and Release.
- To check and, if confirmed, add to Round 13 (menor, tooling): `tools/speed_report.sh` runs
  `build_release/bin/zen` with the output thrown away. When that binary does not exist (it did not here:
  `build_release` was configured with `ZEN_BIN_DIR=bin/`) the benchmarks would time a missing command and
  `speed_gate.sh` could pass without measuring anything. Seen only by reading the script, not run that way.

## Onde ficou

### Handoff to a new window (2026-12-05, about 06:35; written because the context was at 65%)

**Done**
- Branch `j23-bateria` created from `main` (`2b68ca5`).
- Commit `5d5ddae`: fix for bug 15. New field `GC::owner` (set in `VM::VM`, never cleared), used for the three
  destructor calls in `memory.cpp` (`destroy_instance` ~1670, native struct ~2108, class instance ~2138).
  `gc->vm` stays null during a collection, so nothing can start another one. Checked in the code: the sweep only
  calls `zen_free`, `free` and the destructors; the builtin destructors do not allocate in the VM. `if (vm)` added
  to `file_dtor` and `base_file_dtor`; the other builtin destructors (image, random, popen, pipe) do not use the VM.
  Tests `tests/110_file_gc_dtor.py`, `tests/111_io_file_gc_dtor.py`, and 3 cases in `tests/cpp/test_gc_native.cpp`.
  `.gitignore` has `build-stress/`, `build-asan/`, `build-stress-asan/` (the folders do not exist yet).
- `./run_tests.sh` after the fix, `bin/zen` from `build/` (Debug, ASAN+UBSan): 139 run, 139 passed, 0 failed.
- `build_release` was reconfigured with `-DZEN_BIN_DIR=$PWD/build_release/bin`, which is where
  `speed_report.sh` and `diff_cpython.py` look for the binary. `bin/` now holds only the Debug build.
- `speed_gate.sh` against `port-ct-7ca94f1.md` BEFORE the fix: ran, exit 1, but **not usable**: load average 14-17
  on 12 cores (an `animator` process of J22, from another session, at 300-370% CPU, plus builds). Delta % vs
  baseline: algo_0 -21, algo_1 -13, algo_2 -4, algo_3 +28, algo_4 -21, algo_5 -18, binary_trees -13,
  call_base -37, call_f0 -23, call_f3 +50, call_fbig -14, call_m_dyn +10, call_m_typed -12, call_m_void +36,
  fib -3, for_loop -52, for_loop_local -44, foreach -25, forrange +9, forrange_empty +79, method_call +21,
  selffield +17, typedparam +21. The pre-fix release binary was copied to
  `/tmp/claude-1000/s/369491656445/scratchpad/zen_before` (if gone, rebuild from `2b68ca5`).

**Still to do, in this order**
1. `build-stress/`: Debug, `ZEN_SANITIZE=OFF`, `-DCMAKE_CXX_FLAGS=-DZEN_DEBUG_STRESS_GC` (and C flags),
   `-DZEN_BIN_DIR=$PWD/build-stress/bin`; `nice -n 19 cmake --build build-stress -j4`. Do NOT use
   `./run_tests.sh --stress-gc`: it does `rm -rf build/`. Run `./run_tests.sh --verbose` with `ZEN`, `EMBED`,
   `DEBUGHOOK`, `INFO`, `GCNATIVE`, `BINDTEST`, `NODEENG`, `HOSTOUT` all pointing into `build-stress/bin/`
   (any one left out falls back to `bin/`). Note the 30 s style timeouts do not exist in the script; stress is slow.
2. `build-asan/` (Debug, `ZEN_SANITIZE=ON`) and `build-stress-asan/` (both), same way.
3. `tools/diff_cpython.py` as it is (note the totals), then the new `tests/diff/20_*.py` onwards, one or more per
   area of section 3; then the plain-Python scripts of `tests/`. Classify: bug / by design
   (`docs/zenpy_python_compat.md`) / missing (list at the end of Round 13, with pack usage and hot-path cost;
   packs are in `kinetix2d-games/packs/*`, to be located).
4. Reproduce the three items of section 17.
5. Write "Round 13 — the battery, part 1 (2026-12-05)" in `bugs.md`, findings numbered from 18.
6. Speed gate before and after, back to back, with a quiet machine (`uptime` load well below 4). "Before":
   `git checkout 2b68ca5 -- libzen`, run `tools/speed_gate.sh tests/manual/baseline/port-ct-7ca94f1.md`, then
   `git checkout HEAD -- libzen` (only with a clean `libzen`) and run it again. It rebuilds `build_release` and
   `build` at full parallelism, and leaves `tests/manual/baseline/gate-*.md`: do not commit those. An interleaved
   A/B of `zen_before` against `build_release/bin/zen` on the slower benchmarks helps against noise.
7. Rebuild `build/`, final `./run_tests.sh`, fill the two sections here with the numbers asked for, push.

**Read first**
- this file; `bugs.md` lines 855-996 (rounds 11 and 12; Round 13 goes after line 996)
- `tools/diff_cpython.py` (whole), `run_tests.sh` lines 28-110, `tools/speed_report.sh`, `tools/speed_gate.sh`
- `CMakeLists.txt` lines 18-35 (`ZEN_BIN_DIR`, `ZEN_SANITIZE`)

**Careful with**
- `git stash list` has a stash from J19 that is not from this task: leave it.
- `/media/projectos` is 96% full (about 3.6 GB free before the extra build folders).
- `git add` by file name only; commit messages in Portuguese without accents, no attribution lines; push, no merge.
