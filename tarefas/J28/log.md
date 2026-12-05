# J28 log

Branch `j28-valores-errados` from `origin/main` (`78e5215`).

## Speed baseline (before any change)
`tools/speed_report.sh gate-j28-base` on `78e5215`, 2026-12-05 10:35, load 3.6 before, 6.0 right after (the gate's own
builds and runs). Under `MemoryMax=6G`. Not committed. Seconds: fib 0.125, for_loop 0.074, for_loop_local 0.039,
method_call 0.095, binary_trees 0.219; call_base 0.028, call_f0 0.096, call_f3 0.118, call_fbig 0.137,
call_m_typed 0.107, call_m_dyn 0.125, call_m_void 0.130, typedparam 0.050, selffield 0.066, foreach 0.055,
forrange 0.028, forrange_empty 0.071; algo_bench astar 0.036, dijkstra 0.120, quadtree 0.038, octree 0.054,
hanoi 0.038, floodfill 0.008. run_tests.sh release 14.0 s; `--check` x100: 22_stress 0.397, 23_edge 0.451,
spatial 0.378.

Note: the runner is `./run_tests.sh` at the root (there is no `tests/run_tests.sh`).

## Section 1 (finding 55, the part left)
- `VM::release_function`, `VM::kept_function_count`; comments in `vm.h` and `compiler.h`.
- Test `test_release_function` in `tests/cpp/test_embedding.cpp`: 308 passed in release and in `build-stress/`.
- Nothing in `run` or the dispatch loop changed.
- **Line for the animator** (Claude adds it), `src/script/ScriptVm.cpp`, in `ScriptVm::Impl::load`, right after
  `vm.run(function);`:

      vm.release_function(function);

## Section 1 gate
`speed_gate.sh gate-j28-base`, load 2.6 at start, 3.9 at end: exit 0, all between -13% and +1.8%. Commit `a38460f`.

## Section 2 (findings 52, 53, 44; 37 came with it)
- `/ // % **`, unary minus, `x + 1`, `x - 1` on a wrong type raise `TypeError`. `__truediv__` (= `__div__` slot),
  `__floordiv__`, `__pow__` (new slots 18 and 19; bytecode minor 16, files 3-15 still read their 18 slots; checked by
  loading a `.zbc` of `78e5215`). `__mod__` was already there. `"%s" % instance` now formats (finding 37).
- Not added: `__rtruediv__`, `__rfloordiv__`, `__rpow__` (not in the task; they raise TypeError). `OP_DIV_OBJ` /
  `OP_MOD_OBJ` left as they were: the compiler never emits them.
- Test `tests/117_operator_type_errors.py`: `diff_cpython.py` same 49, diff 0; `--whole` same; same output via `.zbc`.
  Release suite 145/145.
- **The numeric branches could not stay untouched.** `is_numeric_type` includes `None`, so `None / 2` never reaches a
  slow path: it was `to_number(None)` = 0.0 inside the number branch. The int/int branches of `IDIV` and `MOD` and the
  int branches of `POW`, `NEG`, `ADDI`, `SUBI` have an empty source diff. In the float conversions of `DIV`, `IDIV`,
  `MOD`, `POW`, `NEG` the fallback "anything else is 0.0" became the error (`arith_number`, `vm_dispatch.cpp`).
- Instructions executed by one pass of the handler (gdb `stepi`, release, `78e5215` -> now): div float 43->39,
  div int 50->45, idiv int 47->48, idiv float 45->48, mod int 51->46, mod float 56->50, pow int 62->63,
  pow float 51->43, pow int negative 64->54, neg int 24->24, neg float 31->28, addi 20->20 / 31->31,
  subi 18->18 / 26->26. The +1 / +3 are register allocation (reload of the dispatch table, one hoisted movzbl, a jmp).
- A/B (`taskset -c 2`, best of 31, load 2.0-2.2): loop of float `//` +3.4%, loop of int `//` +0.4%, mixed
  `/ % ** -` loop -3.7%. Other shapes of the same fix gave +7.8% to +11% on the float `//` loop; this is the one kept.
- Gate: first run exit 1, only `hanoi` +18.4% with load 8 during the run; A/B of `hanoi` alone (best of 31) -0.6%.
  Rerun (load 3.6 at start, 4.8 at end): exit 0, all between -12.8% and +5.0%, `hanoi` 0.0%.

## Note on memory ceiling
Two direct runs early in section 2 lacked the cgroup ceiling (a `%`-format probe with the `78e5215` binary, and the
first try of test 117, which the harness denied). Everything after ran under `systemd-run ... MemoryMax`.

## Next
- Section 3.
