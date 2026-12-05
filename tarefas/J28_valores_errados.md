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

1. **To decide before merging: `t += (x,)` on a tuple now changes it in place** (`bugs.md` 58, a consequence of the fix
   for 27, because tuples are lists). `def f(x, acc=()): acc += (x,); return acc` then `print(f(1), f(2))` gave
   `[1] [2]` on `78e5215` (as CPython) and now gives `[1, 2] [1, 2]`, with no error. `tests/diff/10_misc_semantics.py:16`
   shows it. No `+= (a,` in the animator's `scriptlib/` and `examples/` or in the packs; `t += u` between two variables
   cannot be found by grep. Ways out: a mark on lists born from a tuple (VM change), or the compiler emitting plain `+`
   when the right side is a tuple literal (no run time cost, does not cover `t += u`, and `xs += (a, b)` on a list
   would build a new list again). Neither was done.
2. **The fast paths did not keep exactly their instructions.** `None` counts as numeric (`is_numeric_type`), so
   `None / 2` goes through the number branches and their float conversion had to change. Instructions per pass of the
   handler, `78e5215` -> final: float `//` 45->48, int `//` 47->49, int `**` 62->63 (register allocation; the int/int
   source is unchanged); float `/` 43->39, int `/` 50->45, int `%` 51->46, float `%` 56->50, float `**` 51->43,
   negative int `**` 64->54, float unary `-` 31->28; int unary `-`, `x + 1`, `x - 1` the same. A/B on the final binary
   (best of 31): float `//` loop +1.8%, int `//` loop +0.6%, mixed `/ % ** -` loop -9.1%. Speed gate passes.
3. **The `switch` dispatch (the MSVC path) does not compile** (`bugs.md` 57): `ZEN_METER_TICK` undeclared with
   `-DZEN_DISPATCH_MODE=1`, already on `78e5215`. Not fixed (outside this task). Checked in a scratch copy with the
   macro moved: tests 38, 117 and 118 give the same output.
4. Not added: `__rtruediv__`, `__rfloordiv__`, `__rpow__` (they raise `TypeError`).
5. For augmented operators CPython's message names `/=`; zen's names `/`. Same exception class.
6. Finding 29 was partly wrong: `strip` already used its argument; only `lstrip` and `rstrip` did not.
7. Memory ceiling: two direct runs early in section 2 had no cgroup ceiling (a `%`-format probe with the `78e5215`
   binary, and the first try of test 117, which the harness denied). Everything after ran under `MemoryMax`.
8. The runner is `./run_tests.sh` at the root; there is no `tests/run_tests.sh`.

## Onde ficou

- The three sections are done and committed on `j28-valores-errados`: `a38460f` (1), `f12b703` (2), `2222b6a` (3), then
  the notes. Pushed, not merged.
- Final: release suite 146/146; `test_embedding` under stress GC 308/308; tests 117 and 118 equal to CPython
  (`diff_cpython.py`), 118 also with ASAN+UBSan, stress GC, `.zbc` and the `switch` build; 117 with ASAN+UBSan, stress
  GC and `.zbc`. The `tests/diff` corpus: same 1214 -> 1219, diff 117 -> 113 (the one new wrong value is item 1).
- Left for Claude: the animator line, `vm.release_function(function);` right after `vm.run(function);` in
  `ScriptVm::Impl::load` (`src/script/ScriptVm.cpp`); the decision on item 1.

## Handoff (coordinator, 2026-12-05 ~11:10, written at 66% context). Read this first.

**Done**
- Speed gate on J23 (`b036207`) against a fresh report of `main`: passed, worst `call_f3` +7.8%, `binary_trees` +6.0%,
  compile time of `22_stress` x100 +10.6% (not gated); load 3.1 to 5.1.
- J23 merged into `main` (`d66b914`), task files committed (`78e5215`), pushed.
- J28 run by one Sonnet agent: `a38460f`, `f12b703`, `2222b6a`, `29c9c71`, pushed on `j28-valores-errados`. **Not merged.**
- Review of J28: read the whole `libzen` diff; release suite rerun on `29c9c71`: 146/146 (4 GB cap); item 1 of
  "Falhas encontradas" reproduced (`a = (1, 2); b = a; a += (3,)` changes `b` too; the default `acc=()` case too);
  global `s += x` still compiles to `GETGLOBAL_AUG` / `SETGLOBAL_AUG` (40000 appends, 0.008 s). No other blocker found.
- Not reviewed: the new tests, `docs/`, `bugs.md` and `tarefas/J28/log.md`. Not rerun: J28 speed gate,
  `test_embedding` under stress.

**To do, in this order**
1. Ask the user: the tuple `+=` (item 1). Coordinator's recommendation: the compiler emits plain `OP_ADD` when the right
   side is a tuple literal (no run time cost; `t += u` stays wrong and is written in `bugs.md` 58 and in
   `docs/zenpy_python_compat.md`; `xs += (a, b)` on a list builds a new list).
2. Ask the user: item 2 (float `//` +3 instructions, int `//` +2, int `**` +1; the other paths got shorter or equal).
   The task rule says the user decides. Recommendation: accept.
3. Tell the user: item 7 (two runs without a memory cap; one command denied by the permission check, after which the
   agent ran the comparison with `diff_cpython.py` inside a 4 GB cgroup).
4. After the answers: merge `j28-valores-errados` into `main` with `--no-ff` and push.
5. Animator (`/media/projectos/projects/cpp/iGUI-projects/animator`, `src/script/ScriptVm.cpp`, `ScriptVm::Impl::load`):
   `vm.release_function(function);` right after `vm.run(function);`. Bytecode is now 2.16: an older VM does not load it.
6. Next task: J24 (`tarefas/J24_bateria_parte2.md`), then J25, then J27. None started.

**Careful with**
- Never run the current `tests/` against an older `libzen`: `tests/115_dict_grows_while_iterating.py` loops forever
  allocating (OOM inside the 6 GB cgroup during the first gate attempt).
- `tools/speed_report.sh` does not notice a failing suite or a missing binary. The baselines in
  `tests/manual/baseline/` are weak (current numbers 13 to 56% faster than `port-ct-7ca94f1.md`).
- Leave the old `git stash` (J19) alone. Commits without attribution lines.

**Read first**: this section; "Falhas encontradas" above; `bugs.md` 57 and 58; for item 1 the places that emit
`OP_ADD_AUG` (`libzen/src/compiler.cpp` ~1253 to 1500, `libzen/src/compiler_expressions.cpp` ~2166 to 2310 and ~2655)
and its handler in `libzen/src/vm_execute.inl` ~575.

## Decisoes e merge (2026-12-05)

- O utilizador aceitou os dois pontos: item 1 com a correcao recomendada, item 2 como esta.
- Item 1: `add_aug_opcode` (`compiler_expressions.cpp`) emite `OP_ADD` quando o lado direito do `+=` e um literal de tuplo
  com elementos, nos seis sitios. Teste `tests/119_tuple_literal_iadd.py` (igual ao CPython; a versao anterior da outra
  saida). `bugs.md` 58, `docs/zenpy_python_compat.md` e `CHANGELOG.md` actualizados.
- Corrido com tecto de memoria: release 147/147; ASAN+UBSan 147/147; `test_embedding` com stress GC 308/308; testes 117,
  118 e 119 com stress GC iguais ao release; 119 igual via `.zbc`; corpus `tests/diff` same 1219, diff 113.
- Speed gate sobre o codigo junto (`c62ea0f`), corrido depois do merge a pedido do utilizador, contra um relatorio novo
  de `78e5215` (`git archive` para fora do repo, configurado com clang como o `build_release`; com o gcc por omissao a
  comparacao nao vale), os dois com tecto de 4 GB, carga 1,9 no inicio de cada e cerca de 3 no fim: exit 0, entre -2,7%
  e +6,7% (`call_fbig` 0,119 -> 0,127, `binary_trees` +4,3%, os outros ate +4,0%). Depois do gate: release 147/147,
  ASAN+UBSan 147/147, `test_embedding` com stress GC 308/308.

