#!/usr/bin/env bash
set -euo pipefail

branch=automation/valkey-updates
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
  git -c credential.helper= -c 'credential.helper=!gh auth git-credential' \
    push origin "$commit:refs/heads/$branch"
fi

pr=$(gh pr list --state open --base main --head "$branch" --json number --jq '.[0].number // empty')
if [[ -z $pr ]]; then
  pr=$(gh pr create --title 'chore: update pinned Valkey releases' --base main --head "$branch" \
    --body 'Updates the source checksums for the newest stable upstream Valkey release in each supported major. The update job compares new pins with published Valkey hashes where available; see its logs for any missing published hashes.')
  printf '%s\n' "$pr"
fi

if [[ ${AUTO_MERGE:-false} != true ]]; then
  echo 'Skipping auto-merge: merges made with GITHUB_TOKEN do not trigger the release workflow.'
elif ! gh pr merge "$pr" --auto --squash; then
  echo '::warning::Could not enable squash auto-merge for the Valkey update PR.'
fi
