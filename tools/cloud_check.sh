#!/bin/bash
# Builds, tests and measures a branch on GitHub's machines, so the desktop compiles nothing.
#   tools/cloud_check.sh <branch or commit> <base commit> [job] [name]     the working tree and the index are not touched
# job: tests, sanitizers, gc-stress, measure or all (the default). name: the branch is wip/check-<name>; a new run with the same name stops the old one.
# job points: POINTS='["<commit>", "<commit> ;; sed -i ... file"]' counts the instructions of a few hot programs for each, against the first.
# The binaries: gh run download <run id> -n zen-release (or zen-asan) -D <new folder>
# It pushes wip/check-<name>: that commit plus tools/cloud_check.yml in the place of ci.yml (never to be merged), and starts it.
set -euo pipefail
cd "$(dirname "$0")/.."
sha=$(git rev-parse --verify "$1^{commit}")
base=$(git rev-parse --verify "$2^{commit}")
name=wip/check-${4:-$(basename "$1")}
index=$(mktemp -u)
trap 'rm -f "$index"' EXIT
export GIT_INDEX_FILE="$index"
git read-tree "$sha"
git update-index --add --cacheinfo "100644,$(git hash-object -w tools/cloud_check.yml),.github/workflows/ci.yml"
args=(-p "$sha")
if git fetch -q origin "$name" 2>/dev/null; then args+=(-p "$(git rev-parse FETCH_HEAD)"); fi
commit=$(git commit-tree "$(git write-tree)" "${args[@]}" -m "Cloud check of $1 against ${base:0:7}, not to be merged")
git push -q origin "$commit:refs/heads/$name"
gh workflow run ci.yml --ref "$name" -f base="$base" -f only="${3:-all}" -f points="${POINTS:-[]}"
echo "started: $name ($commit); gh run list --branch $name"
