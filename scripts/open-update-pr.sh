#!/usr/bin/env bash
set -euo pipefail

branch=automation/valkey-updates
python3 scripts/valkey_versions.py update versions.sha256
if git diff --quiet -- versions.sha256; then
  exit 0
fi

base=$(git rev-parse HEAD)
git add -- versions.sha256
tree=$(git write-tree)
parents=(-p "$base")
remote="refs/remotes/origin/$branch"
if git show-ref --verify --quiet "$remote"; then
  if [[ $(git rev-parse "$remote^{tree}") == "$tree" ]]; then
    tree=
  elif ! git merge-base --is-ancestor "$remote" "$base"; then
    parents+=(-p "$remote")
  fi
fi

if [[ -n $tree ]]; then
  commit=$(git commit-tree "$tree" "${parents[@]}" -m 'chore: update pinned Valkey releases')
  git push origin "$commit:refs/heads/$branch"
fi

pr=$(gh pr list --state open --base main --head "$branch" --json number --jq '.[0].number // empty')
if [[ -z $pr ]]; then
  gh pr create --title 'chore: update pinned Valkey releases' --base main --head "$branch" \
    --body 'Updates the source checksums for the newest stable upstream Valkey release in each supported major. Verify the new checksums against the upstream Valkey hashes before merging.'
fi
