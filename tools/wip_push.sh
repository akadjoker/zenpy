#!/usr/bin/env bash
# Saves the working tree (unreviewed work too) as a commit on wip/noite and pushes it.
# The current branch, the index and the files are not touched.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
index=$(mktemp -u)
trap 'rm -f "$index"' EXIT
export GIT_INDEX_FILE="$index"
git read-tree HEAD
git add -u
git add -- libzen docs tests tarefas tools
tree=$(git write-tree)
if [ "$tree" = "$(git rev-parse 'HEAD^{tree}')" ]; then echo "nothing to save"; exit 0; fi
parents=(-p HEAD)
if old=$(git rev-parse -q --verify refs/heads/wip/noite); then
    if [ "$tree" = "$(git rev-parse "$old^{tree}")" ]; then echo "already saved"; exit 0; fi
    parents+=(-p "$old")
fi
commit=$(git commit-tree "$tree" "${parents[@]}" -m "WIP, not reviewed: working tree of $(git branch --show-current), $(date '+%F %H:%M')")
git update-ref refs/heads/wip/noite "$commit"
git push -q origin wip/noite
git show --shortstat --format=%h --first-parent -m "$commit" | tail -2
