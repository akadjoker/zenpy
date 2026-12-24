# Speed report: j31-base (2026-12-06, commit ec53c55, branch j31-nucleo)

## Clean build time (ninja, wall seconds, 12 cores)
- build_release (Release): 30.318 s
- build (Debug): 20.475 s

## Sizes (bytes)
- build_release/bin/zen: 1033808
- build_release/libzen/libzen.a: 1656298
- build/libzen/libzen.a: 20078620

## Test suite (release, wall seconds)
- run_tests.sh: 46.645

## Cross-language benchmarks (zen, best of 3, seconds)
- fib              0.116
- for_loop         0.074
- for_loop_local   0.035
- method_call      0.096
- binary_trees     0.257

## Microbenchmarks (best of 3, seconds)
- call_base        0.027
- call_f0          0.094
- call_f3          0.107
- call_fbig        0.124
- call_m_typed     0.106
- call_m_dyn       0.127
- call_m_void      0.143
- typedparam       0.051
- selffield        0.067
- foreach          0.057
- forrange         0.031
- forrange_empty   0.075

## algo_bench (best of 3, seconds per phase)
               astar  dijkstra  quadtree    octree     hanoi floodfill
zen            0.035     0.125     0.053     0.083     0.040     0.009

## Script compile time (100 x zen --check, best of 3, seconds; includes process start)
- tests/22_stress.py                       0.501 (100 runs)
- tests/23_edge_brutal.py                  0.579 (100 runs)
- tests/manual/algo_bench/py/spatial.py    0.545 (100 runs)
