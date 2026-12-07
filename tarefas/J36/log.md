# J36 log

Branch `j36-jogos` from `origin/main` (2791518; J35 merged at 123751d).
Baseline before any change: release `./run_tests.sh` 250/250. Speed numbers of 123751d are in `build_release/speed_gate/`.

## Section 0

- Found while probing the set item: `s &= set()` inside `for x in s:` segfaults on main (J35's `set_swap_contents` swaps
  the node table under the walk; ASAN heap-buffer-overflow in `iter_step_table`). bugs.md 140.
- 2026-12-07, change from the user: no new branch on a hot path; 135 and 138 stay open; 136 only where a count check
  already exists; 133 only if `v[i] = expr` bytecode does not grow; keep dict() pairs and the set item, slow paths only.
- DONE set: `|= &= -= ^=` rewrite the set in its own node array (`set_take`); the size is recorded when a walk starts and
  compared when it ends. The per-element step is main's. tests/172, tests/diff/41, test 115.
- DONE dict(items) (tests/173), bugs 142.
- DONE 133: 13 forms of `v[i] = expr` / `a.b.x = expr` disassembled, same size or one instruction shorter. tests/175.
- DONE 136, partial: lower-bound checks became ranges on the same compare. Open list in bugs.md 143. tests/174.
- 135 OPEN (one more by-name lookup per call is ~75 instructions, +16% on `o.m(f())` loops).
- 138 OPEN (version with OP_ZIPNEXT is commit eef4b80, reverted).
- Note for later VM work: in `execute()` any new call or error site, even in a cold case, moves the register allocation of
  the whole loop (seen +3% to +13% instructions on unrelated programs). The full method arity cap was dropped for this.
- Speed gate against main 123751d after all of the above: worst +0.04%.
- Speed gate against ee87e0e (cumulative since J34): worst +0.83% (game_frame). The script at that commit has no
  `--record`: recorded with the branch's script over those sources. The old script was run once by mistake and did a
  clean rebuild of build_release and build at ninja's default -j (inside the 4G scope).
- Fuzz gates: default seeds 0 found; GATE_START=700000 0 found. Section 0 closed.

## Section 1
