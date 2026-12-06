#!/bin/sh
# Compiles every game script of the prisma3d-games corpus and every animator script of the kinetix2d-games packs
# with `zen --dis-only`, from the script's own folder. Packs scripts that are CPython tools (PIL, numpy, struct on
# bytes) are skipped and counted.
# Usage: tools/game_corpus.sh [zen binary]   (a corpus whose folder is absent is skipped)
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ZEN="${1:-$ROOT/build_release/bin/zen}"
ZEN="$(cd "$(dirname "$ZEN")" && pwd)/$(basename "$ZEN")"
CORPUS="${ZEN_GAME_CORPUS:-/media/projectos/projects/cpp/prisma3d-games}"
PACKS="${ZEN_PACKS_CORPUS:-/media/projectos/projects/cpp/kinetix2d-games/packs}"
fail=0

run_corpus() {
    label=$1
    shift
    total=0
    bad=0
    skipped=0
    for f in "$@"; do
        [ -f "$f" ] || continue
        if head -40 "$f" | grep -Eq '^[[:space:]]*(import|from)[[:space:]]+([A-Za-z_., ]*[, ])?(PIL|numpy|struct)\b'; then
            skipped=$((skipped + 1))
            continue
        fi
        total=$((total + 1))
        dir=$(dirname "$f")
        out=$(cd "$dir" && "$ZEN" --dis-only "$(basename "$f")" 2>&1 >/dev/null)
        status=$?
        if [ $status -ne 0 ]; then
            bad=$((bad + 1))
            echo "FAIL $f"
            echo "$out" | head -3 | sed 's/^/    /'
        fi
    done
    echo "$label: $((total - bad))/$total compile ($skipped skipped)"
    [ $bad -eq 0 ] || fail=1
}

if [ -d "$CORPUS" ]; then
    run_corpus "game corpus" "$CORPUS"/*/assets/scripts/*.py
else
    echo "game corpus absent: $CORPUS (skipped)"
fi
if [ -d "$PACKS" ]; then
    run_corpus "packs corpus" "$PACKS"/*/scripts/*.py
else
    echo "packs corpus absent: $PACKS (skipped)"
fi
exit $fail
