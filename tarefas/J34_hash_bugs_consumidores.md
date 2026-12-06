# J34 (zenpy): hash(), the true state of bugs.md, and what the old consumers will meet

Branch `j34-consumidores` from `origin/main` after J32 is merged. Work in `/media/projectos/projects/cpp/zenpy`. One
agent. Claude reviews, merges and bumps the consumers. Small task. The user, 2026-12-06: zenpy is what prisma3d,
Kinetix2D and the iGUI apps run on, and it stays (it is not replaced by zenc): it must be safe for them.

## 1. `hash()` does not exist (found by Claude, 2026-12-06)
`hash(5)`, `hash((x, y))`, `hash("ab")` give `NameError: name 'hash' is not defined`. It is how anyone writes
`__hash__` for a grid cell or a key class (`return hash((self.x, self.y))`), so J33's 32 works only for code that
does not use it. Add `hash()` for int, float (equal to the int when integral), str, tuple, None, bool and objects with
`__hash__`; a list or dict gives `TypeError: unhashable type`. Equal values hash equal (the CPython rule); the numbers
need not be CPython's. Test shaped like game code in `tools/diff_cpython.py` (print equality, never the numbers).

## 2. `bugs.md` says what is true
Many titles are stale: Claude probed 1 (ternary), 26 (set comparisons), 31, 32, 33 and they are fixed; 57 (the switch
dispatch for MSVC) passes a syntax check now. For every entry whose title has no `CORRIGIDO`: run its example on
`main`, and write the real state in the title (`CORRIGIDO (commit)` / `ABERTO` / `FORA: canto que nenhum jogo atinge`).
An `ABERTO` a game or tool can reach is fixed here, with a test. Build `-DZEN_DISPATCH_MODE=1` once (switch path)
and run the test suite on it: MSVC builds take that path.

## 3. What prisma3d and Kinetix2D will meet when they move up
prisma3d is on `55d85e7` (2026-12-02, 156 commits behind), Kinetix2D on `629b7f9` (2026-11-28, 214 behind).
Write `tarefas/J34/consumidores.md`: every change since `629b7f9` that makes code that ran before behave
differently (an unknown name is now `NameError` instead of `None`, `except ... as e` scope, keyword arguments to
natives that were ignored now checked, anything else), each with the one-line fix a script needs. Then run the
prisma3d game corpus scripts with `zen` where they can run without the engine (module level, pure functions), and
list every script that now fails at run time and did not on `55d85e7`. Do not change prisma3d, prisma3d-games or
Kinetix2D: the list is for Claude's bump.

## Rules
- Both corpora 100%, the CPython differential, release, ASAN and the GC stress run; `tools/speed_gate.sh` under 1%
  in instructions (with clang, and the three J33 programs with g++ once).
- No `std` in new code. Code comments: almost none, in English. No Portuguese in code.
- No new build folders (the switch build reuses an existing one and puts it back), no copies, no worktrees.
- No Co-Authored-By or any Claude attribution in commits. `git add` by file name only. Push the branch, do not merge.
- Every build, test and measured run under `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.
- Keep `tarefas/J34/log.md`. Report in Portuguese in `tarefas/J34/report.md`.
