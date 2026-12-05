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

## Onde ficou
