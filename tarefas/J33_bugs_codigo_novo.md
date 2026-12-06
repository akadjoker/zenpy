# J33 (zenpy): the bugs new game code hits

Branch `j33-bugs` from `origin/main` (J31 is merged, 13d7c95). Work in `/media/projectos/projects/cpp/zenpy`. One agent.
Claude reviews and merges. Runs **before** J32 (speed): the user, 2026-12-06: "a prioridade é estar bug free", and zenpy
is the project most others depend on (animator, coco, prisma3d, the packs).

**Why.** J31 fixed what the 201 prisma3d game scripts reach and left the rest because "no script of the corpus uses it".
That corpus was written by hand. The next games, the packs and the animator scripts are written by people and by models
that write ordinary Python: `super().__init__()`, keyword arguments, `__eq__`/`__hash__` on a grid cell, `grid[x, y]`,
long formulas, callbacks in loops. Each of these must work as in CPython or fail with a clear error, never give a wrong
value in silence.

## 1. A second corpus: the animator scripts
- `tools/game_corpus.sh` also compiles `/media/projectos/projects/cpp/kinetix2d-games/packs/*/scripts/*.py` (read only;
  skipped when absent). Today 840 of 847 compile; the 7 others are CPython scripts (PIL, numpy, `b''`): skip a file
  whose first 40 lines import `PIL`, `numpy` or `struct`-on-bytes, and print how many were skipped.
- Both corpora stay at 100% after every chunk.

## 2. Fix (each with a test shaped like game code, the same as CPython in `tools/diff_cpython.py`)
- **78** `super().__init__(...)` and `super().method()` in a class that inherits from an engine (native) class.
- **65** keyword arguments to a native function or method: accepted where the native names its parameters, otherwise a
  `TypeError` that names the argument. Never ignored.
- **`a[x, y]`** a tuple as subscript (`grid[x, y] = v`, `d[x, y]`), read and write: today "Expected ']' after subscript".
- **12/23** "Too many registers needed": a formula as long as a game writes (40 terms, nested calls) compiles.
- **9** closures built in a loop see the variable as CPython does (late binding), and **123** the targets of
  `for a, b in ...` live after the loop.
- **31** `__bool__`/`__len__` in `if obj:`; **32** `__hash__`/`__eq__` for dict and set keys. Only on the slow path: an
  instance of a class without those methods costs what it costs today (check with the speed gate).
- **28/101** chained assignment (`x, y = z = 3, 4`, left to right); **97** keyword-only parameters after `*args`.
- **45/46** `"a" < 1`, `int("x")`-style conversions and comparisons give the `TypeError`/`ValueError` CPython gives.
- **22** `e` of `except ... as e` is gone after the block, as in CPython.
- Then read every other `ABERTO` entry of `bugs.md` and fix the ones ordinary game or tool code can reach. The odd
  corners of J31's "Not in this task" stay out.

## Keep it fixed
- Both corpora 100%, the CPython differential over `tests/`, release, ASAN and the GC stress run.
- `tools/speed_gate.sh` against `tests/manual/baseline/j30-base.md`: under 1% in instructions per program; a check that
  costs more goes to the slow path.
- Bump nothing in the consumers: Claude does that after the merge.

## Rules
- No `std` in new code. Code comments: almost none, in English. No Portuguese in code.
- No new build folders, no copies of the repository, no worktrees. prisma3d-games and kinetix2d-games are read only.
- No Co-Authored-By or any Claude attribution in commits. `git add` by file name only. Push the branch, do not merge.
- Every build, test and measured run under `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.
- Keep `tarefas/J33/log.md` (done, found, next). Commit finished chunks. At about 80% of context, update the log,
  commit it, push and stop.
- Report in Portuguese in `tarefas/J33/report.md`: each bug, its test, its state; `bugs.md` titles with the real state.
