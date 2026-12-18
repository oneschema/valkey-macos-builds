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

body='Updates the source checksums for the newest stable upstream Valkey release in each supported major. The update job compares new pins with published Valkey hashes where available; see its logs for any missing published hashes.'
missing_hashes=${UNPUBLISHED_VERSIONS:-}
repo=${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is required}
pr_info=$(gh api --method GET --paginate "repos/$repo/pulls" \
  -f state=open -f base=main -f "head=${repo%%/*}:$branch" |
  jq -rs --arg repo "$repo" --arg branch "$branch" '
    [.[][] | select(.head.repo.full_name == $repo and .head.ref == $branch)][0]
    | select(. != null)
    | [.number, (.auto_merge != null), ((.body // "") | contains("No Valkey-published source checksum for:"))]
    | @tsv')
IFS=$'\t' read -r pr auto_merge_requested has_warning <<< "$pr_info"
if [[ -n $missing_hashes ]]; then
  printf -v body '%s\n\n**No Valkey-published source checksum for:** %s. Auto-merge is disabled; investigate these pins before merging.' "$body" "$missing_hashes"
  if [[ $auto_merge_requested == true ]]; then
    gh pr merge "$pr" --disable-auto
  fi
fi

if [[ -n $tree ]]; then
  commit=$(git commit-tree "$tree" "${parents[@]}" -m 'chore: update pinned Valkey releases')
  git -c credential.helper= -c 'credential.helper=!gh auth git-credential' \
    push origin "$commit:refs/heads/$branch"
fi

if [[ -z $pr ]]; then
  pr=$(gh pr create --title 'chore: update pinned Valkey releases' --base main --head "$branch" \
    --body "$body")
  printf '%s\n' "$pr"
elif [[ -n $missing_hashes || $has_warning == true ]]; then
  gh pr edit "$pr" --body "$body"
fi

if [[ -n $missing_hashes ]]; then
  printf 'Skipping auto-merge: no Valkey-published source checksum for %s.\n' "$missing_hashes"
elif [[ ${AUTO_MERGE:-false} != true ]]; then
  echo 'Skipping auto-merge: merges made with GITHUB_TOKEN do not trigger the release workflow.'
elif ! gh pr merge "$pr" --auto --squash; then
  echo '::warning::Could not enable squash auto-merge for the Valkey update PR.'
fi
