# J37 (zenpy): break it on purpose, then the collector

Branch `j37-estabilidade` from `origin/main` (J36 merged). Work in `/media/projectos/projects/cpp/zenpy`. One agent.
Claude reviews and merges. The user, 2026-12-07: "precisamos ver se estamos estáveis; os testes simples da língua não
apanham coisas doidas". J36 ran real games and found two segfaults and three silent wrong values the suites never saw.
This task attacks the VM directly. **A crash, a hang or a wrong value without an error is always a bug, however crazy
the program.** Fix each one with its test, here. Only a wrong error class on a crazy program counts as minor, and you
fix it too if the fix stays on a slow path.

## 0. Decisions on what J36 left (Claude decided these; do not reopen them)
- 145 (`enumerate`/`zip` do not see changes the loop makes): bring back `OP_ZIPNEXT` (J36 commit eef4b80, 3x faster in
  those loops). It goes in if `tools/speed_gate.sh main` stays under 1% for every program. If it does not, find out
  why from the register allocation of `execute()` before giving up, and write the numbers in the log.
- 151 (an instance attribute does not hide a method with the same name): no test in the method call. Make the
  assignment fail instead: `self.shoot = f` or `p.shoot = f` where `shoot` is a method of the class (or of a parent)
  raises `AttributeError: 'P.shoot' is a method; zenpy instance attributes cannot hide methods`. Raise it at compile
  time when the compiler sees both, otherwise on the slow store path that adds a field. First prove the fast store
  path can never reach a method name, and say how in the log. Put the difference in `docs/zenpy_python_compat.md`.
- `math.hypot(*xs)` takes any number of arguments, as in Python 3.8+.
- `None.sort(key=f)` raises `AttributeError`, not `TypeError` (the keyword call path; the mutant is `none_attr_class`
  seed 656 from `GATE_START=900000 tools/fuzz/gate.sh`). Check every other keyword call path for the same thing.
- 150 (`module.__name__`) and 147 (`f = Cls.method; f(obj)`): fix both if the fix stays on a slow path.

## 1. Crazy programs (most of the task)
Make `tests/crazy/`: each case is a small program and its expected outcome. The expected outcome is CPython's output,
or "raises X" where CPython raises. A recursion that is too deep must raise `RecursionError`, never overflow the
C stack. A `MemoryError`/`OverflowError` where CPython has big integers or more memory is fine, but a silent clamp
or wrap is not. Run every case on the release, `.zbc`, ASAN+UBSan (`build-asan`) and GC stress (`build`) binaries.

What Claude found in 20 minutes with the release binary (each one is a bug):
- `def __repr__(self): return repr(self)` then `print(A())`: core dump. `json.loads("[" * 100000 + "]" * 100000)`: core dump.
- `int("9" * 40)` gives 9223372036854775807 without an error. `len(range(0, 2**63 - 1, 2))` is negative.
- `(-2**63) // -1` wraps to -2**63 without an error. `def __eq__(self, o): return self == o` reports `line 0`.

Go through each family, write many cases, fix what breaks:
- **Recursion everywhere**: in `__repr__`, `__str__`, `__eq__`, `__hash__`, `__lt__` inside `sort`, `__len__`, `__bool__`,
  `__iter__`, through `map`/`sorted(key=)`/`min`/`max`, `str()` of a deeply nested list, `json.dumps` of one, deep
  generator chains, deep closures. **The compiler too**: 10 000 nested parentheses, brackets or unary minus, 200 levels
  of indentation, a 50 000-element list literal, a chain of 10 000 `+`.
- **Limits of the bytecode**: a function with 300 locals and 300 parameters, a call with 300 arguments, more than 65 536
  constants or names in one function, a jump over a 1 MB body, 100 000 functions in one module, 255+ nested closures
  capturing variables. Each one either works or gives a clear compile error. Never a crash, and never a wrong register
  or constant that runs.
- **Integers and numbers**: every operator at the edges of int64 (`-2**63` with `//`, `%`, `abs`, unary `-`, `*`, `**`,
  `<<`, `>>`, `divmod`, `round`, `hex`/`bin`/`oct`, `str`, `int()` of strings and of floats), `range` with huge values
  (`len`, indexing, slicing, `reversed`, `in`), `float('nan')` as a dict key, as a set member and in `sort`, `-0.0`,
  `inf` in `range`/`round`/`int`, `struct` at the edges.
- **Re-entrancy**: `__eq__`, `__hash__`, `__lt__` and `key=` functions that mutate the container being searched,
  sorted, hashed or compared (`list.index/count/remove/in/sort`, dict lookup and resize, set operations), raise in the
  middle, or start a collection. Natives that call back into the script (`sorted`, `map`, `filter`, `min`, `max`,
  `json` hooks, any callback) when the callback mutates, raises or re-enters. CPython raises `ValueError: list
  modified during sort`: at least never read freed memory or lose elements.
- **Generators and fibers**: close in the middle, raise in `finally`, a generator that refers to itself, `next()` on a
  running generator, 100 000 suspended generators, dropping a suspended generator inside `try/finally`, `yield` inside
  `except`, exceptions thrown through three generators.
- **Exceptions**: raise inside `except` inside `finally`, an exception in `__init__` that leaves half an object other
  code still holds, errors inside f-strings inside error messages, 10 000 nested `try`.
- **Strings and files**: huge strings, `\0` inside, invalid UTF-8 in the source and in files that are read, odd format
  specs (`f"{x:>{w}}"` with a huge or negative `w`, `"%*d"`), `split`/`replace`/`join` with empty and huge arguments.
- **Source and `.zbc` garbage**: random bytes, truncated files, a `.zbc` with every byte flipped in turn and every
  length field set to 0, -1 and 2**31. The loader returns an error and never crashes. Add a libFuzzer target for the
  `.zbc` loader next to `tests/fuzz/fuzz_compile_run.cpp`, in `build-fuzz` (the folder already exists).
- **Embedding**: `test_embedding` cases where the host misuses the API (a handle used after release, a native that
  raises and returns a value, a call into the VM from a native that runs inside a collection, a nested `run`).

Then run each of these for at least 1 hour, under the memory limit:
- `fuzz_compile_run`, `fuzz_embedding` and the new `.zbc` target (libFuzzer in `build-fuzz`). Seed them with `tests/`,
  `tests/crazy/` and generator programs.
- `tools/fuzz/gate.sh 20000 10000` from a start seed nobody has used, for example the date as a number.

Each crash libFuzzer finds becomes a case in `tests/crazy/` with its fix.

## 2. The collector (bugs.md 161), measured in frames
Before any change, make a frame-time table: median, p99, worst, and frames over 16.7 ms. Cover `city`, `roguelike`,
`fighting` and `strategy` from `tools/fakeengine/games` and `prisma-tank/batalha`, `prisma-shoter/arena` and
`prisma-strike`. Use `run.py --session times`. Make the same table after each step. A step that does not move the
table does not go in.
- **Mark only the used slots of each vtable** (36% of a collection). Find every place that writes a vtable, including
  the `.zbc` loader, list them in the log, and keep the used slots somewhere the collector can walk. The GC stress
  binary also checks, after every collection, that every object a vtable slot points to is marked. A write site you
  missed becomes an abort with the class name, not a use-after-free. Run all of section 1 and the fakeengine on that
  binary.
- **Collections per frame**: the city does up to 75 in one frame. The threshold is `max(2 x live, 4 MB)`, and a tuple
  costs ~190 bytes. Measure where those bytes go. A small list in one allocation instead of two is allowed if it
  stays inside the list code and passes ASAN and GC stress. Choose the threshold policy from numbers: no frame of the
  8 games above 16.7 ms because of the collector, and no much longer single pause (J36: a 64 MB floor turned
  3 ms every 27 frames into 34 ms every 500).
- The string table sweep (~8%): find out if it can skip what did not change.
- No incremental or generational collector: that is a new design, not this task.
- City against its Lua twin (`tools/fakeengine/twins/run_twins.py`): it was 2.13x. Give the new number.

## Rules
- Gates at the end, on the final tree: `tools/fuzz/gate.sh` (default seeds and `GATE_START=700000`), both corpora,
  `tools/diff_cpython.py`, release, `--bytecode`, ASAN and GC stress (alone), `tools/fakeengine/run.py` (50 scenes) and
  `--own` (8 games), and the two long sessions (1 000 000 frames).
- `tools/speed_gate.sh main` under 1% in instructions per program. Also report the number against ee87e0e, which is
  cumulative since J34 (already recorded in `build_release/speed_gate/`).
- No new branch on a hot path unless the speed gate says it costs nothing. No `std` in new C++ code. Almost no code
  comments, in English. No new build folders, no copies, no worktrees: `build`, `build_release`, `build-asan`,
  `build-fuzz` and `build-stress` already exist. prisma3d, prisma3d-games and kinetix2d-games are read only. No
  subagents that build or run suites.
- Every build, test and measured run under `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`,
  `-j4`.
- No Co-Authored-By or any Claude attribution in commits. `git add` by file name only. Push after every commit; do not merge.
- Keep `tarefas/J37/log.md`. Write the report in Portuguese in `tarefas/J37/report.md`, with one table of every crash and
  silent wrong value found, its family and its test.
