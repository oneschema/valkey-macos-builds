# Valkey for macOS

Unofficial Valkey binaries sponsored by OneSchema. These are not official
Valkey project releases. The build supports Valkey major versions **7**, **8**,
and **9** on Apple Silicon (arm64) and Intel (x86-64). See
[`versions.sha256`](versions.sha256) for exact pinned versions and the
[releases page](https://github.com/oneschema/valkey-macos-builds/releases) for published builds.
The compiler targets macOS 11.0; CI runs on macOS 15.

Each [release](https://github.com/oneschema/valkey-macos-builds/releases) includes
two `valkey-<version>-macos-<arch>.tar.gz` archives and matching `.sha256`
sidecars. The six `valkey-*` commands are in the archive's `bin/` directory.
TLS uses statically linked OpenSSL 3.5 LTS; no Homebrew libraries are required.
The binaries are ad-hoc signed, not Developer ID signed or notarized.

## Install with mise

Add this to a macOS project's `mise.toml`, replacing `<version>` with an exact published version:

```toml
[tools]
"http:valkey" = { version = "<version>", url = 'https://github.com/oneschema/valkey-macos-builds/releases/download/{{ version }}/valkey-{{ version }}-macos-{{ arch(x64="x86_64") }}.tar.gz', checksum_url = 'https://github.com/oneschema/valkey-macos-builds/releases/download/{{ version }}/valkey-{{ version }}-macos-{{ arch(x64="x86_64") }}.tar.gz.sha256' }
```

```bash
mise install
mise exec -- valkey-server --version
```

For aqua, use a custom registry entry with `type: github_release` and
`repo_owner: oneschema`, `repo_name: valkey-macos-builds`. Match the asset
`valkey-{{.Version}}-macos-{{.Arch}}.tar.gz` with `amd64: x86_64` in
`replacements`, and use `darwin/amd64` and `darwin/arm64` in
`supported_envs`. Map each command to its archive-relative `bin/` path
under the archive's top-level directory and set the checksum asset to
`{{.Asset}}.sha256` (SHA-256, `regexp` format, pattern
`^([A-Fa-f0-9]{64})`). Then install `oneschema/valkey-macos-builds@<version>`
from that registry. This does not change the official Linux Aqua recipe.

## Build and release

`versions.sha256` pins the upstream source archives for Valkey and
[OpenSSL](https://github.com/openssl/openssl/releases/tag/openssl-3.5.10).
The build verifies both downloads before extraction, checks architecture,
deployment target and each executable's linked libraries, and smoke-tests
the unpacked archive with plaintext and TLS PING and Lua evaluation.
Each archive includes license notices and a `SOURCE.txt` with source URLs,
SHA-256 pins, and the build's git commit.

With Xcode Command Line Tools and Python 3 installed, build locally on a Mac.
Replace `<version>` with an exact Valkey version from `versions.sha256`:

```bash
bash scripts/build-macos.sh '<version>' "$(uname -m)" dist
```

**Valkey updates** runs daily and on demand from `main`. It hashes the
source tarball for the newest stable tag in each major starting at 7 and
uses the `automation/valkey-updates` branch for a single update PR. It checks
new pins against [Valkey's published hashes](https://github.com/valkey-io/valkey-hashes/blob/main/README)
and warns when no hash is available. If any updated version lacks a
published source checksum, the workflow lists it in the PR body and does
not auto-merge. Investigate those pins before merging manually.

To enable unattended updates, install a GitHub App on this repository only,
with repository permissions **Contents: Read and write**, **Pull requests:
Read and write**, and **Metadata: Read-only**. Set the repository Actions
variable `VALKEY_BOT_APP_ID` to the App ID and the repository Actions secret
`VALKEY_BOT_APP_PRIVATE_KEY` to its private key. The workflow mints a
short-lived token scoped to this repository. If the App isn't configured,
it uses the optional `VALKEY_BOT_TOKEN` bot PAT, then `GITHUB_TOKEN`.

In repository settings, enable **Allow auto-merge** and **Allow squash
merging**. Require pull requests and the `macos-checks-status` check on
`main` so the App or PAT waits for the builds; don't grant a direct-push
bypass. An App or PAT triggers PR CI and the release workflow's push event
on merge. If release policy requires human sign-off, set at least one
required approving review on `main`; auto-merge will wait for it.
The default `GITHUB_TOKEN` requires permission to create PRs,
may require a human to approve PR workflow runs, and skips auto-merge
because its merge would not trigger the release workflow.

**macOS release** builds and publishes pinned versions that have neither a
tag nor a release when `versions.sha256` changes on `main`. Run it on
`main` with a blank version to publish missing pins on demand, or enter a
version to build artifacts without publishing. To publish an existing bare
version tag (`<version>`, without a `v` prefix), push the tag or run the
workflow on that tag. The publisher verifies both archives, creates new tags
at the built commit, and reserves GitHub's **Latest** label for the highest
published stable version. If tag protection is enabled, allow GitHub Actions
to create the release tags. If publishing fails, rerun the failed release
job so it reuses the original build artifacts. It verifies any existing tag
and release assets before resuming; it never moves a tag or replaces assets.
