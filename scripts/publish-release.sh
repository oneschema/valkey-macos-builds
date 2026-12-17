#!/usr/bin/env bash
set -euo pipefail

planned_versions=$(jq -r '.[]' <<< "$VERSIONS")

highest_release() {
  gh api --paginate "repos/$GH_REPO/releases?per_page=100" \
    --jq '.[] | select(.draft == false and .prerelease == false) | .tag_name' |
    awk '/^[0-9]+[.][0-9]+[.][0-9]+$/' | sort -V | tail -n1
}

while IFS= read -r version; do
  files=()
  for arch in arm64 x86_64; do
    archive="valkey-$version-macos-$arch.tar.gz"
    sha256sum --strict -c "$archive.sha256"
    files+=("$archive" "$archive.sha256")
  done

  if [[ $REF_TYPE != tag ]]; then
    gh api --method POST "repos/$GH_REPO/git/refs" \
      -f "ref=refs/tags/$version" -f "sha=$BUILD_COMMIT" --silent
  fi
  gh release create "$version" "${files[@]}" --verify-tag --latest=false \
    --title "Valkey $version for macOS" \
    --notes "Unofficial macOS build of Valkey $version, sponsored by OneSchema. Each archive contains source URLs, checksums, and the build commit in SOURCE.txt."
  # A concurrent publisher can add a higher release between the lookup and edit.
  while true; do
    highest=$(highest_release)
    [[ -n $highest ]]
    gh release edit "$highest" --latest
    current=$(highest_release)
    [[ $highest != "$current" ]] || break
  done
done <<< "$planned_versions"
