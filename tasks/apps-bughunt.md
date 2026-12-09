# Bug hunt with complex apps (branch `test/complex-apps`)

Entry point for a fresh context. Read this first, then `git log --oneline -8`.

## Method

- Apps live in `tests/apps/NN_*.py`, written in the Python subset that runs
  identically on CPython and zen. Check: `diff <(python3 f) <(bin/zen f)`.
- Debug ASAN/UBSan build: `cmake -S . -B <scratch>/asan -G Ninja -DCMAKE_BUILD_TYPE=Debug`,
  then `ninja -j2 -C <scratch>/asan zen`. Release: same with `-DCMAKE_BUILD_TYPE=Release`
  into `<scratch>/rel`. **Both write `bin/zen`, last build wins.** Always `-j2`.
- Regression suite: `./run_tests.sh` (27_io and 28_os already failed before this work).
- No code change without numbers: cachegrind Ir, base vs new release binary
  (`valgrind --tool=cachegrind --cache-sim=no --cachegrind-out-file=/dev/null bin ...`).
  Ternary microbench used: `tests/apps/bench_ternary.py` is NOT committed; it is in
  the commit message of 4c5c419.
- Priority from the user: performance and lightness first. Only add Python
  compatibility when it costs nothing at runtime. Gaps that would cost performance
  are only recorded (list below), not implemented.
- Do not run in python3 anything that allocates huge memory (e.g. `[1]*2**32`).

## Fixed (each one commit + regression test)

| commit | bug | test |
|---|---|---|
| 1d79df6 | GC did not mark `ObjFunc::source` → traceback printed freed memory as file name, relative import read it | tests/67 |
| c87f0bf | `nonlocal c; c += 1` compile error; `for a, _ in` rejected | tests/66 |
| 4c5c419 | `a if c else b` evaluated `a` before testing `c` (rotate bytecode; -20.7% Ir on ternary bench) | tests/68 |
| 7a4d806 | tuple dict/set keys never matched (arrays hashed 0 + identity compare); all non-string objects hashed 0 → set of instances O(n²). +0.78% Ir on str-key dict bench, instance set 1.08 s → 0 | tests/70 |
| 30cfb0d | int32 truncation in `//` result, `%` divisor, `INT64_MIN // -1` / `% -1` SIGFPE, struct q/Q/I, def int defaults, buffer tolist (0 Ir cost: 0 and -1 share one unsigned compare) | tests/69 |

## Open — next to fix

- Index/slice truncate to int32 (vm_dispatch.cpp, grep `(int32_t)key.as.integer`,
  `int32_t idx = key.as.integer`, slice `start/stop/step`): `xs[4294967296]` returns
  `xs[0]`, `xs[4294967296] = 1` overwrites `xs[0]`, `xs[0:4294967297]` returns `[10]`,
  same for strings. Python: IndexError / clamp. Also check 3203 (`int32_t count`).
  Fix idea at zero cost: compare as int64 against count (one compare, same as now).
- `def f(): return x, y` then `print(f())` prints only the first value (multi-return
  is not a tuple when it escapes into print?) — investigate.
- Release vs ASAN binaries for measuring live in the scratchpad; rebuild with `-j2`.

## Apps status (diff vs CPython)

| app | status |
|---|---|
| 01_lisp_interp | identical |
| 02_physics2d | blocked by `cx, cy = key` (unpack from a variable) |
| 03_graphs | blocked by `a, b = var`-style unpack |
| 04_sudoku | blocked by `r, c = empty[j]` |
| 05_text | differs: dict.items() gives lists; f-string format specs ignored |
| 06_pipelines | uses next(), tuple printing |
| 07_gc_world | uses next() |
| 08_raycaster | identical (56 frames, checksums) |

Decide per gap: rewrite the app around it, or implement if free at runtime
(unpack from a variable is probably free: same UNPACK as the call path).

## Known gaps (recorded, not implemented)

- `__repr__` not supported (only `__str__`); lists of instances print `<C instance>`.
- f-string format specs `:5d`, `:x`, `:.1%`, `!r`; `format(x, spec)`; `%` formatting.
- `next()` builtin missing; `globals()` missing.
- `a, b = variable` / `a, b = xs[i]`: "Multi-assign right-hand side must be a call or tuple".
- `dict.items()` yields lists, tuples returned from functions print as lists.
- tests/diff/*.py all differ from CPython already (they document gaps).

## Next apps

- 09: sector/portal renderer (Build-engine style: sectors with floor/ceiling
  heights, portal walls, per-column ytop/ybot clipping), original map, ASCII + FNV checksum.
- More GC stress through real workloads; error paths (runtime errors inside
  generators, deep recursion limits).
- If graphics are needed for a demo: `/media/ctw04578/data/projects/zen/animator`
  draws pixel-art assets. VM tests stay headless.
