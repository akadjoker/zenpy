# TheAlgorithms/Python vs zen: gap list (2026-12-19)

Run: `run.py` over 1371 files (`scripts/` and `docs/` skipped), zen = `build-release/bin/zen` (built 2026-12-17),
repo commit 9059f70. Raw per-file result: `results-2026-12-19.tsv`.

| result | files |
|---|---|
| SAME | 119 |
| DIFF_OUT | 7 |
| ZEN_FAIL | 874 |
| SKIP_REF (CPython itself fails: numpy, network, input, timeout) | 371 |

Most `ZEN_FAIL` files stop at the first problem, so each count below is "files whose first error is this", not
"files that need this". `doctest` and `__future__` hide everything behind them: a second pass with those two stubbed is in the section below.

Every item was reproduced with a 2-5 line file (not only read from the log).

## Status after the fixes (same day, uncommitted)

Fixed: A1, A2, A3, A8, and a new one found behind A1, **A9: `self.x: T = v`** (annotated attribute, 58 files).
Regression test: `tests/230_annotations_unary_plus_continuation.py`. `run_tests.sh`: 361/361.
Second run (`results-2026-12-19-after-fixes.tsv`): SAME 119 -> 152, ZEN_FAIL 874 -> 838, no file went from SAME to anything else.
`dynamic_programming/knapsack` is a new DIFF_OUT only because a `set` prints in another order ({4, 3} vs {3, 4}): not a bug.
The count of ZEN_FAIL moves little because 484 files (`doctest` 322, `__future__` 162) still stop at the import, before any
of their code runs. Not fixed on purpose (a new module is a feature, not a bug fix): decide first.
Still open from section A: A4 `float.is_integer`, A5 `sys.maxsize`, A6 `__file__`, A7 `__import__`.

## With `doctest` / `__future__` stubs in the harness (`run.py --stubs`, results-2026-12-19-stubs.tsv)

The stubs live only in the harness (copied next to each file while it runs, for CPython and zen alike). zen gets no new module.
SAME 152 -> **542**, ZEN_FAIL 838 -> 424, DIFF_OUT 18, SKIP_REF 387.
All 18 DIFF_OUT are known and none is a new bug:
- unseeded `random` (5): onepad_cipher, genetic_algorithm/basic_string, max_sum_sliding_window, word_search, kirkpatrick_reisch_sort
- `set` printed in another order (3): knapsack, depth_first_search, greedy_min_vertex_cover
- tuple printed as a list, `return a, b` gives a list (4): karger, minimum_cut, shor_algorithm, autocomplete_using_trie
- integers past 64 bit wrap **silently** (6): sylvester_sequence, nth_fibonacci_using_matrix_exponentiation, pi_generator
  (wrong digits), problem_057, 063, 065. This is the only class that gives wrong numbers without an error.

What still stops the 424 files (first error), after the stubs:
`collections.abc` 39, `collections` 31, `typing` 24, `itertools` 15, `dataclasses` 14, `string` 11, `functools` 10 (stdlib modules);
`Expected expression` 23 (numpy `a[:, k]`, `...`, `/` params), `*` inside list literal 20, PEP 695 `class S[T]` 17,
`@property` and other method decorators 15, `yield from` 10, `__file__` 14, `__import__` 5, `sys.maxsize` 7.

## A. Bugs (fix; not documented as a design difference)

| # | Gap | First-error files | Repro |
|---|---|---|---|
| A1 | `-> None` as a return annotation is rejected ("Expected return type name", `compiler_statements.cpp:818` and `:1189` want an identifier; `None` is a keyword) | **204** | `def f() -> None:` |
| A2 | Backslash-newline inside a string literal: "Unknown escape sequence '\\<newline>'" | 11 | `s = """a \` + newline + `b"""` |
| A3 | Unary plus: `+x`, `else +1` | ~3 | `y = +x` |
| A4 | `float.is_integer()` missing | 1 (problem_086) | `(2.0).is_integer()` |
| A5 | `sys.maxsize` missing (also `sys.set_int_max_str_digits`) | 4 | `import sys; sys.maxsize` |
| A6 | `__file__` not defined | 14 | `print(__file__)` |
| A7 | `__import__` not defined | 5 | |
| A8 | `X | None` in annotations: return type (`-> T | None`, 19 files), parameter with default (`a: list[int] | None = None`, 13 files). Parameter without a default is accepted? check | 32 | `def f(a: int | None = None) -> int | None:` |

## B. Missing modules (stdlib), by number of files that import them first

`doctest` 278 (stub: `testmod()` does nothing is enough), `__future__` 96 (`annotations` only), `collections.abc` 17,
`collections` 13 (**check**: `deque`, `defaultdict`, `Counter`, `OrderedDict`), `itertools` 12, `typing` 9
(module exists but has nothing: `Any`, `TypeVar`, `Generic`...), `string` 7, `functools` 7, `re` 3, `statistics` 2,
`hashlib` 2, `decimal` 2, `copy` 2, `queue` 1, `pprint` 1.
Third party (not our job): httpx2/requests 35, matplotlib 26, pytest 21, cv2 19, scipy 8, sklearn 6, pandas 5, numpy.

## C. Silent wrong values (DIFF_OUT; worst class)

| File | Cause |
|---|---|
| maths/sylvester_sequence, project_euler/057, 063, 065 | integers past 64 bit: no big integers (documented in `docs/zenpy_python_compat.md`), but `*` wraps **silently** here (`-3591524960174918149` instead of `1134...`) |
| quantum/shor_algorithm | `return a, b` gives a list `[3, 5]`, CPython gives a tuple `(3, 5)` |
| ciphers/onepad_cipher, sorts/kirkpatrick_reisch_sort | `random` seeded differently: not a bug (no seed, outputs random) |

C1 is the one to look at: documented says `+ - *` wrap around silently, so this is by design, but 4 of 7 diffs
in a normal algorithm library come from it. Decide whether a checked-overflow mode is wanted.

## D. Language differences that already give a clear error (by design, listed so the count is known)

`else` after a loop (4), `yield from` (7), `*` inside list/tuple/set literals (11), slice assignment
(`a[0:1] = ...`, 1), generator expression as a bare value (4), PEP 695 generics `class S[T]` (17),
ternary split over several lines inside parentheses (19 "before block"/"after expression"),
`...` as expression/body (24, incl. 8 `def __lt__(self, other, /) -> bool: ...`), numpy-style `a[:, k]` (not Python),
`enum` is a keyword so `from enum import ...` fails (6).

## Suggested order

1. A1 (`-> None`, 204 files) and the `doctest`/`__future__` stubs: unblocks ~600 files.
2. Second pass of `run.py`, then re-rank.
3. A2, A3, A5, A6 (cheap).
4. Decide A8 and the `collections`/`itertools`/`typing` question.
