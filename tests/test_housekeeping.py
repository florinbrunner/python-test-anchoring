import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

from scripts.housekeeping import REPO, disk_bytes, merged_candidate, reserved


class CleanupTests(unittest.TestCase):
    def test_only_exact_owned_merged_pr_is_disposable(self):
        pr: dict[str, Any] = {
            "merged_at": "2026-11-06",
            "head": {"ref": "admin/alice/34-quality", "sha": "a" * 40, "repo": {"full_name": REPO}},
            "base": {"ref": "main"},
            "user": {"login": "alice"},
        }
        self.assertTrue(merged_candidate(pr["head"]["ref"], "a" * 40, [pr], "alice"))
        self.assertFalse(merged_candidate(pr["head"]["ref"], "b" * 40, [pr], "alice"))
        self.assertFalse(merged_candidate(pr["head"]["ref"], "a" * 40, [pr], "bob"))
        pr["merged_at"] = None
        self.assertFalse(merged_candidate(pr["head"]["ref"], "a" * 40, [pr], "alice"))

    def test_expired_lease_still_reserves_work(self):
        state = {"tasks": {"T001": {"state": "leased", "epoch": 2, "lease": {"expires_at": 1}}}}
        self.assertTrue(reserved("work/alice/T001-e2-a1234567", state))
        state["tasks"]["T001"]["state"] = "done"
        self.assertFalse(reserved("work/alice/T001-e2-a1234567", state))

    def test_disk_counts_ignored_content_once_and_does_not_follow_symlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "project"
            data.mkdir()
            blob = data / ".ignored"
            blob.write_bytes(b"x" * 8192)
            os.link(blob, data / "hardlink")
            outside = root / "unrelated"
            outside.mkdir()
            (outside / "bulk").write_bytes(b"x" * 32768)
            (data / "link").symlink_to(outside, target_is_directory=True)
            self.assertEqual(disk_bytes([data]), disk_bytes([data, data]))
            self.assertGreaterEqual(disk_bytes([data]), blob.stat().st_blocks * 512)
            self.assertLess(disk_bytes([data]), disk_bytes([data, outside]))


class CleanupIntegrationTests(unittest.TestCase):
    def scenario(self, branch, dirty=""):
        from unittest.mock import patch

        from scripts import housekeeping as h

        actor = "florinbrunner"
        head = "a" * 40
        pr = {
            "number": 7,
            "merged": True,
            "merged_at": "2026-11-06",
            "head": {"ref": branch, "sha": head, "repo": {"full_name": REPO}},
            "base": {"ref": "main"},
            "user": {"login": actor},
        }

        def fake_git(*args, **kwargs):
            if args[0] == "for-each-ref":
                return f"{branch} {head}"
            if args[0] == "rev-parse":
                return str(h.ROOT / ".git") if "--git-common-dir" in args else head
            if args[0] == "status":
                return dirty
            return ""

        with (
            patch.object(h, "git", side_effect=fake_git) as commands,
            patch.object(h, "api", side_effect=lambda path: {"login": actor} if path == "user" else pr),
            patch.object(h, "pages", return_value=[pr]),
            patch.object(h, "ledger", return_value={"tasks": {}}),
            patch.object(h, "disk_bytes", return_value=0),
            patch.object(
                h,
                "worktrees",
                return_value=[
                    {
                        "worktree": str(h.ROOT / ".worktrees/nonexistent-fixture"),
                        "branch": f"refs/heads/{branch}",
                    }
                ],
            ),
        ):
            result = h.local_report(clean=True, worktrees_stopped=True)
            self.assertEqual(result["removed"], [])
            self.assertFalse(
                any(
                    c.args[:2] == ("branch", "-D") or c.args[:2] == ("worktree", "remove")
                    for c in commands.call_args_list
                )
            )
            return result

    def test_pr_authorship_does_not_authorize_another_branch_owner(self):
        result = self.scenario("admin/bob/34-quality")
        self.assertTrue(result["findings"])

    def test_ignored_content_keeps_merged_worktree_and_branch(self):
        result = self.scenario("admin/florinbrunner/34-quality", "!! raw-results/")
        self.assertTrue(any("Preserved" in x for x in result["findings"]))
