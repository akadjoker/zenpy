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

## Next
- Speed gate after section 1, then sections 2 and 3.
