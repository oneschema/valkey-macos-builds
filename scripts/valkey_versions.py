import hashlib
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import urlopen

UPSTREAM = "https://github.com/valkey-io/valkey"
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


def source_checksum(version):
    digest = hashlib.sha256()
    with urlopen(f"{UPSTREAM}/archive/refs/tags/{version}.tar.gz", timeout=60) as response:
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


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
        updated = update(lines, tags, source_checksum)
        if lines != updated:
            path.write_text("\n".join(updated) + "\n")
        else:
            print("No newer Valkey pins")
    else:
        raise ValueError(f"Unknown command: {command}")


if __name__ == "__main__":
    main()
