# J29 log

Branch `j29-compilador` from `origin/main` (`4d14cfc`). Handoff written 2026-12-05 by the first window, stopped for
context. **No source file has been changed yet.** Only analysis and the speed baseline.

## Read first (next window)
1. `tarefas/J29_compilador_aceita_lixo.md`, then `bugs.md` Round 14, findings 69, 70, 71, 72, 84 (from line 1513).
2. This log. The file:line notes below are from `4d14cfc`.

## Speed baseline (before any change)
- Report: `tests/manual/baseline/gate-j29-base.md` (on disk, not committed). Complete. Seconds: fib 0.112,
  for_loop 0.070, method_call 0.093, binary_trees 0.198; run_tests.sh release 14.1; `--check` x100: 22_stress 0.413,
  23_edge 0.456, spatial 0.411.
- Run under `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0`, with a `ninja` wrapper first in PATH
  (`exec nice -n 19 /usr/bin/ninja -j4 "$@"`). Load 1.3 at start.
- Base release binary: `tmp/zen-j29-base` (gitignored).
- Gate at the end: `tools/speed_gate.sh tests/manual/baseline/gate-j29-base.md`.

## Setup facts
- `build_release/` (clang, Release) -> `build_release/bin/zen`; `build/` (clang, Debug, ASAN+UBSan) -> `bin/zen`.
- The runner is `./run_tests.sh` at the root; release: `ZEN=$PWD/build_release/bin/zen ./run_tests.sh`.
- Next free test numbers: 122, 123, 124 (`j28-valores-errados`, not merged, uses 117-119; main has 120, 121).
- J28 also changes the compiler: expect merge conflicts, nothing to do about it here.

## Done
- Corpus before: 696/712 (list in `tmp/j29-corpus-before.txt`).
- Section 1 (69, 70) done: `Compiler::parameter_list` + `store_parameters` + `struct ParamList` (def, method; lambda
  shares the struct and the store). Fill of `fn->defaults` skipped after an error.
- Both "seen by reading" cases were real, fixed and in bugs.md as 93 (second `*`) and 94 (names cut at 128/64).
- Tests: `tests/122_many_parameters.py` (same as CPython), `tests/errors/star_twice*.py`, a block in `run_tests.sh`
  that wants exact exit status + message and no sanitizer report (069, 070). 159/159 release and ASAN.
- Bytecode of the 923 files that compile with the base binary (tests + corpus): identical.
- Found, not fixed: bugs.md 95 (duplicate parameter name), 96 (bare `*` with nothing after), 97 (VM: defaults
  ignored on a keyword call of a function with `*args`).
- Lambda keeps its limit of 16 defaults (it already was a clean error).

- Section 2 (71, 84) done: `Compiler::end_statement`; `AssignLevel` + `PREC_STATEMENT` (`statement_expression`,
  `chain_expression`, `expression`). Chained attribute/index assignment now yields the value (bugs.md 98), f-string
  expressions must be consumed whole (99).
- `var x = 1` was only accepted by accident (finding 71 shape): now SyntaxError; `tests/67_builtin_methods.py`,
  `README.md` and `docs/README.md` used it and were edited.
- Corpus after: 701/717 (the corpus gained 5 files, all compile); same 16 failing files as before.
- 185/185 release and ASAN. Bytecode: only `tests/123_...` differs from base (chains the base got wrong).
- Found, not fixed: bugs.md 100 (CRLF), 101 (chain order), 102 (valid code refused).

- Section 3 (72) done: `Compiler::compile(gc, vm, source, length, filename)` (copies, terminator not needed),
  `VM::add_module_source(name, source, length)`, CLI and import pass the length. **The animator should move to the
  `compile` overload with length** (and to the `add_module_source` one if it feeds modules). The old calls stop at the
  first NUL, as before. `eval` and `compile_eval` still take a C string: passing the length means editing the OP_EVAL
  handler, which the task forbids.
- `069_method_defaults_from_fuzz.py` holds a NUL byte, so it now stops there (as CPython); clean method copies
  added (`069_method_more_than_32_defaults.py`, `070_method_error_after_defaults.py`).
- Corpus with both binaries on today's corpus (722 files): 706 compile with each, same 16 failing files.
- Speed gate against `gate-j29-base.md`: passed (threshold 15%). Worst: algo_5 0.008 -> 0.009 s (+12.5%), algo_4
  0.038 -> 0.042 s (+10.5%), both a few ms; fib 0.112 -> 0.110, for_loop 0.070 -> 0.069, method_call 0.093 -> 0.095,
  binary_trees 0.198 -> 0.201. Report `tests/manual/baseline/gate-1796479703.md` (not committed). After the gate only
  an error message changed (comma after a statement, bugs.md 103).
- Final: `run_tests.sh` 190/190 release and ASAN+UBSan; corpus 708/724, the 16 that fail are the base's 16.
- bugs.md marks, `docs/zenpy_python_compat.md`, CHANGELOG, task file: done. **Task finished.**

The notes below are the first window's analysis, kept for reference.

## Section 1: analysis (compiler_statements.cpp unless said)
- `fun_declaration`: arrays `kMaxDefaults = 32` at 598-604, unchecked write at 654-660, error at 663, count at 669,
  fill of `fn->defaults` at 724-736. Methods (`class_declaration`): 987-994, 1039-1049, 1054, 1119-1131.
- Parameters are bounded by `kMaxLocals = 200` (`compiler.h:62`); `add_local` (`compiler.cpp:904`) reports
  "Too many local variables." and returns -1. **The parameter loop goes on after that error** (`abort_parse_` only
  stops the declaration loop), so the default index can still pass 200: the helper must bounds-check by itself.
- Plan: one helper/struct for both paths holding the defaults (size `kMaxLocals`, initialised to nil / false), skip
  when `param_reg < 0` or the index is out of range; set `fn->default_count` and fill only when `!had_error_`.
- `add_constant` returns 0 on overflow (`emitter.cpp:201`) and `check_operands()` runs before the fill, so the
  `!had_error_` gate covers it.
- Seen by reading, NOT yet reproduced: a second `*name` is accepted (`def f(a="x", *x, *y)`): the `continue` after
  `*` (645, 1030) skips the `is_vararg` check, so `default_count` includes an entry never written, with no error.
  Should be a SyntaxError (CPython: "* argument may appear only once"). Add to "Falhas encontradas".
- Seen by reading, NOT yet checked at run time: `param_names` is silently cut at 128 (608, 994) and at 64 in lambdas
  (`compiler_expressions.cpp:3287`); `vm.cpp:3008` depends on `param_name_count`. Size by `kMaxLocals`.
- Lambda defaults (`compiler_expressions.cpp:3277-3361`): already a clean error past 16, counts only written entries.
  Non-literal defaults: clean error past `kMaxDynamicDefaults` (442).
- A method receiver with a default (982) errors and leaves `= value` for the parameter loop: covered by the above.
- Regressions: `tests/fuzz/crashes/069_*` (2), `070_*` (3). `tests/errors/*.py` is not enough: it accepts any non-zero
  exit, and finding 70 prints the message and then segfaults. Add a block to `run_tests.sh` that requires exit 1
  and the message (or the right value).

## Section 2: analysis so far
- End of statement: `Compiler::declaration` 137-147 (`;` loop, then optional `match(TOK_NEWLINE)`); panic sync 23-58.
  Compound statements consume their own NEWLINE/DEDENT, so the check must accept that `previous_` already ended the
  line.
- Other optional newlines: decorators (107), class body, which does not go through `declaration` (882, 1162, 1167,
  1223, 1233, 1255), `colon_block` (3917-3960, single-line bodies), `block` (4085), `match_statement` (2196).
  `record`, `enum`, `const`, import statements: not read yet.
- 84: `prefix_rule` (`compiler_expressions.cpp` ~188) and the attribute/index paths: not read yet.

## Section 3: analysis
- `Lexer::is_at_end` `lexer.cpp:376`, `init` `lexer.cpp:21`, `peek_next` 362, triple-quote look-ahead 553. Many
  loops read `*current_` directly.
- Entries: `Compiler::compile` (`compiler.cpp:23`) -> `compile_unkept` (31; `strstr` 78, `strlen` 80);
  `compile_eval` (136; `strlen` 176). Own lexers: `scan_module_vars` (`compiler.cpp:1553`), `prescan_signatures`
  (2212). All take a C string: add a length overload, keep the old calls.
- CLI: `read_file` gives the size (`cli/main.cpp:27`), `run_source` takes only the C string (called near 375). REPL
  uses `fgets` + `strlen` (~290).
- Import: `vm.cpp:3310-3370`, `src_size` is there for files. `add_module_source(name, const char *)` (`vm.cpp:2805`)
  takes a C string only.
- `eval`: `VM::compile_eval_source(const char *)` (`vm_dispatch.cpp:1380`). Passing the string length would touch the
  OP_EVAL handler, which the task forbids: decide, and report it if left as is.
- The animator moves to the new `compile` overload with length (say so here when it exists; do not touch it).

## Falhas encontradas
See the task file.
