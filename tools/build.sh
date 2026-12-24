#!/bin/bash
# Builds build-release without putting the desktop at risk. On 2026-12-24 systemd-oomd killed the whole editor because compilers ran inside its
# memory group. Here the build has a group of its own with a hard limit, two jobs, the lowest priority, the machine's build lock, and it does not
# start while memory is short.
#   tools/build.sh [ninja targets]      exit 75: no turn or no memory, nothing ran; 124: turn over, ask again
cd "$(dirname "$0")/.." || exit 1
avail() { awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo; }
if [ "$1" = --inside ]; then
  shift
  for _ in $(seq 12); do
    [ "$(avail)" -ge 6000 ] && exec systemd-run --user --scope -q -p MemoryMax=2500M -p MemorySwapMax=0 -p CPUQuota=200% -p IOWeight=10 \
      ninja -C build-release -j2 "$@"
    sleep 10
  done
  echo "build.sh: only $(avail) MB available, nothing was run" >&2; exit 75
fi
exec "$HOME/.local/bin/build-turn" zenpy "$PWD/tools/build.sh" --inside "$@"
