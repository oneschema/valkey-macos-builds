import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import urlopen

UPSTREAM = "https://github.com/valkey-io/valkey"
HASHES = "https://raw.githubusercontent.com/valkey-io/valkey-hashes/main/README"
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
PIN = re.compile(rf"[0-9a-f]{{64}}  valkey-({VERSION})\.tar\.gz")


def version_key(version):
    return tuple(map(int, version.split(".")))


def pins(lines):
    result = {}
    for index, line in enumerate(lines):
        fields = line.split()
        if fields and fields[-1].startswith("valkey-"):
            match = PIN.fullmatch(line)
            if not match:
                raise ValueError(f"Invalid Valkey pin: {line}")
            version = match[1]
            major = version_key(version)[0]
            if major in result or major < 7:
                raise ValueError(f"Unexpected Valkey pin for major {major}")
            result[major] = (index, version)
    if not result:
        raise ValueError("No Valkey pins")
    return result


def latest(tags):
    result = {}
    for tag in tags:
        if re.fullmatch(VERSION, tag):
            key = version_key(tag)
            old = result.get(key[0])
            if key[0] >= 7 and (old is None or key > version_key(old)):
                result[key[0]] = tag
    return result


def update(lines, tags, checksum):
    current = pins(lines)
    updated = lines.copy()
    for major, version in sorted(latest(tags).items()):
        if major in current and version_key(version) <= version_key(current[major][1]):
            continue
        line = f"{checksum(version)}  valkey-{version}.tar.gz"
        if major in current:
            updated[current[major][0]] = line
        else:
            updated.insert(max(index for index, _ in pins(updated).values()) + 1, line)
    return updated


def published_checksum(manifest, url):
    hashes = set()
    for line in manifest.splitlines():
        fields = line.split()
        if len(fields) == 5 and fields[0] == "hash" and fields[4] == url:
            if fields[2] != "sha256" or not re.fullmatch(r"[0-9a-f]{64}", fields[3]):
                raise ValueError(f"Invalid published checksum for {url}")
            hashes.add(fields[3])
    if len(hashes) > 1:
        raise ValueError(f"Conflicting published checksums for {url}")
    return next(iter(hashes), None)


def source_checksum(version, unpublished=None):
    url = f"{UPSTREAM}/archive/refs/tags/{version}.tar.gz"
    with urlopen(HASHES, timeout=60) as response:
        expected = published_checksum(response.read().decode(), url)
    digest = hashlib.sha256()
    with urlopen(url, timeout=60) as response:
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
    actual = digest.hexdigest()
    if expected is None:
        print(f"::warning::No Valkey-published source checksum for {version}")
        if unpublished is not None:
            unpublished.append(version)
    elif actual != expected:
        raise ValueError(f"Source checksum does not match Valkey's published hash for {version}")
    else:
        print(f"Verified Valkey {version} against its published source checksum")
    return actual


def main():
    command, filename = sys.argv[1:]
    path = Path(filename)
    lines = path.read_text().splitlines()
    if command == "list":
        for _, version in sorted(pins(lines).values(), key=lambda pin: version_key(pin[1])):
            print(version)
    elif command == "update":
        refs = subprocess.check_output(
            ["git", "ls-remote", "--tags", "--refs", UPSTREAM + ".git"], text=True
        )
        tags = [line.split()[1].removeprefix("refs/tags/") for line in refs.splitlines()]
        if not (candidates := latest(tags)):
            raise ValueError("No stable upstream tags found")
        print("Newest upstream stable tags:", ", ".join(candidates[i] for i in sorted(candidates)))
        unpublished = []
        updated = update(lines, tags, lambda version: source_checksum(version, unpublished))
        if lines != updated:
            path.write_text("\n".join(updated) + "\n")
        else:
            print("No newer Valkey pins")
        if output := os.environ.get("GITHUB_OUTPUT"):
            with open(output, "a") as stream:
                print(f"unpublished-versions={', '.join(unpublished)}", file=stream)
    else:
        raise ValueError(f"Unknown command: {command}")


if __name__ == "__main__":
    main()
