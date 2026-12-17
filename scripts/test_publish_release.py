import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


PUBLISH = Path(__file__).with_name("publish-release.sh").resolve()

GH = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$CALLS"
case "$1 $2" in
  'release view')
    [[ $3 == 7.2.17 || $3 == 9.2.2 ]] && echo false
    ;;
  'release download')
    cp -- "$3"-remote/* "$5/"
    ;;
  'api --method')
    [[ $* == *ref=refs/tags/10.0.0* ]] && exit 0
    touch "$TAG_CREATED"
    exit 1
    ;;
  'release create')
    [[ $3 == 10.0.0 ]]
    ;;
  'release edit')
    exit 0
    ;;
  'api --paginate')
    echo 10.0.0
    ;;
  *) exit 99 ;;
esac
"""

GIT = """#!/usr/bin/env bash
case "$3" in
  refs/tags/7.2.17) printf 'expected-commit\\t%s\\n' "$3" ;;
  refs/tags/8.1.13) printf 'wrong-commit\\t%s\\n' "$3" ;;
  refs/tags/9.2.2)
    if [[ -e $TAG_CREATED ]]; then
      printf 'tag-object\\t%s\\nexpected-commit\\t%s\\n' "$3" "$4"
    fi
    ;;
  refs/tags/10.0.0) printf 'expected-commit\\t%s\\n' "$3" ;;
  *) exit 99 ;;
esac
"""


class PublishTests(unittest.TestCase):
    def test_release_races_do_not_skip_remaining_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name, script in [("gh", GH), ("git", GIT)]:
                path = work / name
                path.write_text(script)
                path.chmod(0o755)

            for version in ["7.2.17", "8.1.13", "9.2.2", "10.0.0"]:
                remote = work / f"{version}-remote"
                remote.mkdir()
                for arch in ["arm64", "x86_64"]:
                    name = f"valkey-{version}-macos-{arch}.tar.gz"
                    (work / name).write_bytes(b"artifact")
                    digest = hashlib.sha256(b"artifact").hexdigest()
                    sidecar = f"{digest}  {name}\n"
                    (work / f"{name}.sha256").write_text(sidecar)
                    (remote / f"{name}.sha256").write_text(sidecar)
                    (remote / name).write_bytes(b"corrupt" if version == "9.2.2" else b"artifact")

            result = subprocess.run(
                ["bash", str(PUBLISH)], cwd=work, capture_output=True, text=True,
                env=os.environ | {
                    "PATH": f"{work}:{os.environ['PATH']}",
                    "CALLS": str(work / "calls"),
                    "TAG_CREATED": str(work / "tag-created"),
                    "GH_REPO": "example/valkey",
                    "BUILD_COMMIT": "expected-commit",
                    "REF_TYPE": "branch",
                    "VERSIONS": json.dumps(["7.2.17", "8.1.13", "9.2.2", "10.0.0"]),
                },
            )

            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("Release 7.2.17 already exists with matching assets", result.stdout)
            self.assertIn("Tag 8.1.13 resolves to wrong-commit", result.stdout)
            self.assertIn("Could not verify the existing release assets for 9.2.2", result.stdout)
            self.assertIn("Failed to publish Valkey versions: 8.1.13 9.2.2", result.stdout)
            calls = (work / "calls").read_text()
            self.assertIn("release create 7.2.17 ", calls)
            self.assertIn("release download 7.2.17 ", calls)
            self.assertNotIn("release create 8.1.13 ", calls)
            self.assertIn("ref=refs/tags/9.2.2 -f sha=expected-commit", calls)
            self.assertIn("release create 9.2.2 ", calls)
            self.assertIn("release create 10.0.0 ", calls)
            self.assertEqual(calls.count("release edit 10.0.0 --latest"), 2)
