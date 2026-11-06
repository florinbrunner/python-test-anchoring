import copy
import unittest
from typing import Any

from scripts.pr_policy import check, relevant


class PolicyFixture:
    def setUp(self):
        self.pr: dict[str, Any] = {
            "number": 7,
            "body": "Task: T001\nEpoch: 2\nSession: a1234567-0000-0000-0000-000000000001\nAI-Tools: Codex\n",
            "user": {"login": "alice"},
            "title": "feat: implement data contract",
            "head": {"ref": "work/alice/T001-e2-a1234567", "sha": "a" * 40, "repo": {"full_name": "x/y"}},
            "base": {"ref": "main", "repo": {"full_name": "x/y"}},
        }
        self.state: dict[str, Any] = {
            "tasks": {
                "T001": {
                    "state": "review",
                    "epoch": 2,
                    "lease": {"actor": "alice", "session": "a1234567-0000-0000-0000-000000000001"},
                    "submission": {"pr": 7, "head": "a" * 40},
                    "allowed_paths": ["src/data/**"],
                }
            }
        }

    def runcheck(self, files=None):
        self.state.setdefault("reviews", {"7": {"verdict": "accept", "head": "a" * 40, "actor": "lead"}})
        return check(
            {"pull_request": self.pr},
            self.state,
            files or [{"filename": "src/data/schema.py"}],
            {"maintainers": ["lead"]},
        )


class PRPolicyTests(PolicyFixture, unittest.TestCase):
    def test_valid(self):
        self.assertEqual(self.runcheck(), "T001")

    def test_stale_head(self):
        self.pr["head"]["sha"] = "b" * 40
        with self.assertRaises(AssertionError):
            self.runcheck()

    def test_cancelled(self):
        self.state["tasks"]["T001"]["state"] = "cancelled"
        with self.assertRaises(AssertionError):
            self.runcheck()

    def test_renaming_protected_file_cannot_escape_scope(self):
        with self.assertRaises(AssertionError):
            self.runcheck([{"filename": "src/data/p.py", "previous_filename": ".github/workflows/ci.yml"}])

    def test_wrong_actor(self):
        self.pr["user"]["login"] = "bob"
        with self.assertRaises(AssertionError):
            self.runcheck()

    def test_missing_attribution(self):
        self.pr["body"] = self.pr["body"].replace("AI-Tools: Codex", "")
        with self.assertRaises(AssertionError):
            self.runcheck()


class AdministrativePolicyTests(unittest.TestCase):
    def setUp(self):
        self.event: dict[str, Any] = {
            "pull_request": {
                "number": 7,
                "body": "Task: ADMIN\nDecision: #25\nSession: author-session0001\nAI-Tools: Codex\n",
                "user": {"login": "alice"},
                "title": "chore: update task catalog",
                "head": {
                    "ref": "admin/alice/25-enroll-members",
                    "sha": "a" * 40,
                    "repo": {"full_name": "x/y"},
                },
                "base": {"ref": "main", "repo": {"full_name": "x/y"}},
            }
        }
        self.policy = {"maintainers": ["alice"], "administrative_paths": ["config/tasks.json"]}
        self.state: dict[str, Any] = {
            "reviews": {
                "7": {
                    "verdict": "accept",
                    "head": "a" * 40,
                    "actor": "alice",
                    "session": "reviewer-session01",
                }
            }
        }

    def test_maintainer_can_fix_catalog_without_circular_task(self):
        self.assertEqual(
            check(self.event, self.state, [{"filename": "config/tasks.json"}], self.policy), "ADMIN"
        )

    def test_admin_cannot_change_research(self):
        with self.assertRaises(AssertionError):
            check(self.event, self.state, [{"filename": "config/research.json"}], self.policy)

    def test_nonmaintainer_rejected(self):
        self.event["pull_request"]["user"]["login"] = "bob"
        with self.assertRaises(AssertionError):
            check(self.event, self.state, [{"filename": "config/tasks.json"}], self.policy)


class LeadReviewPolicyTests(PolicyFixture, unittest.TestCase):
    def test_acceptance_for_old_head_does_not_pass(self):
        self.state["reviews"] = {"7": {"verdict": "accept", "head": "b" * 40, "actor": "lead"}}
        with self.assertRaises(AssertionError):
            self.runcheck()

    def test_recovery_blocks_governance(self):
        self.state["reviews"] = {"7": {"verdict": "recovery", "head": "a" * 40, "actor": "lead"}}
        with self.assertRaises(AssertionError):
            self.runcheck()

    def test_unrelated_heartbeat_is_not_relevant_to_this_pr(self):
        before = copy.deepcopy(self.state)
        self.state["tasks"]["T999"] = {"lease": {"progress": "different worker"}}
        self.assertEqual(relevant(before, "T001", 7), relevant(self.state, "T001", 7))

    def test_this_task_reassignment_is_relevant(self):
        before = copy.deepcopy(self.state)
        self.state["tasks"]["T001"]["epoch"] = 3
        self.assertNotEqual(relevant(before, "T001", 7), relevant(self.state, "T001", 7))
