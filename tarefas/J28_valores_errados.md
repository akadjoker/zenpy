# J28 (zenpy): wrong values with no error, and letting a host release a compiled function

Starts after J23 (`j23-bateria`) is merged into `main`. Branch `j28-valores-errados` from `origin/main`. Work in
`/media/projectos/projects/cpp/zenpy`. One agent (Sonnet). Claude reviews and merges.
Read `bugs.md` Round 13 first: findings 27, 29, 42, 43, 44, 52, 53 and 55. Each one gives a wrong value in ordinary
code without any error; the script goes on with garbage.

**The rule of this task.** zenpy should behave the way people who know Python expect, but it stays small, portable and
fast. A fix goes in only if it lives in a slow path (an error branch, a type that is not int or float, a library
function) and the fast paths keep exactly the instructions they have. If a fix would cost anything in the hot path, or
grow the VM in a way that matters, do not make it: write it under "Falhas encontradas" with the measured cost, for
Claude and the user to decide. No new language features beyond what is listed here.

## 1. Finding 55, the part left: a host that recompiles keeps every old version
`Compiler::compile` and `load_bytecode_buffer` now root the function until the VM dies (`VM::keep_function`). The
animator keeps one VM for the whole session and recompiles a script on every run, so each run adds its module function
for good.
- Add `VM::release_function(ObjFunc *)`: drops one keep of that function (it may then be collected). Releasing a
  function that is not kept does nothing. No cost in `run` or in the dispatch loop.
- Say in `libzen/include/zen/compiler.h` and `vm.h`, in one or two lines, what the host owns and when it may release.
- Test in `tests/cpp/test_embedding.cpp`: compile, run, release, compile again 10 000 times in one VM; the kept list
  and the heap stay flat (read the GC's bytes or count; no timing). Passes under stress GC.
- Do not touch the animator. Write in the log the exact line it needs (Claude adds it): `src/script/ScriptVm.cpp`,
  after `vm.run(function)` in `ScriptVm::Impl::load`.

## 2. Operators on the wrong types give a number (52, 53, 44)
- 52: `/`, `//`, `**` with `None`, a string, a list, a dict or an instance give `0.0`; `%` with `None` or an instance;
  `2 / "ab"` says `division by zero`. The slow paths of `OP_DIV`, `OP_IDIV`, `OP_POW`, `OP_MOD` pass the operand through
  `to_number`. They must give `TypeError: unsupported operand type(s) for /: 'NoneType' and 'int'`.
- 52, second half: `__truediv__`, `__floordiv__`, `__pow__` (and `__mod__` if missing) are not looked up. Add them to
  `kOperatorNames` (`name_tables.h`) next to `__div__`, only if the lookup stays in the instance slow path.
- 53: `OP_ADDI` / `OP_SUBI` end with `val_float(to_number(vb) ± imm)`. Same result as `OP_ADD` / `OP_SUB` with a
  variable, which already gives the right error.
- 44: `OP_NEG` on a string, list, dict, `None` or a function gives `-0.0`: `TypeError: bad operand type for unary -`.
  `-True` is `-1` (an int).
- The int and float paths of these opcodes keep exactly the instructions they have: show it in the log (the diff of
  those branches is empty) and with the speed gate.

## 3. Methods and statements (27, 29, 42, 43)
- 27: `xs += [x]` builds a new list, so an alias or a caller does not see it. For a list on the left, `+=` extends it
  in place (also through an attribute or a subscript: `c.items += [1]`, `d["k"] += [1]`). Other types keep `+`.
- 29: `strip`, `lstrip`, `rstrip` ignore their argument. With an argument, strip any character in it. Without one,
  nothing changes.
- 42: `del d["no"]` for a key that is not there: `KeyError: 'no'`, in both modes.
- 43: `list.index(x)` of a missing value returns `-1`: `ValueError: 'zz' is not in list`.
- **Before changing 42 and 43**, find every script that relies on the old values: `grep` for `.index(` and `del ` in
  `/media/projectos/projects/cpp/iGUI-projects/animator/scriptlib`, `.../animator/examples`, `tests/` here, and the
  packs (`kinetix2d-games/packs`, read only). List them in the log with what each needs. If one relies on `-1`, do not
  change that script; write it under "Falhas encontradas" for Claude.

## Tests and gates
- One test file per section in `tests/` (the next free numbers), each checked against CPython with
  `tools/diff_cpython.py` (same output, or the same exception class).
- `tools/speed_gate.sh` before the first change (baseline) and after each section. J23 did not rerun it after
  `7ebb2f1`; the baseline run here covers that, write its numbers in the log.
- Run `tests/run_tests.sh` in release once at the end, and `test_embedding` once in stress GC for section 1.
- Update the entries in `bugs.md` (mark CORRIGIDO with the commit) and `docs/zenpy_python_compat.md` if it states the
  old behaviour.

## Rules
- Code comments: almost none, in English, only where something critical is not obvious from the code. No Portuguese
  anywhere in code.
- No Co-Authored-By or any Claude attribution in commits.
- Speed first (see the rule at the top).
- Build only what changed (`nice -n 19`, `-j4`); never while the load is above 4 or another `speed_gate` runs: wait.
  Each run stays under a 4 GB RAM ceiling: `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 <command>`.
- `git add` by file name only. Commit messages in Portuguese without accents. Push the branch, do not merge.
- Commit only finished chunks (a fix that builds and passes its tests), never just to record progress. Keep a running
  log in `tarefas/J28/log.md` (done, found, next), updated as you go: a new window resumes from it. At about 80% of
  your context, update the log and stop; commit the log then (with the chunk, if one is finished) and push.
- Nothing worked around in silence: anything that fails goes into "Falhas encontradas" and `bugs.md`.

## Falhas encontradas

## Onde ficou
