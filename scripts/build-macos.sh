#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 || ! $1 =~ ^[0-9]+\.[0-9]+\.[0-9]+$ || ! $2 =~ ^(arm64|x86_64)$ ]]; then
  echo "Usage: bash scripts/build-macos.sh VERSION arm64|x86_64 OUTPUT_DIRECTORY" >&2
  exit 1
fi
version=$1
arch=$2
root=$(cd "$(dirname "$0")/.." && pwd)
openssl_version=3.5.10
valkey_tarball=valkey-$version.tar.gz
openssl_tarball=openssl-$openssl_version.tar.gz
valkey_url=https://github.com/valkey-io/valkey/archive/refs/tags/$version.tar.gz
openssl_url=https://github.com/openssl/openssl/releases/download/openssl-$openssl_version/$openssl_tarball

checksum_line() {
  awk -v filename="$1" '$2 == filename { print; count++ } END { if (count != 1) exit 1 }' "$root/versions.sha256"
}

if ! valkey_pin=$(checksum_line "$valkey_tarball"); then
  echo "No unique source checksum for Valkey $version" >&2
  exit 1
fi
openssl_pin=$(checksum_line "$openssl_tarball")

if [[ $(uname -s) != Darwin || $(uname -m) != "$arch" ]]; then
  echo "This build requires a native macOS $arch runner" >&2
  exit 1
fi

export MACOSX_DEPLOYMENT_TARGET=11.0
mkdir -p "$3"
output=$(cd "$3" && pwd)
work=$(mktemp -d)
server_pid=
cleanup() {
  if [[ -n $server_pid ]]; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  rm -rf -- "$work"
}
trap cleanup EXIT
cd "$work"

curl --fail --silent --show-error --location --retry 3 -o "$valkey_tarball" "$valkey_url"
curl --fail --silent --show-error --location --retry 3 -o "$openssl_tarball" "$openssl_url"
printf '%s\n' "$valkey_pin" "$openssl_pin" | shasum -a 256 -c -
tar -xzf "$valkey_tarball"
tar -xzf "$openssl_tarball"

openssl_src=$work/openssl-$openssl_version
openssl_prefix=$work/openssl-install
valkey_src=$work/valkey-$version
stem=valkey-$version-macos-$arch
package=$work/$stem
jobs=$(sysctl -n hw.logicalcpu)
(
  cd "$openssl_src"
  ./Configure "darwin64-$arch-cc" no-shared no-module \
    --prefix="$openssl_prefix" --libdir=lib
  make -j"$jobs"
  make install_sw
)

make -C "$valkey_src" -j"$jobs" BUILD_TLS=yes BUILD_LUA=static MALLOC=libc \
  USE_SYSTEMD=no USE_REDIS_SYMLINKS=no OPENSSL_PREFIX="$openssl_prefix" \
  LIBSSL_LIBS="$openssl_prefix/lib/libssl.a" LIBCRYPTO_LIBS="$openssl_prefix/lib/libcrypto.a"

mkdir -p "$package/bin" "$package/licenses"
for command in server cli benchmark check-aof check-rdb sentinel; do
  source_command=$command
  case "$command" in
    check-aof|check-rdb|sentinel) source_command=server ;;
  esac
  install -m 0755 "$valkey_src/src/valkey-$source_command" "$package/bin/valkey-$command"
done

cp "$valkey_src/COPYING" "$package/licenses/Valkey.txt"
cp "$openssl_src/LICENSE.txt" "$package/licenses/OpenSSL.txt"
cp "$valkey_src/deps/lua/COPYRIGHT" "$package/licenses/Lua.txt"
cp "$valkey_src/deps/fpconv/LICENSE.txt" "$package/licenses/fpconv.txt"
cp "$valkey_src/deps/hdr_histogram/COPYING.txt" "$valkey_src/deps/hdr_histogram/LICENSE.txt" "$package/licenses/"
sed -n '1,/^ \* References:/p' "$valkey_src/deps/linenoise/linenoise.c" > "$package/licenses/linenoise.txt"
if [[ -f $valkey_src/deps/libvalkey/COPYING ]]; then
  cp "$valkey_src/deps/libvalkey/COPYING" "$package/licenses/libvalkey.txt"
else
  cp "$valkey_src/deps/hiredis/COPYING" "$package/licenses/hiredis.txt"
fi
if [[ -f $valkey_src/deps/lz4/LICENSE ]]; then
  cp "$valkey_src/deps/lz4/LICENSE" "$package/licenses/LZ4.txt"
fi
if [[ -f $valkey_src/deps/fast_float/ffc.h ]]; then
  awk '/^#/ { exit } { print }' "$valkey_src/deps/fast_float/ffc.h" > "$package/licenses/fast_float.txt"
fi

for binary in "$package"/bin/*; do
  [[ $(lipo -archs "$binary") == "$arch" ]]
  otool -L "$binary" | awk '
    NR > 1 && $1 !~ /^\/(usr\/lib|System\/Library)\// {
      print "Unexpected dylib: " $0 > "/dev/stderr"
      failed = 1
    }
    END { if (failed || NR < 2) exit 1 }
  '
  xcrun vtool -show-build "$binary" | awk -v target="$MACOSX_DEPLOYMENT_TARGET" '
    $1 == "minos" && $2 == target { found = 1 }
    END { if (!found) exit 1 }
  '
  codesign --force --sign - "$binary"
  codesign --verify --strict "$binary"
done

printf '%s\n' \
  "Unofficial Valkey macOS build sponsored by OneSchema" \
  "Valkey: $valkey_url" "SHA-256: $valkey_pin" \
  "OpenSSL: $openssl_url" "SHA-256: $openssl_pin" \
  "Build commit: $(git -C "$root" rev-parse HEAD 2>/dev/null || echo unknown)" \
  "macOS target: $MACOSX_DEPLOYMENT_TARGET ($arch), TLS with static OpenSSL, system allocator" \
  > "$package/SOURCE.txt"

COPYFILE_DISABLE=1 tar -czf "$output/$stem.tar.gz" -C "$work" "$stem"
(
  cd "$output"
  shasum -a 256 "$stem.tar.gz" > "$stem.tar.gz.sha256"
  shasum -a 256 -c "$stem.tar.gz.sha256"
)
mkdir "$work/smoke"
tar -xzf "$output/$stem.tar.gz" -C "$work/smoke"
bin=$work/smoke/$stem/bin

version_output=$("$bin/valkey-server" --version)
printf '%s\n' "$version_output"
[[ $version_output == *" v=$version "* ]]

"$openssl_prefix/bin/openssl" req -config /dev/null -x509 -newkey rsa:2048 -nodes -days 1 \
  -subj /CN=localhost -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' \
  -keyout key.pem -out cert.pem
ports=$(python3 -c 'import socket; a, b = socket.socket(), socket.socket(); a.bind(("127.0.0.1", 0)); b.bind(("127.0.0.1", 0)); print(a.getsockname()[1], b.getsockname()[1])')
read -r port tls_port <<< "$ports"
"$bin/valkey-server" --bind 127.0.0.1 --port "$port" --tls-port "$tls_port" \
  --tls-cert-file cert.pem --tls-key-file key.pem --tls-ca-cert-file cert.pem \
  --tls-auth-clients no --save "" --appendonly no > server.log 2>&1 &
server_pid=$!
pong=
for _ in {1..50}; do
  if pong=$("$bin/valkey-cli" -h 127.0.0.1 -p "$port" ping 2>/dev/null) && [[ $pong == PONG ]]; then
    break
  fi
  sleep 0.1
done
if [[ $pong != PONG ]]; then
  cat server.log >&2
  exit 1
fi
echo "Plaintext PING: $pong"
tls_pong=$("$bin/valkey-cli" --tls --cacert cert.pem -h 127.0.0.1 -p "$tls_port" ping)
[[ $tls_pong == PONG ]]
echo "TLS PING: $tls_pong"
[[ $("$bin/valkey-cli" -h 127.0.0.1 -p "$port" eval 'return 42' 0) == 42 ]]
"$bin/valkey-cli" -h 127.0.0.1 -p "$port" shutdown nosave
wait "$server_pid"
server_pid=
