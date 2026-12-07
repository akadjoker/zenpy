#!/bin/sh
# Seeds for the three libFuzzer targets in $1 (default build-fuzz/corpora, not in git):
#   src/  tests/*.py, tests/crazy/*.py and 200 generator programs (tools/fuzz/gen.py), for fuzz_zen
#   zbc/  the same programs dumped to .zbc by build_release/bin/zen, for fuzz_zbc
# fuzz_embedding keeps tests/fuzz/corpus_embedding.
root=$(cd "$(dirname "$0")/../.." && pwd)
out=${1:-$root/build-fuzz/corpora}
mkdir -p "$out/src" "$out/zbc"
for f in "$root"/tests/*.py "$root"/tests/crazy/*.py; do
    [ "$(wc -c < "$f")" -le 8192 ] && cp "$f" "$out/src/$(basename "$(dirname "$f")")_$(basename "$f")"
done
cp "$root"/tests/fuzz/corpus/* "$out/src/" 2>/dev/null
i=1
while [ $i -le 200 ]; do
    python3 -I "$root/tools/fuzz/gen.py" $((20261207 + i)) > "$out/src/gen_$i.py" 2>/dev/null || rm -f "$out/src/gen_$i.py"
    i=$((i + 1))
done
for f in "$out"/src/*.py; do
    (cd "$(dirname "$f")" && timeout 10 "$root/build_release/bin/zen" --dump "$out/zbc/$(basename "$f" .py).zbc" "$f" >/dev/null 2>&1)
done
rm -f "$out"/zbc/*.tmp
echo "src: $(ls "$out/src" | wc -l)  zbc: $(ls "$out/zbc" | wc -l)"
