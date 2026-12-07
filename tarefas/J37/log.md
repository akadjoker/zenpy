# J37 log

Branch `j37-estabilidade` from `origin/main` (bad91d1; J36 merged at 7d5a261).
Baseline before any change: release `./run_tests.sh` 260/260. Speed numbers of bad91d1 are in `build_release/speed_gate/`.
Every build and run: `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.

## Section 0

- 145 DONE: eef4b80 (`OP_ZIPNEXT`) cherry-picked as it was. `tools/speed_gate.sh main`: worst +0.11% (game_frame),
  every other program within ±0.04%. Release and `--bytecode` 262/262. tests/176, tests/177.
