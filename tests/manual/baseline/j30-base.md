# Speed report: j30-base (2026-12-05, commit 1a680b2, branch j30-velocidade)

## Clean build time (ninja, wall seconds, 12 cores)
- build_release (Release): 22,791 s
- build (Debug): 13,797 s

## Sizes (bytes)
- build_release/bin/zen: 1020088
- build_release/libzen/libzen.a: 1633460
- build/libzen/libzen.a: 19784802

## Test suite (release, wall seconds)
- run_tests.sh: 14,740

## Cross-language benchmarks (zen, best of 3, seconds)
- fib              0,112
- for_loop         0,071
- for_loop_local   0,034
- method_call      0,092
- binary_trees     0,193

## Microbenchmarks (best of 3, seconds)
- call_base        0,026
- call_f0          0,091
- call_f3          0,105
- call_fbig        0,120
- call_m_typed     0,102
- call_m_dyn       0,118
- call_m_void      0,125
- typedparam       0,048
- selffield        0,066
- foreach          0,056
- forrange         0,028
- forrange_empty   0,073

## algo_bench (best of 3, seconds per phase)
               astar  dijkstra  quadtree    octree     hanoi floodfill
zen            0.036     0.119     0.039     0.058     0.037     0.008

## Script compile time (100 x zen --check, best of 3, seconds; includes process start)
- tests/22_stress.py                       0,417 (100 runs)
- tests/23_edge_brutal.py                  0,459 (100 runs)
- tests/manual/algo_bench/py/spatial.py    0,397 (100 runs)
