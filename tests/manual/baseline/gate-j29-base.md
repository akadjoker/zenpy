# Speed report: gate-j29-base (2026-12-05, commit 4d14cfc, branch j29-compilador)

## Clean build time (ninja, wall seconds, 12 cores)
- build_release (Release): 25,581 s
- build (Debug): 16,280 s

## Sizes (bytes)
- build_release/bin/zen: 1011224
- build_release/libzen/libzen.a: 1628610
- build/libzen/libzen.a: 19772802

## Test suite (release, wall seconds)
- run_tests.sh: 14,127

## Cross-language benchmarks (zen, best of 3, seconds)
- fib              0,112
- for_loop         0,070
- for_loop_local   0,034
- method_call      0,093
- binary_trees     0,198

## Microbenchmarks (best of 3, seconds)
- call_base        0,027
- call_f0          0,092
- call_f3          0,103
- call_fbig        0,129
- call_m_typed     0,101
- call_m_dyn       0,122
- call_m_void      0,128
- typedparam       0,050
- selffield        0,068
- foreach          0,057
- forrange         0,028
- forrange_empty   0,072

## algo_bench (best of 3, seconds per phase)
               astar  dijkstra  quadtree    octree     hanoi floodfill
zen            0.036     0.121     0.037     0.057     0.038     0.008

## Script compile time (100 x zen --check, best of 3, seconds; includes process start)
- tests/22_stress.py                       0,413 (100 runs)
- tests/23_edge_brutal.py                  0,456 (100 runs)
- tests/manual/algo_bench/py/spatial.py    0,411 (100 runs)
