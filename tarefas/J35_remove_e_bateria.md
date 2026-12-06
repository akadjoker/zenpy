# J35 (zenpy): list.remove as Python, and a battery that finds holes before people do

Branch `j35-bateria` from `origin/main` (J34 is merged, 08307db). Work in `/media/projectos/projects/cpp/zenpy`. One
agent. Claude reviews, merges and bumps the consumers (prisma3d and Kinetix2D wait for this task). The user,
2026-12-06: zenpy has hundreds of tests that say nothing; the holes showed up in the animator. zenc got the same
complaint and its answer, ZT1 (`/media/projectos/projects/cpp/zenc/tarefas/ZT1_bateria.md`): read it, this is the
same for zenpy, with CPython as the oracle.

## 1. `list.remove(x)` removes the value (decided by Claude, 2026-12-06)
Today it removes the index. Python code (people's and models') writes `enemies.remove(enemy)` and `ids.remove(3)`;
with an index that is a silent wrong value. Make it Python's: the first item equal to `x` (using `__eq__`),
`ValueError: list.remove(x): x not in list` otherwise. `del a[i]` and `a.pop(i)` are the index forms. Claude fixes the
four call sites in prisma3d-games (`prisma-final`: hero.py 971, arena.py 57 and 73, props.py 230) at the bump: add
the change to `tarefas/J34/consumidores.md`.

## 2. A program generator, differential with CPython
- `tools/fuzz/gen.py`: random valid Python programs from a seed, shaped like what games and tools write: classes
  with `__init__` and methods, inheritance and `super()`, lists, dicts, tuples, sets, strings and f-strings,
  comprehensions, closures and lambdas, `for`/`while` with `break`/`continue`, `try`/`except`, keyword and default
  arguments, `*args`, integer and float math (no huge ints, no float formatting that CPython prints with more digits
  than zenpy promises), `math`. Every value ends in prints along the way and a checksum at the end. Only what zenpy
  supports: a feature table, one line per feature.
- `tools/fuzz/run.sh N`: N seeds through CPython, zenpy release, zenpy `--bytecode` (through `.zbc`) and the GC
  stress binary. A difference, crash, hang or wrong error is kept in `tests/fuzz/found/` and reduced by
  `tools/fuzz/reduce.py` (statements and members deleted while the difference stays, CPython run once per step: it
  is fast) to a minimal test in `tests/` with its fix.

## 3. Code CPython refuses must fail in zenpy too
`tools/fuzz/mutate.py` breaks valid programs one way at a time: a misspelt name, a missing attribute, a call with
too many or too few arguments, `str + int`, an index out of range, a key that is not there, `None.x`. CPython raises
→ zenpy raises the same exception class at the same line. zenpy giving a value where CPython raises is a bug of the
weight of a wrong value (it is how zenpy's holes stayed hidden).

## 4. The gate
`tools/fuzz/gate.sh`: 2000 seeds of section 2 and 1000 mutants of section 3, under 10 minutes. Every zenpy task
from now on runs it and writes its line in the report; Claude runs it at the merge. Found bugs are fixed here, each
with its reduced test. Also: `tools/speed_gate.sh` must not `ninja -t clean` build folders (J34 could not use it):
make it build its baseline in the one folder it owns and leave the others alone.

## Rules
- Both corpora 100%, release, `--bytecode`, ASAN, the switch dispatch build and the GC stress run (alone, not at the
  same time as another suite in this folder: tests 110 and 111 share a file name).
- `tools/speed_gate.sh` under 1% in instructions per program against 08307db.
- No `std` in new C++ code (the Python tools are tools). Code comments: almost none, in English.
- No new build folders, no copies, no worktrees. prisma3d-games and kinetix2d-games are read only. No subagents that
  build or run suites.
- Every build, test and measured run under `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.
- No Co-Authored-By or any Claude attribution in commits. `git add` by file name only. Push after every commit; do not merge.
- Keep `tarefas/J35/log.md`; report in Portuguese in `tarefas/J35/report.md`.
