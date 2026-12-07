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
