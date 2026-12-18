import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("open-update-pr.sh").resolve()
GH = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$CALLS"
case "$1 $2" in
  'api --method') printf '%s\\n' "$PULLS" ;;
  'pr create') echo https://github.com/example/valkey/pull/43 ;;
  'pr edit') ;;
  'pr merge') [[ $MERGE_FAIL != yes ]] ;;
  *) exit 99 ;;
esac
"""
GIT = """#!/usr/bin/env bash
case "$1" in
  diff|show-ref) exit 1 ;;
  rev-parse|write-tree|commit-tree) echo abc ;;
  add) exit 0 ;;
  -c) echo git-push >> "$CALLS" ;;
  *) exit 99 ;;
esac
"""


REPO = "example/valkey"


def pull(number, repo, auto_requested=False, has_warning=False):
    return {
        "number": number,
        "head": {"ref": "automation/valkey-updates", "repo": {"full_name": repo}},
        "auto_merge": {} if auto_requested else None,
        "body": "No Valkey-published source checksum for:" if has_warning else None,
    }


class AutoMergeTests(unittest.TestCase):
    def run_update(self, enabled, existing=False, merge_fails=False, unpublished="",
                   auto_requested=False, has_warning=False, fork=False):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            for name, script in [("git", GIT), ("gh", GH)]:
                path = work / name
                path.write_text(script)
                path.chmod(0o755)
            calls = work / "calls"
            pages = []
            if fork:
                pages.append([pull(41, "fork/valkey", auto_requested=True)])
            pages.append([pull(42, REPO, auto_requested, has_warning)] if existing else [])
            result = subprocess.run(
                ["bash", str(SCRIPT)], cwd=work, capture_output=True, text=True,
                env=os.environ | {
                    "PATH": f"{work}:{os.environ['PATH']}",
                    "CALLS": str(calls),
                    "AUTO_MERGE": str(enabled).lower(),
                    "GITHUB_REPOSITORY": REPO,
                    "PULLS": "\n".join(map(json.dumps, pages)),
                    "UNPUBLISHED_VERSIONS": unpublished,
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

    def test_fork_pr_is_ignored_when_creating_update_pr(self):
        _, calls = self.run_update(True, fork=True)
        self.assertIn("head=example:automation/valkey-updates", calls)
        self.assertIn("pr merge https://github.com/example/valkey/pull/43 --auto --squash", calls)
        self.assertNotIn("pr merge 41", calls)

    def test_only_same_repository_pr_is_edited_or_disabled(self):
        _, calls = self.run_update(True, existing=True, fork=True, auto_requested=True,
                                   unpublished="10.0.0")
        self.assertIn("pr merge 42 --disable-auto", calls)
        self.assertIn("pr edit 42", calls)
        self.assertNotIn("pr merge 41", calls)
        self.assertNotIn("pr edit 41", calls)

    def test_default_token_never_requests_auto_merge(self):
        output, calls = self.run_update(False)
        self.assertNotIn("pr merge", calls)
        self.assertIn("merges made with GITHUB_TOKEN do not trigger", output)

    def test_unpublished_hashes_are_listed_on_new_pr_and_block_auto_merge(self):
        output, calls = self.run_update(True, unpublished="10.0.0, 11.0.0")
        self.assertIn("No Valkey-published source checksum for:** 10.0.0, 11.0.0", calls)
        self.assertNotIn("pr merge", calls)
        self.assertIn("Skipping auto-merge: no Valkey-published source checksum for 10.0.0, 11.0.0", output)

    def test_existing_auto_merge_is_disabled_before_pushing_unverified_pins(self):
        _, calls = self.run_update(True, existing=True, unpublished="10.0.0", auto_requested=True)
        self.assertLess(calls.index("pr merge 42 --disable-auto"), calls.index("git-push"))
        self.assertIn("pr edit 42 --body", calls)
        self.assertIn("No Valkey-published source checksum for:** 10.0.0", calls)
        self.assertNotIn("--auto --squash", calls)

    def test_warning_is_cleared_when_all_updated_hashes_are_published(self):
        _, calls = self.run_update(True, existing=True, has_warning=True)
        edits = calls.split("pr edit 42 --body ", 1)[1]
        self.assertNotIn("No Valkey-published source checksum for:", edits)
        self.assertIn("pr merge 42 --auto --squash", calls)
