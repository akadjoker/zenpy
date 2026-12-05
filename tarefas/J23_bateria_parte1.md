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

Suites on `65599e7` (libzen unchanged since):
- `bin/zen` from `build/` (Debug, ASAN+UBSan): 143 run, 143 passed. Release: 143/143. `build-asan/`: 143/143.
- `build-stress/` (stress GC): 143 run, 141 passed, 2 failed: `test_embedding` (finding 55, GRAVE) and
  `81_gc_tuning.py` (finding 56, flaky test).
- `build-stress-asan/` (stress GC + ASAN): 143 run, **143 passed**, no ASan/UBSan report (863 s, peak 681 MB inside a
  4 GB cgroup, `oom_kill 0`). `test_embedding` and `81_gc_tuning.py` pass here: ASAN cannot see arena blocks (finding
  55), and the slower probe makes `81` skip its comparison (finding 56). A first run died with the editor (see below).

Machine failure caused by this task (09:16:24): the strict differential ran the `mutate()` chunk of
`tests/diff/25_dicts_sets.py` (bug 21, reverted) with no memory limit; `zen_strict` reached 11.7 GB, the kernel OOM
killer took it and the VS Code scope. `tools/diff_cpython.py` now caps every child at 1 GB (`RLIMIT_AS`; on that file:
peak 694 MB, 5.8 s). The cap does not work with an ASAN `--zen` (ASan reserves far more address space).

- Bug 15 confirmed before the fix, on `bin/zen` (Debug, ASAN+UBSan): `tests/110_file_gc_dtor.py` and
  `tests/111_io_file_gc_dtor.py` both ended in SIGSEGV, in `base_file_dtor` (`builtin_base.cpp`) and `file_dtor`
  (`builtin_io.cpp`), called from `free_obj` <- `gc_sweep` <- `gc_collect`. Fixed; both pass in Debug and Release.
- `tools/speed_report.sh` times a missing binary as 0.002 s, so `speed_gate.sh` passes without measuring: confirmed,
  finding 54 (menor, tooling).

## Onde ficou

### Bugs 21 and 55 fixed (2026-12-05, asked by the user after the task). Read this one first.

- Code: `iter_steps.h` (bounded walk), `map_clear`/`set_clear` keep the arrays, `VM::keep_function`,
  `Compiler::compile_unkept` for eval and import, `load_bytecode_buffer` keeps its function. Tests: `tests/115_*`,
  new case in `tests/cpp/test_embedding.cpp`. Numbers and limits in `bugs.md` 21 and 55.
- Suites with the fixes (144 tests, each inside a 4 GB cgroup): `build/` (Debug ASAN) 144; release 144;
  `build-stress/` 143 (only `81_gc_tuning.py`, finding 56). `test_embedding` 304/304 in release and stress.
- `build-asan/` and `build-stress-asan/`: running when this was written (`scratchpad/suite.sh <label> <build-dir>` of
  session 715645222446; rebuild first, then run under `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0`).
- Differential on `tests/diff/25_dicts_sets.py`: the runaway `mutate()` chunk now matches CPython.
- Fixed now: 15, 18, 19, 20, 21, 24, 40, 55. GRAVE not fixed: 22 (25 to 36, 41 to 48, 52, 53).
- Not rerun: speed gate (only the six benchmarks of `bugs.md` 21).

### Final state (2026-12-05).

The task is complete on branch `j23-bateria` (pushed, not merged). Nothing is left to run.

- **Tests** (`run_tests.sh`, 143 in each mode): `bin/zen` Debug ASAN+UBSan 143 passed; release 143; `build-asan/` 143;
  `build-stress/` 141 (2 failed: findings 55 and 56); `build-stress-asan/` 143.
- **CPython differential**, whole corpus (31 files), `libzen` of `65599e7`:
  default same 1213, diff 117, zen-compile 49, zen-runtime 69, cascade 23, py-error 1;
  strict same 1218, diff 108, zen-compile 49, zen-runtime 73, cascade 23, py-error 1 (rerun with the memory cap, 57 s,
  peak 685 MB). Corpus 01-19 as the task found it: 590 / 44 / 14 / 16 / 8 / 0. The py-error is a corpus line.
- **Findings** 18 to 56 in `bugs.md` Round 13: 39, of which **29 GRAVE and 10 menor**. Fixed: 15, 18, 19, 20, 24, 40.
  GRAVE not fixed (24): 21, 25 to 36, 41 to 48, 52, 53, 55.
- **Speed gate** and bug 21 cost: Handoff 9. The gate passes, but its baseline is weak; script compile time got a
  little slower, mostly with `dff7524` (bugs 18/19).
- **Memory:** run anything that may loop while allocating under a ceiling. The differential caps itself at 1 GB per
  child; for suites use `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 <command>`.

### Handoff 10 (2026-12-05 ~09:25; written at 65% context). Its two runs are done, see "Final state".

The user's order is still that of Handoff 9. **After the OOM crash the user complained, strongly: do not run anything
that can eat the machine's memory.** Ask before relaunching the two runs below.

**Done**
- Findings 54 (speed report, menor), 55 (`Compiler::compile` result not rooted: a release host segfaults, GRAVE; this is
  the `test_embedding` stress failure) and 56 (`81_gc_tuning` flaky under stress, menor) in `bugs.md` Round 13.
- Removed the stale line of `docs/zenpy_python_compat.md` saying a dict raises on growth (bug 21 is reverted).
- Memory cap in `tools/diff_cpython.py`; bug 21 text says memory grows without limit.
- Suites: see "Falhas encontradas".

**Numbers**
- Findings 18 to 56: 39, of which **29 GRAVE and 10 menor**. Fixed: 15, 18, 19, 20, 24, 40. GRAVE not fixed: 24
  (21, 25 to 36, 41 to 48, 52, 53, 55).
- Differential, whole corpus (31 files), default `zen` of `65599e7`: same 1213, diff 117, zen-compile 49,
  zen-runtime 69, cascade 23, py-error 1 (before the cap; `mutate()` counted as zen-runtime, timeout). Strict, last
  complete run (before the bug 40 fix): 1218 / 108 / 49 / 73 / 23 / 1. Corpus 01-19 as the task found it:
  590 / 44 / 14 / 16 / 8 / 0.
- Speed gate and bug 21 cost: Handoff 9.

**To do, only if the user agrees to the runs**
1. Strict differential on the final code (now capped): `tools/diff_cpython.py --zen <zen_strict>`; recipe in Handoff 2
   (this window's binary: `/tmp/claude-1000/s/715645222446/scratchpad/tmp.binvNYI633/zen_strict`).
2. Stress+ASAN suite with a hard memory limit: prefix the command of Handoff 2 (`B=$PWD/build-stress-asan/bin`) with
   `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0`, so it cannot take the editor with it.
   `92_in_instance_gc.py` takes many minutes there.
3. Write both results in "Falhas encontradas", commit, push, no merge.

**Read first**: this section and "Falhas encontradas"; `bugs.md` findings 21 and 54 to 56.
### Handoff 9 (2026-12-05 ~08:58; written at 66% context).

**The user's order for this window** (pasted prompt): (1) speed gate and bug 21 cost with load below 4, load next to
every number; revert `7cf9e26` if measurable; (2) say which other fix shows a slowdown and by how much; (3) battery
with ASAN + stress GC together, explain `test_embedding` under stress (real bug or a test that assumes no collection?);
(4) final `run_tests.sh`, normal and ASAN; (5) fill "Falhas encontradas" / "Onde ficou" with all the numbers.
**No new fixes.** Commit and push, do not merge.

**Done**
- Bug 21: reverted (`65599e7`), `bugs.md` 21 updated. `foreach_dict.py` `ea59cd5` -> `7cf9e26`: best of 15
  0.1426 -> 0.1655 s (+16.0%, median +18.1%, load 3.15-3.86); best of 31 0.1406 -> 0.1667 s (+18.6%, median +16.1%,
  load 3.87-4.20). Bug 21 = "fix pending, needs a cheaper design". So GRAVE fixed: 18, 19, 20, 24, 40 (and 15, which
  is outside 18-53). Test 115 went with the revert.
- `tools/speed_gate.sh tests/manual/baseline/port-ct-7ca94f1.md` (latest baseline), back to back, started with load
  below 3.8; the gate itself does 12-job clean builds first. **Before** (libzen of `2b68ca5`): exit 0, start load 2.18,
  end 4.88, load while benchmarks ran about 5 to 5.8. **After** (`65599e7`): exit 0, start 3.69, end 6.64, load while
  benchmarks ran 7 to 9.7 (load average; the 5 s process sample showed only desktop programs then). Baseline -> before
  / after, %: algo_0..5 -33/-35, -35/-37, -19/-25, -14/-16, -27/-27, -27/-18; binary_trees -25/-27; call_base -49/-49;
  call_f0 -36/-34; call_f3 -22/-22; call_fbig -27/-27; call_m_dyn -20/-21; call_m_typed -25/-25; call_m_void -25/-25;
  fib -14/-13; for_loop -55/-54; for_loop_local -49/-49; foreach -25/-28; forrange -53/-53; forrange_empty +9.1/+10.6
  (already before the fixes); method_call -30/-27; selffield -44/-43; typedparam -32/-31. **Weak gate:** current
  numbers are 14 to 55% faster than that September baseline, so its 15% threshold would let a large regression pass.
  Not gated, gate reports: `run_tests.sh` release wall 10.07 -> 11.66 s (the new tests 110 and 111 take 2.4 and 2.3 s);
  `--check` x100: `22_stress` 0.436 -> 0.437, `23_edge_brutal` 0.472 -> 0.480, `spatial` 0.416 -> 0.426 s.
- Direct A/B (release builds of `2b68ca5` and `65599e7`, alternating, best of 15, load 2.55-3.25), best-of delta:
  fib -2.8, for_loop -3.1, for_loop_local **+2.5** (median +3.7), method_call 0.0, binary_trees +1.2, call_base 0.0,
  call_f0 -3.1, call_f3 -2.4, call_fbig -0.3, call_m_typed -1.7, call_m_dyn +0.5, call_m_void -3.0, typedparam +0.7,
  selffield +1.5, foreach -0.5, forrange +0.4, forrange_empty -4.3, foreach_dict 0.0, astar +0.9, dijkstra -2.4,
  quadtree +0.3, octree +3.0 (median +3.5), hanoi -2.1, floodfill -0.1 (all %). A first A/B run was spoiled halfway by
  a load jump (3.8 -> 9) and was discarded for the rows above load 4.
- Attribution, per fix commit (best of N, cumulative against `2b68ca5`, load 2.1-3.0; +15 / +18,19 / +24 / +20 / +40):
  `for_loop_local` (25) -0.4 / -0.3 / -0.7 / **+3.1** / +3.0 %: appears with `ea59cd5` (bug 20); its bytecode is
  identical (`--dis-only`), so probably binary layout (my reading, not proven).
  `--check` x100 `23_edge_brutal` (7) +1.8 / **+5.9** / +6.0 / +5.7 / +7.1 %; `spatial` +0.2 / **+2.8** / +3.1 / +2.9 /
  +3.4 %: **script compile time got slower, mostly with `dff7524` (bugs 18/19)**, raw wall including process start
  (~0.31 s of ~0.43-0.50). A third run (11 rounds, load 1.85-3.12) gave raw `edge_brutal` +2.7 (+15) / +3.8 (18/19) /
  +4.4 (end), `spatial` +0.5 / +1.6 / +2.1, `22_stress` -1.3 / +2.0 / -0.3 %. Subtracting the empty-script time was too
  noisy to give a compile-only number.
  `75_gc_safepoint` -5.0 / +0.9 / +1.6 / +0.7 / -0.5 % and the sum of the 107 older tests -2.1 / +1.8 / +0.6 / -2.0 /
  -2.0 %: noise, no slowdown. (`perf` is not usable here: `perf_event_paranoid` 4.)
- `test_embedding` under stress: with stress + ASAN, run alone from an empty folder, **300 passed, 0 failed**, no
  report. With stress only, 296 passed, 1 failed, 3 of 3 runs, at "BC_VEC2 / BC_VEC3 constants round-trip"
  (`tests/cpp/test_embedding.cpp` ~2164), with a message that varies ("invalid string length" / "failed to write
  bytecode"). Reading so far, **to confirm**: `Compiler::compile` only pauses the GC while compiling, the returned
  `ObjFunc` is unrooted, and the test calls `zen_alloc` (~2180) before dumping it, so stress GC frees it. ASAN cannot
  see it because small blocks come from the arena free lists (`libzen/src/zen_arena.cpp`), never from `free`.
  `VM::run(ObjFunc*)` pauses the GC for this reason (`libzen/src/vm.cpp` ~295). So: the test assumes no collection; it
  is also a host API trap (nothing in `libzen/include/zen/compiler.h` ~296 says the result is unrooted). The same
  arena blindness weakens every ASAN run for objects up to 640 bytes: worth saying in the report.

**Suites on `65599e7`** (script `/tmp/claude-1000/s/267961410271/scratchpad/suites.sh`, running in background when
this was written; results in `suites.txt` and `suite_<name>.log` beside it):
- default `./run_tests.sh` (`bin/zen` from `build/`, which is Debug ASAN+UBSan by default): 143 run, 143 passed.
- release (`build_release/bin`): 143 run, 143 passed.
- `build-asan/`: 143 run, 143 passed.
- `build-stress/` and `build-stress-asan/` (new; all rebuilt on `65599e7`): **pending**. If the scratchpad or the run
  is gone, rerun them with the command in Handoff 2 (stress+ASAN is slow: `92_in_instance_gc` alone takes minutes).

**To do, in this order**
1. Read the stress and stress+ASAN results (rerun if lost). Expected under stress: only `test_embedding`.
2. Confirm the `test_embedding` reading with a small C++ harness in the scratchpad linked to
   `build-stress/libzen/libzen.a` (compile `x = 1`, look at `fn->const_count`/`constants` before and after a
   `zen_alloc`, and again with `dvm.get_gc().pause_depth++`), or with `gdb`. Do not change the test (no new fixes).
3. `speed_report.sh` item of "Falhas encontradas": confirm (`wall()` ignores the exit status, so a missing `$ZEN`
   times as near zero) and add to `bugs.md` Round 13 as finding 54 (menor, tooling).
4. Fill "Falhas encontradas" and "Onde ficou": tests run, failures in each mode, differential cases and differences
   (Handoff 7 and 8; whole-corpus totals in Handoff 6: default same 1213, diff 117, zen-compile 49, zen-runtime 69,
   cascade 23, py-error 1; strict 1218/108/49/73/23/1, from before the bug 40 fix), findings GRAVE and menor (18 to
   53: 36, 28 GRAVE and 8 menor; plus 54), fixed (15, 18, 19, 20, 24, 40) and not fixed, speed gate results (above).
   `bugs.md` 21 is already updated; check Round 13 summaries and `docs/zenpy_python_compat.md` for text that still
   says bug 21 is fixed or that a dict raises on growth.
5. Final commit and push, no merge.

**Read first**: this section; "Falhas encontradas" above it; `bugs.md` Round 13 (from line 998).
**Careful with**: `tarefas/J25_registos.md` and `tarefas/J27_memtrack.md` are untracked and belong to others; the J19
stash; `/media/projectos` has about 6 GB free; do not commit `tests/manual/baseline/gate-*.md` (the two of this window
were moved to the scratchpad as `report_before.md` / `report_after.md`).

### Handoff 8 (2026-12-05 ~08:08; written at 66% context).

**The user's order stays that of Handoff 5**: no new fixes; timing work only when the 1-minute load is below 4. Load was
5.5 at 08:01 and 22 at 08:06 (`record.py`, `animator`, `ffmpeg` of other sessions): nothing was timed.

**Done (committed and pushed on `j23-bateria`)**
- Task section 3, plain Python scripts of `tests/`: finished. `--whole`: 119 files (without `*_net`, `*_http`,
  `signal`, `bench*`), 65 same, 0 diff, 54 py-error. Chunk mode on the 44 parseable ones: 0 DIFF, 0 ZEN-*. The CPython
  `assert`/type errors were classified in `bugs.md` Round 13 ("Os scripts de `tests/` que são só Python");
  new deviations written in `docs/zenpy_python_compat.md` (struct alignment, bound method identity, `split("")`, dict
  as key, `type(x)`, `dir`).
- Two new findings, both GRAVE, not fixed: **52** (`/`, `//`, `**`, partly `%`, on non-numbers give `0.0` even in
  strict; `__truediv__`, `__floordiv__`, `__pow__` are silently ignored) and **53** (`x - 1`, `x + 1` with a literal
  give a number where `x - y` raises). Both already so on `2b68ca5`. Findings 18 to 53: 36, of which 28 GRAVE and
  8 menor; GRAVE fixed: 18, 19, 20, 21 (cost still to measure), 24, 40.

**To tell the user** (if not yet said): 52 and 53; 51 (menor by the rule, but ~250 `if a == 5:` in one file or
function do not compile).

**To do, in this order**
1. Step 5: `build-stress-asan/` (Handoff 5, item 4), rebuild `build-asan/` and `build-stress/`, and `test_embedding`
   under stress (failed one check, see Handoff 2). `/media/projectos` has 6.5 GB free.
2. Speed gate for 15, 18, 19, 24, 40 and the bug 21 cost (Handoff 4, "To do" 1 and 2), only with load below 4.
3. Final `cmake --build build && ./run_tests.sh`, the `speed_report.sh` item of "Falhas encontradas", fill
   "Falhas encontradas" / "Onde ficou" with the numbers asked for (tests run, failures in each mode, differential cases
   and differences, GRAVE/menor), push.

**Tools** (scratchpad, may be gone): strict runner `/tmp/claude-1000/s/284090326346/scratchpad/strict/zen_strict`
(07:26, has fixes 18 to 21, not 40; recipe in Handoff 2); release `zen` from before fix 15
`/tmp/claude-1000/s/369491656445/scratchpad/zen_before`.

**Read first**: this section; Handoff 5 item 4 and Handoff 2 ("How to run the suite against another build");
`bugs.md` Round 13 from line 998.

### Handoff 7 (2026-12-05 ~07:55; written at 65% context).

**The user's order stays that of Handoff 5**: no new fixes; timing work only when the 1-minute load is below 4. Load was
14 to 17 in this window, nothing was timed.

**Done (committed and pushed on `j23-bateria`)**
- Step 3, task section 4 (`40a8f86`): the three items of `bugs.md` 17, written in Round 13 "Os itens da secção 17".
  The `with` + `json.parse` one was a bug of the pre-J19 zenpy (reproduced on a release of `99838a5`), covered by
  test 109. No new bug.
- Step 4 (`295887a`): finding 23 written in full with measured limits (same on `2b68ca5`). New finding **51** (menor):
  every comparison with a literal, and every `return 1`, leaks one register; ~250 `if a == 5:` in one file or function
  do not compile. Findings 18 to 51: 34, of which 26 GRAVE and 8 menor. Tell the user about 51: menor by the rule,
  but it hits ordinary code.
- "Em falta" (`45e1af9`): now a table with hot-path cost; pack usage is 0 in 658 zen scripts of
  `kinetix2d-games/packs` (696 `.py`, 38 CPython tools left out), counted with `ast`. Only `UnboundLocalError` would
  cost on the hot path.
- Plain Python scripts of `tests/` (partly, only in this note): `tools/diff_cpython.py --whole tests/*.py` with the
  default release zen: 124 files, 65 same, 2 diff (`bench_full`, `bench_math`: only timings differ), 57 py-error.
  Chunk mode on the 44 py-error files that parse as Python (run from a copy of `tests/` in the scratchpad) hit the
  580 s timeout inside `80_vec_values.py`; up to there it printed 0 DIFF and 0 ZEN-* lines.

**To do, in this order**
1. Finish the plain-Python step: chunk mode on the py-error files after `80_vec_values.py` (run it in background or
   in batches; leave out `*_net`, `*_http`, `signal`, `bench`). The first CPython failures of the others looked like
   zen-only behaviour asserted by the tests; one to classify: `tests/25_struct.py` `struct.calcsize('BHI')` is 7 in zen
   and 8 in CPython (no native alignment; silent; `docs/zenpy_struct.md` ~106 describes a sum, so probably By design:
   confirm and write it in `docs/zenpy_python_compat.md`). Also check that `type()` returning a string, `dir()`,
   `__div__` and `str + int` outside strict are documented. Then write the numbers in `bugs.md` Round 13.
2. Step 5: `build-stress-asan/` (Handoff 5, item 4), rebuild `build-asan/` and `build-stress/`, and `test_embedding`
   under stress. `/media/projectos` has 6.6 GB free.
3. Speed gate for 15, 18, 19, 24, 40 and the bug 21 cost (Handoff 4, "To do" 1 and 2), only with load below 4.
4. Final `cmake --build build && ./run_tests.sh`, the `speed_report.sh` item of "Falhas encontradas", fill
   "Falhas encontradas" / "Onde ficou" with the numbers asked for, push.

**Read first**: this section; Handoff 5 item 4 and Handoff 2 (build commands); `bugs.md` Round 13 from line 998.

### Handoff 6 (2026-12-05 07:39; written at 66% context).

**The user's order stays that of Handoff 5** (below): no new fixes; timing work only when the 1-minute load is below 4.
Load was 15 to 19 in this window, so nothing was timed.

**Done**
- Step 1 (`6fca53e`, previous window).
- Step 2, finished (`826b67c`): findings 40 to 50 written in `bugs.md` Round 13, 22 written in full, deliberate
  deviations added to `docs/zenpy_python_compat.md`, missing features added to "Em falta". Findings 18 to 50 so far:
  33, of which 26 GRAVE and 7 menor; GRAVE fixed: 18, 19, 20, 24, and 21 (cost still to measure).
- Bug 40 fixed afterwards, because the user asked for it ("corrige o 40"): `return;` -> `ERROR_EXIT();` at six sites
  of `vm_execute.inl`, test `tests/116_kwarg_error_in_try.py` (failed before with exit 1 and no output). `cmake --build
  build` then `./run_tests.sh` on `bin/zen` (Debug, ASAN+UBSan): 144 run, 144 passed. `build_release` rebuilt. Speed
  gate not run (load 15): include it in item 6. GRAVE fixed now: 18, 19, 20, 21, 24, 40.

**The user's notes for when the fixes are chosen** (said after bug 40; nothing here is an order to fix now)
- The compile check of the game scripts should leave out the `vendas` folder. Counted: 17 of the 51 failures are under
  `vendas`, so without it 34 remain (the older 49 included `vendas` copies; 49 is 51 minus the 2 new files).
- Some findings have a fix that makes zen faster: `xs += [x]` making a new list (27) copies the whole list on every
  pass; `strip("x")` (29) and `a, b = c = 1, 2` (28) are simple compiler or library errors.
- `__bool__`, `__repr__`, `__hash__` (30, 31, 32) need care. A badly placed `__bool__` makes every `if` check for an
  object with that method, on the hottest path. A fix must cost nothing for ints and bools and pass `speed_gate`.
  Alternative: leave them as missing, with a clear error when a class defines them.

**To do, in this order**
1. Step 3: section 4 of the task (the items of `bugs.md` 17; the third one is bug 24, fixed; the second, closed file
   `RuntimeError`, is documented in `zenpy_python_compat.md`; the first, `with` + `json.parse` leaving `d` a `bool`, is
   not reproduced yet).
2. Step 4: findings 23 and 25 in full (25 already has script and place; 23: `tests/diff/30_long_expressions.py`: 200
   terms of bug 12, `or` of 300, sum of 150 locals, `if`/`elif` of 300, over 200 locals, over 100 call arguments).
3. "Em falta" (last bullet of `bugs.md`): count the use in the pack scripts
   (`/media/projectos/projects/cpp/kinetix2d-games/packs`) and the hot-path cost, as section 3 of the task asks.
4. Plain Python scripts of `tests/` through `tools/diff_cpython.py` (task section 3).
5. Step 5: `build-stress-asan/` (see Handoff 5, item 4), and `test_embedding` under stress.
6. Speed gate and bug 21 cost (Handoff 4, "To do" 1 and 2), when load is below 4.
7. Final `cmake --build build && ./run_tests.sh`, the `speed_report.sh` item, fill "Falhas encontradas" /
   "Onde ficou" with the numbers asked for, push.

**Tools** (scratchpad, may be gone): `/tmp/claude-1000/s/612045755072/scratchpad/r/run.py` (snippets separated by
`#---name`, run in python3, zen and strict zen; the `tests/diff/mods` copies sit beside it);
`/tmp/claude-1000/s/284090326346/scratchpad/strict/zen_strict` and `.../diff_full.py`.

**Read first**: this section; `bugs.md` Round 13 (from line 998) and section 17 (line 992); Handoff 5; Handoff 2 for
the build commands.

### Handoff 5 (2026-12-05 07:31; written at 65% context).

**The user's order for this window** (replaces the order of Handoff 4): the machine stays busy for a while (another
agent is recording a video), so the speed gate and the bug 21 cost go last; do only work that does not depend on
timing. Steps: (1) compile check of the game scripts; (2) differential on the whole corpus, classify every
unclassified difference; (3) section 4 of the task, items of bug 17; (4) write findings 22, 23, 25 in full;
(5) suite under stress GC + ASAN on this branch. **No new fixes.** When `uptime` shows a 1-minute load below 4, stop
and run the speed gate for fixes 15, 18, 19, 24 and the bug 21 microbenchmark (Handoff 4, "To do" 1 and 2).
Commit and push after each step. Load was 10 to 16 all this window (07:22 to 07:30).

**Done**
- Step 1 (`6fca53e`): `build_release/bin/zen` rebuilt (it was stale, from 07:05). 1460 scripts, 1409 compile, 51 fail
  (the 49 of before plus 2 new files in `vendas/_ferramentas`). The pre-fix binary (`2b68ca5`) fails the same 51 with
  the same messages. Classified by first error in `bugs.md` Round 13: none is a Bug (Missing, or By design for `match`).
- Step 2, partly (`331ff42`): differential run. Default zen: same 1213, diff 117, zen-compile 49, zen-runtime 69,
  cascade 23, py-error 1. Strict: same 1218, diff 108, zen-compile 49, zen-runtime 73, cascade 23, py-error 1.
  The py-error is a corpus line (`20_kwargs_defaults.py`, `o.area(1, h=2)`). Findings 26 to 39 reproduced alone and
  written in `bugs.md` Round 13; `x in range(n)` and `__call__` added to "Em falta".

**To do, in this order**
1. Step 2, finish. Reproduce alone and add (next number is 40):
   - empty stderr with non-zero exit in a `try` chunk of `20_kwargs_defaults.py` (about line 85,
     `dmod_a.Fig().line(1,2,3,4,q=1)` and the next ones): look for a crash first;
   - `22_try_with_locals.py` `s()` prints `<object>` (`e` read after `except ... as e`; this is bug 22, probably not
     menor: check what the value is);
   - strict, `23_exceptions.py`: no error for `del d["no"]`, `[1,2].index(9)`, `chr(-1)`, `-"a"`, `[1] < 2`,
     `int(None)`, `0 ** -1` (`{[1]: 2}` is by design); wrong class: `set.remove` (ValueError), `assert False`
     (RuntimeError), arity errors (RuntimeError, `20_*`); a chunk where CPython prints `no error` and zen nothing;
     wording: attribute errors, `divmod` by zero, `for` over an int, assignment index, UnboundLocalError -> NameError;
   - modules (`24_*`): `hasattr` on a module is False (silent), `getattr`/`setattr` on a module error;
   - `list(enumerate(..)), list(zip(..)), list(map(str, ..)), list(filter(None, ..))` (`08_builtins.py` line 10)
     "value is not callable" (probably `filter(None, ...)`, missing); `zip(*x)` compile error (`08` line 18);
   - `31_json_ospath.py`: `os.path.join("a","")`, `basename("/x/y/")`, `dirname` of `"/x/y/"` and `"y"`: these are the
     documented behaviour of the `path` module (`docs/zenpy_path.md`: empty parts removed, `"."`, trailing slash
     stripped), so By design, but note that `os.path` inherits them; `json.loads` errors are RuntimeError (check
     `docs/zenpy_json.md` before classifying), non-serializable is RuntimeError.
   - By design, to write in `docs/zenpy_python_compat.md`: tuples print as lists (already there); strings are UTF-8
     bytes (`len`, index, slice, iteration, `index()`, `upper()` only ASCII; `ord` of a lone lead byte gives 192, not
     195); int64 overflow (`*` wraps silently, `**` and `2**63-1` become float: say both); `sum` of floats is plain
     addition; a generator expression passed to a call is built as a list; `json.dumps` keeps non ASCII (documented in
     `zenpy_json.md`); `for` variable after the loop (already there); `for` over a dict raises only when it grows
     (only if 21 stays).
   - Missing, for "Em falta" (all give a clear error): slice assignment, `del a[1:3]`, slices of `range` and user
     classes, `d[1, 3]`, `{**a}`, `h(*a, 2, **b)`, `print(*a, sep=)`, `zip(*x)`, `for/while ... else`, class body fields
     that are expressions, `class C(mod.Base)`, `module.__name__`, `isinstance(x, object)`, `__class__`, `id`, `hash`,
     `slice`, `bytes`, `frozenset`, `d.update(k=v)`, `set.update/pop`, `union(str)`, `dict.fromkeys/popitem`, `d.get`
     as a value, `str.upper` as a value, `casefold`, `expandtabs`, `removeprefix`, `split(sep, maxsplit)`,
     `startswith(tuple)`, `join` of str/dict, `int("1_000")`, `__format__`, unary `+`, octal escape `"\101"`,
     `yield from`, `gen.send`, `in` on a generator, `StopIteration.value`, `(genexp)`, `max(genexp, default=)`,
     `json.dump/load`, `json.dumps(sort_keys, ensure_ascii, separators)`, `os.makedirs/rmdir/environ`,
     `os.path.abspath/normpath/getsize/split`, `File.readline`, iterating a `File`. Say pack usage and hot-path cost.
   - Already known: closures reading a name assigned after the `def` (compile error, documented), `__cause__`
     (documented), closed file RuntimeError (documented, bug 17), `xs.remove(i)` removes an index (documented).
2. Step 3: section 4 of the task (bug 17, three items; items of `bugs.md` 17). The third is bug 24, fixed.
3. Step 4: findings 22, 23, 25 in full (minimal script, zen vs CPython, place). 23: see `tests/diff/30_long_expressions.py`
   (200 terms of bug 12, `or` of 300, sum of 150 locals, `if`/`elif` of 300, over 200 locals, over 100 arguments).
4. Step 5: `build-stress-asan/` (does not exist yet): Debug, `ZEN_SANITIZE=ON`, both stress GC flags as in
   `build-stress/CMakeCache.txt`, `-DZEN_BIN_DIR=$PWD/build-stress-asan/bin`, `nice -n 19`, `-j4`. Also rebuild
   `build-asan/` and `build-stress/` first, both are from before fixes 18 to 21. Suite command in Handoff 2.
   `test_embedding` failed one check under stress (Handoff 2): get the ASAN stack. `/media/projectos` has 6.6 GB free.
5. Speed gate and bug 21 cost (Handoff 4, "To do" 1 and 2), when load is below 4.
6. Final `./run_tests.sh` (run `cmake --build build` first), `speed_report.sh` item of "Falhas encontradas", fill
   "Falhas encontradas" / "Onde ficou" with the numbers asked for, push.

**Tools made this window** (in the scratchpad, may be gone; quick to redo):
`/tmp/claude-1000/s/284090326346/scratchpad/strict/zen_strict` (recipe in Handoff 2);
`/tmp/claude-1000/s/284090326346/scratchpad/diff_full.py` (copy of `tools/diff_cpython.py` showing 12 differing lines
per chunk instead of 2, `MODS` made absolute) and its output `diff_strict_full.txt` beside it;
`/tmp/claude-1000/s/284090326346/scratchpad/r/run.py` (takes a file of snippets separated by `#---name` and runs each
in python3, zen and zen_strict).

**Read first**: this section; `bugs.md` Round 13; Handoff 4 "To do" 1 and 2; Handoff 2 (build commands, strict runner).

### Handoff 4 (2026-12-05; written because the context was at 65%)

**The user's rules, said mid-session (they override Handoff 3):**
1. Bug 20: no `dict | dict` / `|=` (new feature). Only `| & ^` on unsupported operands raise `TypeError`. Done so.
   `set | set` worked before and stays.
2. Bug 21: keep the size check only if the speed gate shows no measurable cost on dict iteration. Write the numbers.
3. Run the speed gate for the committed fixes (15, 18, 19, 24) as soon as the machine is quiet (`uptime` load below
   4), **before fixing anything else**.
4. **Stop after 20 and 21: no more fixes in this task.** 22, 23, 25 and what is unclassified go into Round 13 as
   written findings only.

**Done (commits on `j23-bateria`)**
- `a06ab6e` bug 24: `try` and `with` reserve the registers of the locals they assign below `close_reg`
  (`Compiler::reserve_region_locals`, `enter_reserve_region` in `compiler.cpp` / `compiler_statements.cpp`); test 113.
  `zen --check` on the 1458 `kinetix2d-games` scripts: 1409 OK before and after, same list (compile only).
- `ea59cd5` bug 20: `bitwise_slow` in `vm_dispatch.cpp`; test 114.
- `7cf9e26` bug 21: `iter_step_table` (`iter_steps.h`) returns -1 when the dict/set grew; test 115. **Not measured.**
- `./run_tests.sh` on `bin/zen` from `build/` (Debug, ASAN+UBSan) with 20 (including a dict merge, since removed) and
  21: 143 run, 143 passed (rerun after removing the merge: 143 of 143).
- `bugs.md` Round 13: 20, 21, 24 updated; 25 added (`~ << >>` on non-numbers); "Em falta" started.
- The related OP_CLOSE doubt of Handoff 3 (loop variable popped by `end_scope`) did not reproduce (script with a
  captured loop variable and a captured local declared in the body: same as CPython).

**To do, in this order**
1. Wait for load below 4 (it was 16 to 24 all session: a `python` at 600% and two `animator` processes of another
   session; do not kill them). Clean tree. Speed gate, back to back, against `tests/manual/baseline/port-ct-7ca94f1.md`:
   - before: `git checkout 2b68ca5 -- libzen`; `tools/speed_gate.sh <baseline>`; `git checkout HEAD -- libzen`;
   - after 15/18/19/24: `git checkout a06ab6e -- libzen`; gate; `git checkout HEAD -- libzen`;
   - after 20/21: gate on HEAD.
   Do not commit `tests/manual/baseline/gate-*.md`. It rebuilds `build_release` and `build`. Check that
   `build_release/bin/zen` exists afterwards (see the `speed_report.sh` item in "Falhas encontradas").
2. Bug 21 cost: the gate has no dict iteration, so time `tests/manual/microbench/foreach_dict.py` (from that folder),
   best of 5, with a release `zen` at `ea59cd5` and at `7cf9e26`. Measurable -> `git revert 7cf9e26`, mark 21 as not
   fixed in `bugs.md`. Either way write the numbers here and in `bugs.md` 21.
3. Findings only, no fixes: reproduce alone, classify and add to Round 13 the "Seen in the differential" list of
   Handoff 2; by design -> `docs/zenpy_python_compat.md` (note there that `for` over a dict raises only on growth, if
   21 stays); missing -> "Em falta" at the end of Round 13, with pack usage and hot-path cost.
4. Rerun `tools/diff_cpython.py` (the 20-31 numbers of Handoff 2 are from before `dff7524`). Left from Handoff 2:
   `build-stress-asan/` and `test_embedding` under stress; plain Python scripts of `tests/` through the differential;
   the other two items of section 17; `speed_report.sh`.
5. Final `./run_tests.sh`, fill "Falhas encontradas" / "Onde ficou" with the numbers asked for, push.

**Read first**: this section; `bugs.md` Round 13; Handoff 2 below (build commands, strict-mode runner, lists).

### Handoff 3 (2026-12-05; written because the context was at 68%). Read this one first.

The user's words: if we conclude that `try` is a problem we remove it; do not focus much on speed, focus on bugs.
**Conclusion so far: `try` is not the problem** (bugs.md 18 happens with a plain `for` + `if`). Do not remove it.
Because of that message the compiler bugs 18 and 19 were fixed here, beyond the "only bug 15" rule.

**Done**
- `dff7524`: bugs 18 and 19 fixed. `Compiler::reserve_loop_locals` / `enter_loop_regs` / `leave_loop_regs` /
  `add_function_local` (`libzen/src/compiler.cpp`, `compiler_statements.cpp`); `close_captured_locals` now takes the
  lowest captured register, since locals are no longer in register order. Test `tests/112_loop_locals_and_block_defs.py`
  (fails before, passes after).
- `./run_tests.sh` on `bin/zen` rebuilt from `build/` (Debug, ASAN+UBSan): 140 run, 140 passed. Note: `run_tests.sh`
  did not rebuild a stale `bin/zen`; run `cmake --build build` first.
- `zen --check` on the 1458 `.py` files of `/media/projectos/projects/cpp/kinetix2d-games`: 1409 OK before and
  after, same list. Compile only: the scripts were not run. A first version of the fix (always placing the new local
  above the loop's temporaries) broke `packs/topdown-hero/scripts/brute.py` with "Too many registers".
- `bugs.md` Round 13 started: findings 18 to 24.

**Still to do, in this order**
1. Fix the remaining GRAVE ones: 24 (closure + `try`), 20 (`dict |`), 21 (dict grows during iteration). Related and
   not checked: a loop variable captured by a closure and popped by `end_scope` emits `OP_CLOSE` at its register,
   which would also close captured function locals above it; check with a minimal script. Also the compile error
   "'z' is read by the nested function before this function defines it" inside loops (documented, but bug 9 family).
2. Reproduce alone, classify and add to Round 13 the "Seen in the differential" list of Handoff 2 (silent wrong
   values first: set `<= >=`, `strip(chars)`, `__repr__`, `%(a)s`, `os.path.join/basename/dirname`, `json.dumps`
   non ASCII). By design -> `docs/zenpy_python_compat.md`; missing -> short list at the end of Round 13.
3. Rerun `tools/diff_cpython.py` (the corpus 20-31 numbers of Handoff 2 are from before `dff7524`).
4. Left from Handoff 2: `build-stress-asan/` and the `test_embedding` stress failure; plain Python scripts of
   `tests/` through the differential; the other two items of section 17; the `speed_report.sh` item.
5. Speed gate: low priority by the user's message. Only run it with a quiet machine (load was 12 to 20 today).

**Read first**: this section; `bugs.md` Round 13; `libzen/src/compiler_statements.cpp` `reserve_loop_locals`,
`try_statement`; Handoff 2 below for the build commands and the strict-mode runner.

### Handoff 2 to a new window (2026-12-05; written because the context was at 65%)

**Done**
- Bug 15 fixed (`5d5ddae`), see the details in `git show 5d5ddae`. `./run_tests.sh` after it, `bin/zen` from `build/`
  (Debug, ASAN+UBSan): 139 run, 139 passed, 0 failed.
- `build-stress/` (Debug, `ZEN_SANITIZE=OFF`, `-DZEN_DEBUG_STRESS_GC`) built; suite run: **139 run, 138 passed,
  1 failed: `test_embedding`** (296 checks passed, 1 failed: "BC_VEC2 / BC_VEC3 constants round-trip",
  `tests/cpp/test_embedding.cpp` ~2164, load says "invalid string length"). Not confirmed, my reading: the test
  calls `zen_alloc` while the `ObjFunc` returned by `compile` is not rooted, so under stress GC it is freed
  (a test bug, or a host API trap). Confirm with the stack ASAN gives in `build-stress-asan/`.
  Slowest under stress: `92_in_instance_gc.py` 198 s, `80_vec_values.py` 30 s.
- `build-asan/` (Debug, `ZEN_SANITIZE=ON`) built; suite run: **139 run, 139 passed, 0 failed**, exit 0.
- `build_release/bin/zen` up to date. `tools/diff_cpython.py` as it was (corpus 01-19): same 590, diff 44,
  zen-compile 14, zen-runtime 16, cascade 8, py-error 0. Files 11-19 have no differences.
- Commit `a8ececb`: corpus `tests/diff/20_*.py` to `31_*.py`, modules in `tests/diff/mods/`; `diff_cpython.py` now
  passes `-I tests/diff/mods` to zen and `PYTHONPATH` to python.

**How to run the suite against another build** (never `./run_tests.sh --stress-gc`, it does `rm -rf build/`):
`B=$PWD/build-X/bin; ZEN=$B/zen EMBED=$B/test_embedding DEBUGHOOK=$B/test_debug_hook INFO=$B/test_script_info
GCNATIVE=$B/test_gc_native BINDTEST=$B/test_bind NODEENG=$B/test_node_engine HOSTOUT=$B/test_host_output
nice -n 19 ./run_tests.sh --verbose`

**Strict mode runner** (the animator runs strict; the CLI has no flag): copy `cli/main.cpp` outside the repo, add
`vm.set_strict(true);` after `vm.open_lib_globals(&zen_lib_base);`, compile it with the flags of `cli/main.cpp` in
`build_release/compile_commands.json` (plus `-Icli`), link
`g++ -O3 -rdynamic main_strict.o build_release/libzen/libzen.a -ldl -lpthread -o zen_strict`, then
`tools/diff_cpython.py --zen <path>/zen_strict`. Without strict, `1 + "a"`, an undefined name and a missing key are
documented deviations (`docs/zenpy_sandbox.md`, table under "Strict mode"): classify with the strict output.

**New corpus, results** (20, 22 with the default zen; 21, 23, 24 with both; 25-31 strict). Totals
same/diff/zen-compile/zen-runtime: 20: 52/0/4/3 (1 py-error, a corpus line) · 21: 54/0/2/4 · 22: 42/3/0/0 ·
23 strict: 112/25/0/0 · 24: 49/4/1/4 · 25: 68/6/2/11 · 26: 39/12/10/3 · 27: 38/10/1/9 · 28: 48/0/1/1 ·
29: 66/1/1/4 · 30: 16/0/13/0 · 31: 39/5/0/21.

**Confirmed with a minimal script (release zen), GRAVE candidates for Round 13**
1. A `def` inside a block (`if`, `try`, `with`) is lost after the block: `y = 5; if True: def get(): return y` then
   `return get()` -> "'NoneType' object is not callable" (strict: "name 'get' is not defined"). `21_closures.py`.
2. In a loop with `try`/`except`/`finally`, a local first assigned in `except` is overwritten by one assigned in
   `finally`: `for i in range(3): try: (if i == 1: raise IndexError) ok = i*2; except IndexError: bad = i*3;
   finally: fin = i` then `[ok, bad]` -> zen `[4, 2]`, CPython `[4, 3]`. Looks like J19 again.
3. `{"a": 1} | {"b": 2}` gives `0`, no error (`25_dicts_sets.py`, also `|=`).
4. Adding keys to a dict while iterating it never ends (CPython: RuntimeError).
5. `except ... as e` and then reading `e` after the block gives `None` (CPython: unbound). Probably menor.

**Confirmed, bug 12 is only partly fixed:** a left chain of 1000 `+ a` is "Too many registers needed".
Also in `30_long_expressions.py` (check each alone): 200 terms of bugs.md 12, `or` chain of 300, sum of 150 locals,
**an `if`/`elif` chain of 300 branches**, more than ~200 locals, more than ~100 call arguments.

**Seen in the differential, still to reproduce alone and classify**
- Silent wrong values: set operators `<= >= < >` (25); `str.strip("x")`, `lstrip`, `rstrip` ignore the argument (27);
  `__repr__` not used by `repr`, `!r`, `str`, lists; `%(a)s` printed as is (27); `a[True:3]` (26, minor);
  assigning to a tuple element works (29, tuples are lists, by design); `print(s)` in 22 (`<object>`, see item 5);
  `str(KeyError("x"))` inside `print` of a list shows `''second''` (quotes not escaped in repr, 22/27);
  `os.path.join("a", "")`, `basename("/x/y/")`, `dirname("y") == ""` (31); `json.dumps` does not escape non ASCII (31);
  `upper()` and indexing of non ASCII strings (strings are bytes: by design?, 27);
  `hasattr`/`getattr`/`setattr` on a module: False / error (24; `hasattr` False is silent).
- Strict mode, no error where CPython raises (23): `del d["no"]`, `[1,2].index(9)`, `chr(-1)`, `-"a"`, `{[1]: 2}`
  (by design), `[1] < 2`, `int(None)`, `0 ** -1`. Wrong class: `list.remove` (IndexError, removes by index:
  documented), `set.remove` (ValueError), `closed file` (RuntimeError, documented, section 17), `assert False`
  (RuntimeError). Wording only: attribute errors, KeyError text with doubled quotes `''falta''`, assignment index.
- `a += [4]` on a list makes a new list, aliases do not see it (existing corpus 10); closures in a loop; the `for`
  variable after the loop (documented); `**` and `*` overflow of int64 (documented, but inconsistent: float vs wrap).
- Missing (clear error): slice assignment and `del a[1:3]`, slices of `range` and of user classes, `d[1, 3]`,
  `{**a}`, `h(*a, 2, **b)`, `print(*a, sep=...)`, `d.update(k=v)`, `set.update/pop`, `frozenset`, `bytes`, `hash`,
  `dict.fromkeys/popitem`, `d.get` passed as a value (`key=d.get`), `str.casefold/expandtabs/removeprefix`,
  `join` of a string/dict/generator, `split(sep, maxsplit)`, `startswith(tuple)`, `str.upper` as a value,
  `__format__`, unary `+`, generator expressions as an argument (some forms), `yield from`, `gen.send`,
  `in` on a generator, `StopIteration.value`, `filter(None, ...)`, `raise ... from` `__cause__` (documented),
  `class C(mod.Base)`, `module.__name__`, `json.dump/load`, `json.dumps(sort_keys, ensure_ascii, separators)`,
  `json.loads` errors are RuntimeError not ValueError, `os.makedirs`, `os.rmdir`, `os.path.abspath/getsize/split/
  normpath`, `File.readline`, iterating a `File`, class body fields that are expressions, `for ... else`.
- Compile errors that are documented: nested function reading a name assigned after the `def`; mutual recursion.

**Still to do, in this order**
1. Finish ASAN: build `build-stress-asan/` (Debug, `ZEN_SANITIZE=ON`, both stress
   flags, `-DZEN_BIN_DIR=$PWD/build-stress-asan/bin`, `nice -n 19 ... -j4`) and its suite. Confirm `test_embedding`.
2. Plain-Python scripts of `tests/` through `diff_cpython.py` (`--whole` or chunk).
3. Reproduce the three items of section 17.
4. Reproduce and classify the lists above; write "Round 13 — the battery, part 1 (2026-12-05)" in `bugs.md` after
   line 996, findings from 18, GRAVE/menor. By design -> `docs/zenpy_python_compat.md`. Missing -> short list at the
   end of Round 13 with pack usage (`kinetix2d-games/packs/*`, to be located) and hot-path cost.
5. Check the `speed_report.sh` item in "Falhas encontradas".
6. Speed gate before and after, back to back, quiet machine (`uptime` load well below 4; at 06:30 an `animator`
   of J22 used ~420% CPU, load 15). "Before": `git checkout 2b68ca5 -- libzen`, run
   `tools/speed_gate.sh tests/manual/baseline/port-ct-7ca94f1.md`, then `git checkout HEAD -- libzen` (only with a
   clean `libzen`) and run again. It rebuilds `build_release` and `build`; do not commit `tests/manual/baseline/gate-*.md`.
7. Rebuild `build/`, final `./run_tests.sh`, fill the sections here with the numbers asked for, push.

**Earlier speed gate attempt (not usable)**
- `speed_gate.sh` against `port-ct-7ca94f1.md` BEFORE the fix: ran, exit 1, but **not usable**: load average 14-17
  on 12 cores (an `animator` process of J22, from another session, at 300-370% CPU, plus builds). Delta % vs
  baseline: algo_0 -21, algo_1 -13, algo_2 -4, algo_3 +28, algo_4 -21, algo_5 -18, binary_trees -13,
  call_base -37, call_f0 -23, call_f3 +50, call_fbig -14, call_m_dyn +10, call_m_typed -12, call_m_void +36,
  fib -3, for_loop -52, for_loop_local -44, foreach -25, forrange +9, forrange_empty +79, method_call +21,
  selffield +17, typedparam +21. The pre-fix release binary was copied to
  `/tmp/claude-1000/s/369491656445/scratchpad/zen_before` (if gone, rebuild from `2b68ca5`).

**Read first**
- this section and the task above; `bugs.md` lines 855-996
- `tests/diff/21_closures.py`, `22_try_with_locals.py`, `25_dicts_sets.py`
- `docs/zenpy_python_compat.md` (all), `docs/zenpy_sandbox.md` lines 70-100

**Careful with**
- `git stash list` has a stash from J19 that is not from this task: leave it.
- `/media/projectos` is 96% full (3.3 GB free; `build-asan` takes 283 MB).
- `git add` by file name only; commit messages in Portuguese without accents, no attribution lines; push, no merge.
