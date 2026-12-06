# J31 (zenpy): no bugs where games go

Branch `j31-nucleo` from `origin/main` (J30 is merged). Work in `/media/projectos/projects/cpp/zenpy`. One agent.
Claude reviews and merges. **Changed on 2026-12-06 by the user: "a prioridade é estar bug free"; "o importante é em
jogos, não tanto os edge cases doidos".** The speed work that was here moved to J32 (`tarefas/J32_velocidade_jogos.md`);
do none of it here. Speed work already started on this branch: commit it only if it is finished and passes the J30
gate; otherwise save it as `tarefas/J32/<name>.patch` and take it out of the branch.

## The measure: real game code
The corpus is the 187 game scripts of `/media/projectos/projects/cpp/prisma3d-games/*/assets/scripts/*.py` (19 games,
read only; never change that repository). `tarefas/J31_jogos.md` says what they do per frame: classes that inherit from
engine nodes, `self` attributes, method calls, `math.*`, `Vec3`, string states, signals, callbacks, the HUD.
- `tools/game_corpus.sh`: compiles every one with `zen --dis-only` from its own folder. Today 186 of 187 compile; the
  failure is a real bug: `prisma-fight/assets/scripts/power_up.py` line 10, `gold_tint = Vec3(1.0, 0.82, 0.18)` in a
  class body ("A class body field must be a number, string, True, False or None"). A class field may be any expression,
  as in Python. The corpus check goes into `ctest` (skipped when the folder is absent).

## The bugs to fix (each with a test shaped like game code, checked with `tools/diff_cpython.py`)
Claude probed these on 2026-12-06; they are still wrong on `main`:
- **13** an unknown name is `None` instead of `NameError`: a typo in a script passes silently. The most important one.
- **31** `__bool__` / `__len__` ignored by `if obj:`; **32** `__hash__` / `__eq__` ignored in dict and set keys.
- **41** `lambda i=i:` in a comprehension keeps the last value (callbacks built in a loop).
- **100** a source file with CRLF line ends does not compile (anyone on Windows).
- **28** `x, y = z = 3, 4` breaks `z`; **101** chained assignment runs right to left.
- **95** `def f(a, a)` is accepted; **97** `def f(a, b=5, *args, c=7)` is refused (keyword-only after `*args`).
Then check, and fix if still wrong, the entries of `bugs.md` a game script can reach:
- **78** `super().__init__()` with an engine (native) base class; **65** native functions and methods ignore keyword
  arguments without an error (engine calls with `name=`); **61** `Signal` with a missing listeners field crashes;
  **10** replacing a module attribute; **12/23** "Too many registers needed" in a long expression (game formulas);
  **22** `e` of `except ... as e` after the block; **9** closure capture timing; **45/46** comparisons and conversions
  that give a value instead of a `TypeError`; **25/73/75** bit operators and int arguments given a float; **119** a
  native method as a value; `del obj.x`; `split("")`.
- Write the real state into the title of every entry you touch in `bugs.md` (`CORRIGIDO na J31` / `ABERTO`).

## Not in this task
Odd corners no game reaches stay as they are, listed once in the report: `struct` offsets near 2^31 (59, 60, 80), very
deep `json` (62, 63, 64, 47, 79), `random` with huge ranges (77), file modes and NUL in paths (66, 67, 81), exception
class names and message wording (49, 50), `print` of a class (82), tuples as lists (7), strings as bytes (4), int
overflow (3). A crash (SIGSEGV) a game can reach is never in this list.

## Keep it fixed
- After the fixes: the corpus compiles 187/187, the full CPython differential over `tests/`, release, ASAN and the GC
  stress run complete.
- `tools/speed_gate.sh` against `tests/manual/baseline/j30-base.md`: a fix that puts a check in a hot path (13 touches
  global reads) costs under 1% in instructions, or it moves to the slow path.

## Rules
- No `std` in new code. Code comments: almost none, in English. No Portuguese in code.
- No new build folders, no copies of the repository, no worktrees. prisma3d-games is read only.
- No Co-Authored-By or any Claude attribution in commits. `git add` by file name only. Push the branch, do not merge.
- Every build, test and measured run under `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.
- Keep `tarefas/J31/log.md` (done, found, next). Commit finished chunks (a group of fixes with their tests). At about
  80% of context, update the log, commit it, push and stop.
- Report in Portuguese in `tarefas/J31/report.md`: each bug, its test, its state.
