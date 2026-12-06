# J31 (zenpy): the interpreter core, where zen still loses to Lua (calls, pack_field, pack_tiles), and the bugs J30 left

Branch `j31-nucleo` from `origin/main` (J30 is merged). Work in `/media/projectos/projects/cpp/zenpy`. One agent.
Claude reviews and merges.

**Why.** J30's final table (`tarefas/J30/report.md`, "Fecho da J30"): zen/Lua is 1.10 on `calls`, 1.25 on
`pack_field`, 1.26 on `pack_tiles`, 1.22 on `alloc`. In the three first, 85% of the time is the interpreter itself and
the natives weigh 2-3% each, so the gap is in the bytecode and in the dispatch, not in the library.

**The goal.** zen/Lua <= 1.0 on `calls`, `pack_field` and `pack_tiles`, with the same results on every test. `alloc`
is not in this task (what is left there needs a generational GC).

## 0. Bugs first (each with a test, checked with `tools/diff_cpython.py`)
- 119: a builtin method as a value (`f = xs.append; f(1)`) must work as in CPython.
- `del obj.x` must compile and behave as CPython (including `AttributeError` on a missing attribute).
- `"abc".split("")` must raise `ValueError: empty separator`, as CPython does.
- Comparison with a constant outside int8 (`x > 1000`, `x == 70000`) without the `LOADI` + compare pair, if the profile
  of section 1 shows it in a hot loop; otherwise write why it was left.

## 1. Look before changing
- For `calls`, `pack_field` and `pack_tiles`: the hot loops in `zen --dis-only` next to `luac -l` of the Lua version
  (`bench/lua/`). Count the instructions per iteration on each side and write the table in the report.
- `perf annotate` of `execute_plain` on each: which handlers take the time, and whether it is the work, the dispatch, the
  type checks or the memory reads.
- From those two, the list of changes worth trying, each with the reason. Typical candidates, only if the numbers point
  there: the call sequence (frame setup, argument copy, `return`), field reads and writes on instances (inline caches,
  slot layout), `GETFIELD`/`SETFIELD` + arithmetic fusions, `for range` loops, tuple/list indexing with an int,
  global and module lookups.

## 2. Change, measure, keep or drop
- One change at a time, A/B against the binary before it: interleaved runs, best of 11, by cycles and instructions
  (`perf stat`), load < 3 (wait for it; do not measure above it).
- **Keeps** if it gains 3% or more in cycles on a target program and no program loses more than 1% in instructions or
  more than 3% in cycles. A change that fails goes to `tarefas/J31/<name>.patch` with its numbers, like J30 did.
- The bytecode version goes up when the format changes. `docs/zenpy_base.md` follows every change of opcodes.

## Gates
- Release and ASAN 100% of the tests; GC stress complete on the final state; `tools/speed_gate.sh` against
  `tests/manual/baseline/j30-base.md` (write a `j31-base.md` from the start of the branch first).
- The final table (`bench/run_vs.sh`) in the report and in `bench/vs_python_lua.md`.
- After merge, Claude bumps zenpy in the animator and in coco.

## Rules
- Speed first (`zenpy` is not changing language): nothing that costs speed in a hot path; correctness fixes in slow paths.
- No `std` in new code. Code comments: almost none, in English. No Portuguese in code.
- No new build folders, no copies of the repository, no worktrees.
- No Co-Authored-By or any Claude attribution in commits. `git add` by file name only. Push the branch, do not merge.
- Every build, test and measured run under `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.
- Keep `tarefas/J31/log.md` (done, found, next). Commit finished chunks only. At about 80% of context, update the log,
  commit it, push and stop.
- Fix any bug you find on the way, with a test.
- Report in Portuguese in `tarefas/J31/report.md`, with the tables.
