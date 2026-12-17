#!/usr/bin/env bash
set -euo pipefail

planned_versions=$(jq -r '.[]' <<< "$VERSIONS")
while IFS= read -r version; do
  files=()
  for arch in arm64 x86_64; do
    archive="valkey-$version-macos-$arch.tar.gz"
    sha256sum --strict -c "$archive.sha256"
    files+=("$archive" "$archive.sha256")
  done

  published=$(gh api --paginate "repos/$GH_REPO/releases?per_page=100" \
    --jq '.[] | select(.draft == false and .prerelease == false) | .tag_name')
  highest=$(printf '%s\n' "$published" "$version" |
    awk '/^[0-9]+[.][0-9]+[.][0-9]+$/' | sort -V | tail -n1)
  latest=false
  if [[ $version == "$highest" ]]; then
    latest=true
  fi

  if [[ $REF_TYPE != tag ]]; then
    gh api --method POST "repos/$GH_REPO/git/refs" \
      -f "ref=refs/tags/$version" -f "sha=$BUILD_COMMIT" --silent
  fi
  gh release create "$version" "${files[@]}" --verify-tag --latest="$latest" \
    --title "Valkey $version for macOS" \
    --notes "Unofficial macOS build of Valkey $version, sponsored by OneSchema. Each archive contains source URLs, checksums, and the build commit in SOURCE.txt."
done <<< "$planned_versions"
