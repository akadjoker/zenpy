# J30 (zenpy): speed, faster than Lua where it loses today

Starts after J29 is merged into `main`. Branch `j30-velocidade` from `origin/main`. Work in
`/media/projectos/projects/cpp/zenpy`. One agent (Sonnet). Claude reviews and merges.

**Why.** Many projects depend on zenpy (the animator, coco, prisma3d, the packs) and it loses on speed where it
should not. `bench/vs_python_lua.md` (J24): zen is slower than Lua on 7 of 9 programs (1.09x to 1.48x) and 2.3x slower
than CPython on `strings`; it uses 2 to 9 times Lua's peak memory.

**The goal.** zen at or below Lua (`zen/lua <= 1.0`) on `loops`, `calls`, `closures`, `pack_field`, `pack_tiles`,
and at or below CPython on `strings`; `alloc` as close to Lua as the GC work allows. Same results on every test.

## 0. What the profile already shows (Claude, `perf`, release build of `4d14cfc`)
`perf` works now (`perf_event_paranoid` lowered). Release build, `perf record -F 4000 -g`, by function:

| program | `execute_plain` | `gc_collect` | other |
|---|---:|---:|---|
| loops | 98.8% | | |
| calls | 99.0% | | |
| closures | 83.8% | 4.1% | |
| pack_field | 82.7% | 3.7% | |
| pack_tiles | 83.2% | | `map_get` 2.8% |
| alloc | 33.0% | 31.9% | `array_push_slow` 4.3%, `free_obj` 3.7%, `map_set` 3.6% |
| strings | 21.4% | 25.9% | `free_obj` 7.5%, `memcmp` 4.7%, `new_string_concat` 4.2%, `arena_free` 4.2%, `memmove` 4.0%, `__printf_buffer` 3.8%, `create_string` 2.1% |

And `zen --dis-only bench/py/loops.py`: the inner loop is 18 instructions where Lua 5.4 uses about 11, because every
constant goes through a register first:
```
LOADI R[6] = 7        MUL R[7] = R[5] * R[6]
LOADI R[9] = 3        IDIV R[10] = R[5] // R[9]
LOADI R[11] = 11      MOD R[12] = R[10] % R[11]
LOADK R[14] = K[2]    MOD R[0] = R[13] % R[14]
LOADI R[15] = 2       MOD R[16] = R[5] % R[15]
LOADK R[18] = K[3]    ADD_AUG R[1] = R[1] += R[18]
```

## 1. Constant operands (first: the biggest and the most certain)
- Arithmetic with a constant operand in the instruction, as Lua 5.4 does (`ADDI`, `ADDK`, `SUBK`, `MULK`, `MODK`,
  `IDIVK`, `DIVK`, `POWK`, the bitwise ones if the profile asks): an immediate for small ints, a `K` index for the
  rest (big ints and floats). Both operand orders where the operation needs it (`7 * i` and `i * 7`; `k - x` is not
  `x - k`). Compare with a constant (`EQI` exists: check `LT/LE/GT/GE` with immediates and `K`).
- `x += k` on a local: the same instruction as `x = x + k` when the local is not a list (look at why `ADD_AUG` is
  emitted and what it costs against `ADD`).
- The slow paths (a non-number operand, overflow, a user `__add__`) stay as they are: the fast case is the int/float
  test inline, the rest goes to the same slow function as today.
- New opcodes go in the computed goto table and in the switch form (the `static_assert` checks it) and in the
  disassembler. Serialized bytecode (`load_bytecode_buffer`, `--dump`) gets its version bumped.
- Measure: `--dis-only` of `loops.py` before and after (instruction count per iteration in the report), then the
  table.

## 2. The GC (a third of `alloc` and `strings`)
Profile first, then change. Write in the log: collections per run, time in mark vs sweep, objects swept per collection,
bytes per object kind, for `alloc` and `strings`.
- **Interning:** find out which strings are interned at creation (`create_string`, `new_string_concat`, slices,
  `str()`, f-strings) and what the `memcmp` is. Strings made at run time (concatenation, formatting, slices, `join`,
  `split`) usually need not be interned; identifiers, literals and attribute names do. If code compares interned
  strings by pointer, find every such place before changing anything, and keep it correct.
- **Sweep and free:** `free_obj` + `arena_free` cost more than the allocation. Look at the sweep loop (linked list),
  the per-object free path, and whether short strings can live in the arena with a cheaper free.
- **Threshold:** `kGCDefaultMinThreshold` 8 MB, grow factor 2. Measure 2 or 3 settings on `alloc` and `strings`, and
  their peak memory; memory matters as much as time here (Lua uses 2-9x less).
- Do not change the GC design (no generational, no incremental) in this task. If the profile says that is the only
  way, write it with the numbers and stop that item.

## 3. Strings and numbers
- `str(int)`, `str(float)` and f-string formatting go through `printf` (`__printf_buffer` 3.8%). A direct integer to
  text path (no `printf`) for ints; floats keep the exact current output (`repr` rules), only faster if the profile
  shows it.
- `acc += "x"` in a loop: check whether it copies the whole string each time; CPython makes it amortised. Only if it
  shows in the profile.

## 4. Calls to builtins and modules (what the profile of `pack_field`/`pack_tiles` shows)
`max(0, min(4, i))`, `int(math.floor(x))`, `math.sqrt(x)` are 20-50% slower than in Lua (`bench/vs_python_lua.md`,
the table at the end). Use `perf annotate` / the opcode mix of the two pack programs to find the cost (global lookup,
attribute on a module, argument passing to a native) and fix what pays.

## How to measure, what is kept
- Before any change: `tools/speed_gate.sh` (baseline) and `bench/run_vs.sh build_release/bin/zen` into the log.
- Each change alone, A/B against the binary before it (keep a copy of the binary), interleaved runs, best of 5, load
  below 4. Kept if it gains at least 3% on some program and loses no more than 1% on any other. Every change, kept or
  reverted, goes in the report table with its numbers.
- `perf record`/`perf annotate` for every item before touching code; the profile goes in the log, short.
- After each section: `tools/speed_gate.sh` and `bench/run_vs.sh`; the final table replaces nothing in
  `bench/vs_python_lua.md`: add a new dated section under the J24 one.

## Tests and gates
- After each kept change: `tests/run_tests.sh` in release. New opcodes need a test that hits each one with ints,
  floats, big ints, a non-number (the error) and a user class with the dunder method, checked against CPython with
  `tools/diff_cpython.py`.
- Once at the end: `run_tests.sh` in `bin/zen` (ASAN+UBSan), `--stress-gc`, and `--switch-dispatch` (the WebAssembly
  form; measure it too and write the numbers).
- `test_embedding` once in stress GC at the end (the animator embeds zen).

## Rules
- Speed first, but the Python that people know gives the right result: a change that makes any test differ from
  CPython is not kept.
- Code comments: almost none, in English, only where something critical is not obvious from the code. No Portuguese
  anywhere in code.
- No Co-Authored-By or any Claude attribution in commits.
- Build only what changed (`nice -n 19`, `-j4`); never while the load is above 4 or another `speed_gate` runs: wait.
  Each run stays under a 4 GB RAM ceiling: `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 <command>`.
- `git add` by file name only. Commit messages in Portuguese without accents. Push the branch, do not merge.
- Commit only finished chunks (a kept change that builds and passes its tests), never just to record progress. Keep a
  running log in `tarefas/J30/log.md` (done, found, next), updated as you go: a new window resumes from it. At about
  80% of your context, update the log and stop; commit the log then (with the chunk, if one is finished) and push.
- Nothing worked around in silence: anything that fails goes into "Falhas encontradas" and `bugs.md`.
- Report in Portuguese in `tarefas/J30/report.md`: the tables (baseline, each change, final against Lua and CPython),
  instructions per iteration of `loops` before and after, what is next.

## Falhas encontradas

Em `bugs.md`, Round 16: 104 a 118 e 120 a 122 corrigidas; 119 por corrigir (metodo de builtin como valor).

## Onde ficou

2026-12-05, first window: branch created, baseline measured, section 1 analysed and designed. No code changed yet.
**The next window reads `tarefas/J30/log.md`** (baseline table, design, files and lines, next steps in order).

2026-12-05, second window: the user put **strings first** (zen <= Lua on `strings` too, five items and peak memory per
change), before section 1. Profile and code reading done, still no source changed. **The next window reads
`tarefas/J30/log.md` from the top** (the five items, what perf confirmed, files and lines, next steps).

2026-12-05, third window: strings done (items 1, 2, 3, 4 f-strings, 5): `strings` 0.396 s, 0.87x CPython, 0.56x Lua.
`+` chains, sections 1 to 4 and the final gates to do. Report so far in `tarefas/J30/report.md`; state in
`tarefas/J30/log.md`.

2026-12-05, sixth window: section 1 done (`ac579b7`; `loops` 17/16 -> 11/10 instructions per iteration, zen/lua 0.98),
sort cost of bug 116 removed (`0849a37`). `objects` +5.7% cycles against the previous binary (interpreter layout, in
the report). Sections 2, 3, 4, the `+` chains and the final gates to do.

2026-12-05, eighth window: section 2 (GC) done: newborn repaint removed (`cf6dc79`, `strings` -7%) and arena prefetch
(`22d386e`, `alloc` -5%); bug 122; threshold left at 8 MB / 2.0; the `alloc` peak is GC phase. Sections 3, 4 and the
final gates to do.

2026-12-06, ninth window: J30 closed. Final table and the `switch` form in `tarefas/J30/report.md` ("Fecho da J30") and
`bench/vs_python_lua.md`. Section 4 module path skipped by the user.
