# J32 (zenpy): speed where games run, and the interpreter core where zen loses to Lua (calls, pack_field, pack_tiles)

Branch `j32-velocidade` from `origin/main` after J33 is merged (it is, 00c84b2). Work in `/media/projectos/projects/cpp/zenpy`. One agent.
Claude reviews and merges.

**Why.** J30's final table (`tarefas/J30/report.md`, "Fecho da J30"): zen/Lua is 1.10 on `calls`, 1.25 on
`pack_field`, 1.26 on `pack_tiles`, 1.22 on `alloc`. In the three first, 85% of the time is the interpreter itself and
the natives weigh 2-3% each, so the gap is in the bytecode and in the dispatch, not in the library.

**The goal.** zen/Lua <= 1.0 on `calls`, `pack_field` and `pack_tiles`, with the same results on every test. `alloc`
is not in this task (what is left there needs a generational GC).

## 0. First: give back what J33 cost
J33 (merged at 00c84b2) left up to +1.8% in instructions: `call_m_dyn` +1.8%, `call_base` +1.7%, `for_loop_local` +1.1%
(counted against a binary of the commit before J33). The cause found: one extra instruction per iteration in the
`OP_ADDI` handler, appearing between `dae2e80` and `66fdf80` (keyword arguments to natives, 65), a register allocation
shift in `execute()`, not a new check. Compare the `OP_ADDI` (and call) assembly of the two commits, find what moved it,
and bring every program back under +1% against the pre-J33 base before any other change. Keep J33's behaviour.

## 1. Games first
Read `tarefas/J31_jogos.md` (what the 187 prisma3d game scripts run per frame). Build `bench/py/game_frame.py` and
its Lua twin first, add them to `run_vs.sh` and the speed gate; `game_frame` is the first target, next to `calls`.
Then, in order: compare-with-constant opcodes and `and`/`or` targeting, `math.f()` as a guarded direct native call,
`.x/.y/.z` on vector values, `Vec3(...)` without a call frame. Power-of-two `%`/`//` last (8 uses in all the games).
Also: comparison with a constant outside int8, if the profile shows it.

## 2. Look before changing
- For `calls`, `pack_field` and `pack_tiles`: the hot loops in `zen --dis-only` next to `luac -l` of the Lua version
  (`bench/lua/`). Count the instructions per iteration on each side and write the table in the report.
- `perf annotate` of `execute_plain` on each: which handlers take the time, and whether it is the work, the dispatch, the
  type checks or the memory reads.
- From those two, the list of changes worth trying, each with the reason. Typical candidates, only if the numbers point
  there: the call sequence (frame setup, argument copy, `return`), field reads and writes on instances (inline caches,
  slot layout), `GETFIELD`/`SETFIELD` + arithmetic fusions, `for range` loops, tuple/list indexing with an int,
  global and module lookups.

## 3. Change, measure, keep or drop
- One change at a time, A/B against the binary before it: interleaved runs, best of 11, by cycles and instructions
  (`perf stat`), load < 3 (wait for it; do not measure above it).
- **Keeps** if it gains 3% or more in cycles on a target program and no program loses more than 1% in instructions or
  more than 3% in cycles. A change that fails goes to `tarefas/J32/<name>.patch` with its numbers, like J30 did.
- The bytecode version goes up when the format changes. `docs/zenpy_base.md` follows every change of opcodes.

## Gates
- Release and ASAN 100% of the tests; GC stress complete on the final state; `tools/speed_gate.sh` against
  `tests/manual/baseline/j30-base.md` (write a `j32-base.md` from the start of the branch first).
- The final table (`bench/run_vs.sh`) in the report and in `bench/vs_python_lua.md`.
- After merge, Claude bumps zenpy in the animator and in coco.

## Rules
- Speed first (`zenpy` is not changing language): nothing that costs speed in a hot path; correctness fixes in slow paths.
- No `std` in new code. Code comments: almost none, in English. No Portuguese in code.
- No new build folders, no copies of the repository, no worktrees.
- No Co-Authored-By or any Claude attribution in commits. `git add` by file name only. Push the branch, do not merge.
- Every build, test and measured run under `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.
- Keep `tarefas/J32/log.md` (done, found, next). Commit finished chunks only. At about 80% of context, update the log,
  commit it, push and stop.
- Fix any bug you find on the way, with a test. Every change passes the full CPython differential: speed never buys a wrong result.
- Report in Portuguese in `tarefas/J32/report.md`, with the tables.
