#!/usr/bin/env bash
set -euo pipefail

if [[ $REF_TYPE == tag || -n $REQUESTED_VERSION ]]; then
  version=${REQUESTED_VERSION:-$REF_NAME}
  if [[ ! $version =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
    echo "::error::Expected a bare semantic version"
    exit 1
  fi
  if [[ $REF_TYPE == tag && $version != "$REF_NAME" ]]; then
    echo "::error::The tag and requested Valkey version must match"
    exit 1
  fi
  versions=("$version")
else
  pins=$(python3 scripts/valkey_versions.py list versions.sha256)
  releases=$(gh api --paginate "repos/$GH_REPO/releases?per_page=100" --jq '.[].tag_name')
  tags=$(git ls-remote --refs --tags origin | cut -f2)
  versions=()
  while IFS= read -r version; do
    if ! grep -Fxq -- "$version" <<< "$releases" &&
       ! grep -Fxq -- "refs/tags/$version" <<< "$tags"; then
      versions+=("$version")
    fi
  done <<< "$pins"
fi

json=$(jq -cn --args '$ARGS.positional' -- "${versions[@]}")
echo "versions=$json" >> "$GITHUB_OUTPUT"
