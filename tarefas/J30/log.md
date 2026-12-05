# J30 log

## Done
- Branch `j30-velocidade` from `origin/main` (`1a680b2`). `build_release` built from it. **No code changed yet.**
- Baseline speed gate report: `tests/manual/baseline/j30-base.md` (local, not committed). Numbers below.
- Base binary copied to the session scratchpad (may be gone in a new window: rebuild from `1a680b2` with the
  `build_release` CMake cache, which uses clang).
- Section 1: code read and design chosen (below).

## Baseline (`1a680b2`, release clang, load 1.3-3.6)
`bench/run_vs.sh`, best of 5:

| program | zen s | python s | lua s | zen/python | zen/lua | zen MB | python MB | lua MB | check |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| alloc | 1.262 | 1.573 | 0.962 | 0.80 | 1.31 | 84.8 | 29.0 | 42.5 | same |
| calls | 0.455 | 1.837 | 0.409 | 0.25 | 1.11 | 4.8 | 9.1 | 2.3 | same |
| closures | 0.386 | 0.904 | 0.355 | 0.43 | 1.09 | 21.7 | 9.3 | 2.3 | same |
| loops | 0.834 | 3.364 | 0.681 | 0.25 | 1.22 | 4.8 | 9.0 | 2.4 | same |
| objects | 0.328 | 1.234 | 0.647 | 0.27 | 0.51 | 5.1 | 9.2 | 2.5 | same |
| pack_field | 0.672 | 1.334 | 0.487 | 0.50 | 1.38 | 14.0 | 10.0 | 2.9 | same |
| pack_tiles | 0.601 | 1.824 | 0.400 | 0.33 | 1.50 | 12.9 | 9.6 | 2.5 | same |
| strings | 1.086 | 0.445 | 0.714 | 2.44 | 1.52 | 36.7 | 22.7 | 10.2 | same |
| tables | 0.489 | 1.385 | 0.993 | 0.35 | 0.49 | 34.0 | 19.3 | 11.6 | same |

Speed report (s): fib 0.112, for_loop 0.071, for_loop_local 0.034, method_call 0.092, binary_trees 0.193; call_base
0.026, call_f0 0.091, call_f3 0.105, call_fbig 0.120, call_m_typed 0.102, call_m_dyn 0.118, call_m_void 0.125,
typedparam 0.048, selffield 0.066, foreach 0.056, forrange 0.028, forrange_empty 0.073; algo_bench astar 0.036,
dijkstra 0.119, quadtree 0.039, octree 0.058, hanoi 0.037, floodfill 0.008.

`loops` inner loop, dispatches per iteration on the base: 17 (even `i`) / 16 (odd). Expected after section 1: 11 / 10.

## Section 1: design (not implemented)
- **Two-word form.** word1 = new opcode (`A` dest, `B` the non-constant register, `C` signed imm or K index);
  word2 = exactly the generic instruction emitted today (`MUL A B S`, `ADD_AUG A A S`, ...), `S` being the temporary
  that would have held the constant. Fast path (int/float): compute, skip word2 (`++ip; NEXT();`). Anything else:
  `R[S] = constant; NEXT();` and word2 runs. So no slow path is copied or moved: same errors, dunders, strings,
  lists, vectors. Same idea as `OP_GETFIELD_IDXC` / the `OP_FIELD_MULADD` deopt.
- Constant on the left (`k * x`, `k + x`, `k - x`): word2 keeps the order (`MUL A S x`), so commutative ops need no
  extra opcode; in the slow path `S = ZEN_B(w2) == ZEN_B(w1) ? ZEN_C(w2) : ZEN_B(w2)`. `k - x` needs `RSUBK`.
- New opcodes: `MULI`, `MODI`, `IDIVI` (int8 imm; not for 0 or -1 in MOD/IDIV), `ADDK`, `SUBK`, `MULK`, `MODK`,
  `IDIVK`, `DIVK` (never a zero constant; small ints go to K), `RSUBK`. `x + imm` / `x - imm` stay 1-word `ADDI`/`SUBI`.
  K fast path: vb and K[c] each int or float; K index <= 255 and not `kFarConstantSlot`; constant must be a number
  (a LOADK can be a string).
- Left constant: before parsing the right operand, if `left` is a temporary (`!is_local_reg`), the last instruction is
  `LOADI`/numeric `LOADK` into it, `last_op_start() == current_offset()-1` and `last_label() < current_offset()`
  (`(a if c else 5) * x`, `x or 5` end in a join), shrink it and use the left-constant form after the right operand.
  Check that nothing holding an older code offset breaks (OperandSnapshot, `compiler_expressions.cpp` ~1180-1215).
- `x += k`: `ADD_AUG` and `ADD` are the same handler; with a number constant it becomes `ADDK` + word2 `ADD_AUG`.
- Compare with a K (float) and bitwise K ops: only if the profile still asks after the above.

## Where to change
- `libzen/include/zen/opcodes.h`: add after `OP_ADD_AUG`, move the "LAST opcode" mark.
- `libzen/src/vm_execute.inl`: dispatch table (~195-380), handlers after `OP_SUBI` (~1499-1530). `OP_ADD` 571-830,
  `SUB` 831, `MUL` 872, `IDIV` 1011, `MOD` 1063, macros ~140-195.
- `libzen/src/debug.cpp`: `s_opnames` + static_assert (156), disassembly (~400-480, two-word as at ~638).
- `libzen/src/bytecode.cpp`: `instruction_words` (1013-1048) = 2; `include/zen/bytecode.h:19` minor 16 -> 17 + comment.
- `libzen/src/compiler_expressions.cpp`: `binary()` 858-965 (ADDI peephole 870-892; one helper there), augmented paths
  ~2218-2250 (self field), ~2330-2360 (field by name), ~2695-2712 (subscript).
- `libzen/src/compiler.cpp`: local augmented ~1272-1318, global augmented ~1510-1545; global `g = g + k` AUG detection
  ~1470-1495 reads the last word (will see word2: verify it stays right); `retarget_last_producer` 545-584 must patch
  `A` of both words when `last_op_start() == off-1` and word1 is a new opcode.
- Checked, no change expected: `emitter.cpp:113` (jump list), loop-invariant hoist (`compiler_statements.cpp` ~2222-2275),
  `capture_receiver_origin`, multi-assign call detection, `FIELD_MULADD` and `GETFIELD_MUL` fusion.

## Next, in order
1. Implement section 1; `--dis-only bench/py/loops.py`; A/B against the base binary (interleaved, best of 5, load < 4).
2. Test file for the new opcodes (int, float, big int, bool, non-number error, class with dunders, both orders, `+=`,
   string/list with `*`, `%` formatting), check with `tools/diff_cpython.py`; `tests/run_tests.sh` is `./run_tests.sh`
   at the root (`ZEN=$PWD/build_release/bin/zen`). Then `tools/speed_gate.sh tests/manual/baseline/j30-base.md` and
   `bench/run_vs.sh`. Commit, push.
3. Sections 2 (GC), 3 (strings), 4 (builtins), final gates, `tarefas/J30/report.md` (Portuguese).

Every build/test run: `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.

## Falhas encontradas
None so far.
