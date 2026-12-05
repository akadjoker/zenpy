# J25 (zenpy): registers: free the temporaries first, then 64-bit instructions only if still needed

Starts after J23 and J24 are merged into `main`. Branch `j25-registos` from `main`. One agent (Sonnet). Claude reviews
and merges. Work in `/media/projectos/projects/cpp/zenpy`.

zenpy is a fast language for game engines, and speed comes first. Every phase passes `tools/speed_gate.sh` against
the latest baseline in `tests/manual/baseline/`, measured on a quiet machine (1-minute load below 4, written next to
the result). A phase that makes zenpy slower is not merged.

## Why
Bugs 12 and 23 in `bugs.md` (read them first) give "Too many registers needed" in four cases:
- long expressions: a chain of 1000 `+ a`, an `or` with 300 terms, a sum of 150 locals;
- `if`/`elif` with 300 branches;
- more than ~200 locals;
- more than ~100 arguments.

J23 also found bug 51: about 250 `if a == 5:` in the same function, or at the top of a file, stop compiling. That is
ordinary code, and it is the same leak (each test keeps a register). It is a phase 1 test.

The limit is `kMaxRegisters = 250` (`include/zen/compiler.h`), because the instructions are 32 bits with 8-bit
register fields (`ZEN_ENCODE`/`ZEN_A`/`ZEN_B`/`ZEN_C` in `include/zen/opcodes.h`). Most of these cases, though, come
from the compiler not freeing temporaries. A left-to-right chain of `+` only ever needs two registers, and an `elif`
chain needs no extra registers at all.

## Phase 1: free the temporaries (do this first)
- In the expression compiler (`src/compiler_expressions.cpp`) and the statements (`src/compiler_statements.cpp`),
  free every temporary as soon as its value has been used:
  - a binary chain reuses the left register;
  - `and`/`or` chains reuse one register;
  - `if`/`elif` conditions release their registers before the next branch;
  - list, dict and call arguments use consecutive registers that are released after the instruction.
- New tests from the zenpy cases:
  - a chain of 1000 `+ a`;
  - an `or` with 300 terms;
  - a sum of 150 locals;
  - 300 `elif` branches;
  - a literal list of 150 elements;
  - 300 separate `if a == 5:` statements in one function, and 300 at the top of a file (bug 51);
  - a dict literal of 150 entries;
  - nested calls 50 deep.

  Each one must compile and give the CPython output (`tools/diff_cpython.py`).
- The error message, when the limit is still reached, names the function and the line where the expression starts
  (today it points at a token in the middle).
- Speed gate. Fewer registers usually means less copying: write the numbers down.

## Phase 2: 64-bit instructions (only if phase 1 leaves real cases)
After phase 1, count what still fails: more than ~200 locals, more than ~100 arguments, the pack scripts and the
differential corpus. If nothing real fails, stop and write it in "Onde ficou": phase 2 is not done.
If it is needed:
- `Instruction` becomes `uint64_t`, with fields op16 A16 B16 C16 (and Bx/sBx as 32 bits). Change the macros in
  `opcodes.h`, and raise `kMaxRegisters` and `kMaxCallArgs`.
- **The dangerous part:** about 19 register variables are declared `uint8_t` in the compiler and the VM. One that is
  missed truncates register 300 to 44 **with no error**. Find all of them (`grep` for `uint8_t` next to
  reg/dst/base/a/first, and every place that stores a register number), and add a test that uses registers above 255
  in every kind of instruction.
- About 44 places shift bits by hand (`>> 24`, `>> 16`, `& 0xFF`) outside the macros: check each one.
- The `.zbc` bytecode format changes: bump its version, and make an old file give a clear error.
- The superinstructions and the peephole optimizer that pack fields: check them.
- Speed gate. Instruction fetch reads 8 bytes instead of 4: measure it, and if it is slower, say where.

## Rules
- Never work around a failure silently.
- Build only what changed, with `nice -n 19 -j4`.
- Run `run_tests.sh` once at the end of each phase, also with `--stress-gc` and with ASAN.
- `git add` by file name only. Commit messages in Portuguese without accents. Push the branch, do not merge.
- At the end, fill in "Falhas encontradas" and "Onde ficou": the register counts before and after for the test cases,
  the speed gate of each phase, and whether phase 2 was done.

## Falhas encontradas

## Onde ficou
