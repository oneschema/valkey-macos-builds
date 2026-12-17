#!/usr/bin/env bash
set -euo pipefail

planned_versions=$(jq -r '.[]' <<< "$VERSIONS")

highest_release() {
  gh api --paginate "repos/$GH_REPO/releases?per_page=100" \
    --jq '.[] | select(.draft == false and .prerelease == false) | .tag_name' |
    awk '/^[0-9]+[.][0-9]+[.][0-9]+$/' | sort -V | tail -n1
}

ensure_tag() {
  local version=$1 ref="refs/tags/$1" refs commit
  if [[ $REF_TYPE != tag ]]; then
    if gh api --method POST "repos/$GH_REPO/git/refs" \
      -f "ref=$ref" -f "sha=$BUILD_COMMIT" --silent; then
      return 0
    fi
  fi
  refs=$(git ls-remote origin "$ref" "$ref^{}") || return 1
  commit=$(awk -v ref="$ref" '
    $2 == ref { tag = $1 }
    $2 == ref "^{}" { peeled = $1 }
    END { print (peeled ? peeled : tag) }
  ' <<< "$refs")
  if [[ $commit != "$BUILD_COMMIT" ]]; then
    echo "::error::Tag $version resolves to ${commit:-no commit}, expected $BUILD_COMMIT"
    return 1
  fi
}

verify_published_assets() (
  local version=$1 draft file download
  shift
  local patterns=()
  draft=$(gh release view "$version" --json isDraft --jq '.isDraft') || return 1
  [[ $draft == false ]] || return 1
  download=$(mktemp -d) || return 1
  trap 'rm -rf -- "$download"' EXIT
  for file; do
    patterns+=(--pattern "$file")
  done
  gh release download "$version" --dir "$download" "${patterns[@]}" || return 1
  for file; do
    if [[ $file == *.sha256 ]]; then
      cmp -- "$file" "$download/$file" || return 1
      (cd "$download" && sha256sum --strict -c "$file") || return 1
    fi
  done
)

publish_version() {
  local version=$1 arch archive highest current
  local files=()
  for arch in arm64 x86_64; do
    archive="valkey-$version-macos-$arch.tar.gz"
    sha256sum --strict -c "$archive.sha256" || return 1
    files+=("$archive" "$archive.sha256")
  done

  ensure_tag "$version" || return 1
  if ! gh release create "$version" "${files[@]}" --verify-tag --latest=false \
    --title "Valkey $version for macOS" \
    --notes "Unofficial macOS build of Valkey $version, sponsored by OneSchema. Each archive contains source URLs, checksums, and the build commit in SOURCE.txt."; then
    if ! verify_published_assets "$version" "${files[@]}"; then
      echo "::error::Could not verify the existing release assets for $version"
      return 1
    fi
    echo "Release $version already exists with matching assets; continuing to Latest reconciliation"
  fi

  # A concurrent publisher can add a higher release between the lookup and edit.
  while true; do
    highest=$(highest_release) || return 1
    [[ -n $highest ]] || return 1
    gh release edit "$highest" --latest || return 1
    current=$(highest_release) || return 1
    [[ $highest != "$current" ]] || break
  done
}

failed=()
while IFS= read -r version; do
  if ! publish_version "$version"; then
    failed+=("$version")
  fi
done <<< "$planned_versions"

if (( ${#failed[@]} )); then
  echo "::error::Failed to publish Valkey versions: ${failed[*]}"
  exit 1
fi
