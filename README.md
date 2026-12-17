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

`versions.sha256` pins the upstream sources from
[Valkey's published hashes](https://github.com/valkey-io/valkey-hashes/blob/main/README)
and the [OpenSSL release](https://github.com/openssl/openssl/releases/tag/openssl-3.5.10).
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

Use **Run workflow** on `main` for a build that only produces workflow
artifacts. To publish, push a bare version tag (`<version>`, without a `v` prefix) from
the reviewed commit, or manually run the workflow on that tag with a matching
version input. The tag matches the upstream Valkey version and becomes the
release tag. The publisher waits for both builds and refuses to overwrite an
existing GitHub release. Protect release tags so only maintainers can create
or move them.
