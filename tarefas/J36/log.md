# J36 log

Branch `j36-jogos` from `origin/main` (2791518; J35 merged at 123751d).
Baseline before any change: release `./run_tests.sh` 250/250. Speed numbers of 123751d are in `build_release/speed_gate/`.

## Section 0

- Found while probing the set item: `s &= set()` inside `for x in s:` segfaults on main (J35's `set_swap_contents` swaps
  the node table under the walk; ASAN heap-buffer-overflow in `iter_step_table`). bugs.md 140.
- DONE set walk: state = size at start + next node, bound = live capacity; size change raises at the next step.
  tests/172, tests/diff/41. Dict deletion during `for` stays lenient (bugs.md 141, open).
- DONE dict(items): any iterable of 2 is a pair; wrong length ValueError, non-sequence TypeError, CPython messages.
  tests/173. bugs.md 142.
  The set step costs 3 instructions per element on a bare `for x in s` (416.0M -> 427.8M on 4M elements, +2.8%);
  speed_gate has no set walk. Behaviour change: `s.remove/discard/clear` inside `for x in s` now raises too (CPython
  does); test 115 updated. 0 of 2190 scripts in prisma3d-games + kinetix2d-games mutate what they iterate.
- DONE bugs 133 (assignment order): single assignments with a complex target and a call go RHS-first (compile time only).
  tests/175. bugs.md 144. Slice assignment `w[1:3] = x` is not supported by zen at all (compile error, also on main).
- DONE bugs 138, and the same bug in `enumerate` (worse: `v[i+1] += x` gave wrong values silently): OP_ZIPNEXT,
  bytecode 2.24. 4M-step bench: 2.37G -> 1.17G instructions, 262 -> 80 ms. tests/176, 177; clean on ASAN and stress.
  Comprehensions and zip()/enumerate() as values still build the list first. bugs.md 145.
- bugs 135 left OPEN: the check cannot sit on a slow path; one extra by-name lookup is ~75 instructions, +16% on a
  loop of `o.m(f())` + `xs.append(f())`.
