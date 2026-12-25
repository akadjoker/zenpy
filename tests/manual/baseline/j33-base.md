# Speed report: j33-base (2026-12-06, commit 7a8f9b9, branch )

## Clean build time (ninja, wall seconds, 12 cores)
- build_release (Release): 43,942 s
- build (Debug): 21,379 s

## Sizes (bytes)
- build_release/bin/zen: 1042184
- build_release/libzen/libzen.a: 1670210
- build/libzen/libzen.a: 20199798

## Test suite (release, wall seconds)
- run_tests.sh: 51,090

## Cross-language benchmarks (zen, best of 3, seconds)
- fib              0,116
- for_loop         0,074
- for_loop_local   0,034
- method_call      0,096
- binary_trees     0,251

## Microbenchmarks (best of 3, seconds)
- call_base        0,028
- call_f0          0,095
- call_f3          0,107
- call_fbig        0,128
- call_m_typed     0,112
- call_m_dyn       0,137
- call_m_void      0,137
- typedparam       0,054
- selffield        0,069
- foreach          0,067
- forrange         0,033
- forrange_empty   0,076

## algo_bench (best of 3, seconds per phase)
               astar  dijkstra  quadtree    octree     hanoi floodfill
zen            0.036     0.124     0.046     0.074     0.040     0.009

## Script compile time (100 x zen --check, best of 3, seconds; includes process start)
- tests/22_stress.py                       0,508 (100 runs)
- tests/23_edge_brutal.py                  0,570 (100 runs)
- tests/manual/algo_bench/py/spatial.py    0,540 (100 runs)
