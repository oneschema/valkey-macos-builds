import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("open-update-pr.sh").resolve()
GH = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$CALLS"
case "$2" in
  list) [[ $EXISTING != yes ]] || echo 42 ;;
  create) echo https://github.com/example/valkey/pull/43 ;;
  merge) [[ $MERGE_FAIL != yes ]] ;;
  *) exit 99 ;;
esac
"""
GIT = """#!/usr/bin/env bash
case "$1" in
  diff|show-ref) exit 1 ;;
  rev-parse|write-tree|commit-tree) echo abc ;;
  add|-c) exit 0 ;;
  *) exit 99 ;;
esac
"""


class AutoMergeTests(unittest.TestCase):
    def run_update(self, enabled, existing=False, merge_fails=False):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            for name, script in [("git", GIT), ("gh", GH)]:
                path = work / name
                path.write_text(script)
                path.chmod(0o755)
            calls = work / "calls"
            result = subprocess.run(
                ["bash", str(SCRIPT)], cwd=work, capture_output=True, text=True,
                env=os.environ | {
                    "PATH": f"{work}:{os.environ['PATH']}",
                    "CALLS": str(calls),
                    "AUTO_MERGE": str(enabled).lower(),
                    "EXISTING": "yes" if existing else "no",
                    "MERGE_FAIL": "yes" if merge_fails else "no",
                },
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result.stdout, calls.read_text()

    def test_new_pr_enables_squash_auto_merge(self):
        _, calls = self.run_update(True)
        self.assertIn("pr merge https://github.com/example/valkey/pull/43 --auto --squash", calls)

    def test_existing_pr_warns_if_auto_merge_cannot_be_enabled(self):
        output, calls = self.run_update(True, existing=True, merge_fails=True)
        self.assertNotIn("pr create", calls)
        self.assertIn("pr merge 42 --auto --squash", calls)
        self.assertIn("::warning::Could not enable squash auto-merge", output)

    def test_default_token_never_requests_auto_merge(self):
        output, calls = self.run_update(False)
        self.assertNotIn("pr merge", calls)
        self.assertIn("merges made with GITHUB_TOKEN do not trigger", output)
