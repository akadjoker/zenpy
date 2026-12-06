#!/bin/sh
# N seeds through CPython, zenpy release (strict), zenpy through .zbc and the GC stress binary.
#   tools/fuzz/run.sh N [start]      needs build_release (clang) and the stress build in bin/zen up to date
here=$(cd "$(dirname "$0")" && pwd)
n=${1:-200}
start=${2:-1}
exec systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 \
    python3 -I "$here/run.py" --count "$n" --start "$start" --jobs "${FUZZ_JOBS:-8}" --stress-every "${FUZZ_STRESS_EVERY:-3}"
