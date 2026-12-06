#!/bin/sh
# Compiles every game script of the prisma3d-games corpus with `zen --dis-only`, from the script's own folder.
# Usage: tools/game_corpus.sh [zen binary]   (skipped, exit 0, when the corpus folder is absent)
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ZEN="${1:-$ROOT/build_release/bin/zen}"
ZEN="$(cd "$(dirname "$ZEN")" && pwd)/$(basename "$ZEN")"
CORPUS="${ZEN_GAME_CORPUS:-/media/projectos/projects/cpp/prisma3d-games}"
[ -d "$CORPUS" ] || { echo "game corpus absent: $CORPUS (skipped)"; exit 0; }
total=0
fail=0
for f in "$CORPUS"/*/assets/scripts/*.py; do
    [ -f "$f" ] || continue
    total=$((total + 1))
    dir=$(dirname "$f")
    out=$(cd "$dir" && "$ZEN" --dis-only "$(basename "$f")" 2>&1 >/dev/null)
    status=$?
    if [ $status -ne 0 ]; then
        fail=$((fail + 1))
        echo "FAIL $f"
        echo "$out" | head -3 | sed 's/^/    /'
    fi
done
echo "game corpus: $((total - fail))/$total compile"
[ $fail -eq 0 ]
