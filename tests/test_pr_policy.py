import copy
import unittest
from scripts.pr_policy import check

class PRPolicyTests(unittest.TestCase):
    def setUp(self):
        self.pr = {"number": 7, "body": "Task: T001\nEpoch: 2\nSession: session-00000001\nAI-Tools: Codex\n",
                   "user": {"login": "alice"}, "head": {"sha": "a"*40, "repo": {"full_name": "x/y"}},
                   "base": {"ref": "main", "repo": {"full_name": "x/y"}}}
        self.state = {"tasks": {"T001": {"state": "review", "epoch": 2,
            "lease": {"actor": "alice", "session": "session-00000001"},
            "submission": {"pr": 7, "head": "a"*40}, "allowed_paths": ["src/data/**"]}}}
    def runcheck(self, files=None):
        return check({"pull_request": self.pr}, self.state, files or [{"filename": "src/data/schema.py"}])
    def test_valid(self): self.assertEqual(self.runcheck(), "T001")
    def test_stale_head(self):
        self.pr["head"]["sha"] = "b"*40
        with self.assertRaises(AssertionError): self.runcheck()
    def test_cancelled(self):
        self.state["tasks"]["T001"]["state"] = "cancelled"
        with self.assertRaises(AssertionError): self.runcheck()
    def test_renaming_protected_file_cannot_escape_scope(self):
        with self.assertRaises(AssertionError): self.runcheck([{"filename":"src/data/p.py", "previous_filename":".github/workflows/ci.yml"}])
    def test_wrong_actor(self):
        self.pr["user"]["login"] = "bob"
        with self.assertRaises(AssertionError): self.runcheck()
    def test_missing_attribution(self):
        self.pr["body"] = self.pr["body"].replace("AI-Tools: Codex", "")
        with self.assertRaises(AssertionError): self.runcheck()

class AdministrativePolicyTests(unittest.TestCase):
    def setUp(self):
        self.event={"pull_request":{"number":7,"body":"Task: ADMIN\nDecision: #25\nAI-Tools: Codex\n",
            "user":{"login":"alice"},"head":{"sha":"a"*40,"repo":{"full_name":"x/y"}},
            "base":{"ref":"main","repo":{"full_name":"x/y"}}}}
        self.policy={"maintainers":["alice"],"administrative_paths":["config/tasks.json"]}
    def test_maintainer_can_fix_catalog_without_circular_task(self):
        self.assertEqual(check(self.event,{},[{"filename":"config/tasks.json"}],self.policy),"ADMIN")
    def test_admin_cannot_change_research(self):
        with self.assertRaises(AssertionError):check(self.event,{},[{"filename":"config/research.json"}],self.policy)
    def test_nonmaintainer_rejected(self):
        self.event["pull_request"]["user"]["login"]="bob"
        with self.assertRaises(AssertionError):check(self.event,{},[{"filename":"config/tasks.json"}],self.policy)
