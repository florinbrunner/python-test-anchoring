import base64
import copy
import hashlib
import json
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from coordination.core import Rejected, eligible, initial, transition, validate
from coordination.github import GitHub

POLICY = {
    "members": ["alice", "bob", "carol"],
    "maintainers": ["alice"],
    "max_active": 12,
    "max_per_member": 4,
    "max_review_backlog": 6,
    "lease_seconds": 3600,
    "max_attempt_seconds": 21600,
}


def catalog(n=20):
    return [
        {"id": f"T{i:03}", "title": "task", "depends_on": [], "resources": [], "gate": None} for i in range(n)
    ]


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.state = initial(catalog())
        self.count = 0

    def cmd(self, action="claim", task="T000", **kw):
        self.count += 1
        return dict(
            action=action, task=task, op=f"operation-{self.count:016}", session="session-0000000000001", **kw
        )

    def apply(self, command, actor="alice", now=100):
        self.state, result = transition(self.state, command, actor, now, POLICY)
        return result

    def claim(self):
        return self.apply(self.cmd())

    def submit(self):
        self.claim()
        return self.apply(self.cmd("submit", epoch=1, pr=7, evidence=self.evidence()))

    def evidence(self, **kw):
        return dict(
            {
                "pr": 7,
                "author": "alice",
                "state": "open",
                "same_repository": True,
                "base": "main",
                "head": "a" * 40,
            },
            **kw,
        )

    def test_claim_excludes_second_worker(self):
        self.claim()
        with self.assertRaises(Rejected):
            self.apply(self.cmd(), "bob")

    def test_expired_worker_cannot_renew(self):
        self.claim()
        with self.assertRaises(Rejected):
            self.apply(self.cmd("renew", epoch=1, note="real progress"), now=3700)

    def test_reclaim_fences_old_epoch(self):
        self.claim()
        self.apply(self.cmd(), now=3700)
        with self.assertRaises(Rejected):
            self.apply(self.cmd("release", epoch=1, note="handoff"), now=3701)

    def test_expired_session_can_claim_new_attempt(self):
        self.claim()
        r = self.apply(self.cmd(), now=3700)
        self.assertEqual(r["epoch"], 2)

    def test_dependency_blocks(self):
        self.state["tasks"]["T001"]["depends_on"] = ["T000"]
        with self.assertRaises(Rejected):
            self.apply(self.cmd(task="T001"))

    def test_cycle_rejected(self):
        self.state["tasks"]["T000"]["depends_on"] = ["T001"]
        self.state["tasks"]["T001"]["depends_on"] = ["T000"]
        with self.assertRaises(Rejected):
            validate(self.state)

    def test_missing_dependency_rejected(self):
        self.state["tasks"]["T000"]["depends_on"] = ["unknown"]
        with self.assertRaises(Rejected):
            validate(self.state)

    def test_one_task_per_session(self):
        self.claim()
        with self.assertRaises(Rejected):
            self.apply(self.cmd(task="T001"))

    def test_member_cap(self):
        for i in range(4):
            c = self.cmd(task=f"T{i:03}")
            c["session"] = f"worker-{i:016}"
            self.apply(c)
        c = self.cmd(task="T005")
        c["session"] = "worker-extra00000000"
        with self.assertRaises(Rejected):
            self.apply(c)

    def test_global_cap(self):
        for i in range(12):
            c = self.cmd(task=f"T{i:03}")
            c["session"] = f"worker-{i:016}"
            self.apply(c, ["alice", "bob", "carol"][i // 4])
        c = self.cmd(task="T013")
        c["session"] = "worker-extra00000000"
        with self.assertRaisesRegex(Rejected, "Global"):
            self.apply(c)

    def test_exclusive_resource(self):
        for i in range(2):
            self.state["tasks"][f"T{i:03}"]["resources"] = ["gpu"]
        self.claim()
        c = self.cmd(task="T001")
        c["session"] = "different-session001"
        with self.assertRaisesRegex(Rejected, "resource"):
            self.apply(c, "bob")

    def test_review_reserves_resource(self):
        for i in range(2):
            self.state["tasks"][f"T{i:03}"]["resources"] = ["schema"]
        self.submit()
        c = self.cmd(task="T001")
        c["session"] = "different-session001"
        with self.assertRaisesRegex(Rejected, "resource"):
            self.apply(c, "bob")

    def test_review_backpressure(self):
        for i in range(6):
            self.state["tasks"][f"T{i:03}"]["state"] = "review"
        with self.assertRaisesRegex(Rejected, "backlog"):
            self.apply(self.cmd(task="T010"))

    def test_idempotent_claim(self):
        c = self.cmd()
        first = self.apply(c)
        second = self.apply(c)
        self.assertTrue(second["replayed"])
        self.assertEqual(first["epoch"], second["epoch"])
        self.assertEqual(len(self.state["events"]), 1)

    def test_op_cannot_change_intent_or_actor(self):
        c = self.cmd()
        self.apply(c)
        with self.assertRaises(Rejected):
            self.apply(dict(c, task="T001"))
        with self.assertRaises(Rejected):
            self.apply(c, "bob")

    def test_submit_retry_with_new_observation_keeps_original_receipt(self):
        self.claim()
        c = self.cmd("submit", epoch=1, pr=7, evidence=self.evidence())
        self.apply(c)
        r = self.apply(dict(c, evidence=self.evidence(head="b" * 40)))
        self.assertTrue(r["replayed"])
        self.assertEqual(r["submission"]["head"], "a" * 40)

    def test_historical_receipts_do_not_mutate(self):
        self.claim()
        receipt = copy.deepcopy(self.state["events"][0])
        self.apply(self.cmd("renew", epoch=1, note="tests implemented"), now=500)
        self.assertEqual(receipt, self.state["events"][0])
        self.assertEqual(self.state["operations"][receipt["command"]["op"]]["result"], receipt["result"])

    def test_unknown_principal(self):
        with self.assertRaises(Rejected):
            self.apply(self.cmd(), "mallory")

    def test_wrong_session_and_principal(self):
        self.claim()
        c = self.cmd("release", epoch=1, note="handoff")
        with self.assertRaises(Rejected):
            self.apply(c, "bob")
        c["session"] = "different-session001"
        with self.assertRaises(Rejected):
            self.apply(c)

    def test_gate_only_maintainer_can_enable(self):
        self.state["tasks"]["T000"]["gate"] = "human approval"
        with self.assertRaises(Rejected):
            self.claim()
        c = self.cmd("enable", note="Approved bounded dry run")
        with self.assertRaises(Rejected):
            self.apply(c, "bob")
        self.apply(c)
        self.claim()

    def test_cancel_fences_submit(self):
        self.claim()
        self.apply(self.cmd("cancel", note="Owner cancelled work"))
        with self.assertRaises(Rejected):
            self.apply(self.cmd("submit", epoch=1, pr=7, evidence=self.evidence()))

    def test_attempt_lifetime(self):
        self.claim()
        for now in range(3000, 21001, 3000):
            self.apply(self.cmd("renew", epoch=1, note="concrete progress"), now=now)
        self.assertEqual(self.state["tasks"]["T000"]["lease"]["expires_at"], 21700)
        with self.assertRaises(Rejected):
            self.apply(self.cmd("renew", epoch=1, note="still running"), now=21700)

    def test_complete_requires_exact_merged_head(self):
        self.submit()
        c = self.cmd("complete", pr=7, evidence=self.evidence(merged=True, merge_commit="c" * 40))
        with self.assertRaises(Rejected):
            self.apply(c, "bob")
        with self.assertRaises(Rejected):
            self.apply(dict(c, evidence=self.evidence(merged=False)))
        with self.assertRaises(Rejected):
            self.apply(dict(c, evidence=self.evidence(merged=True, head="b" * 40)))
        self.state["reviews"] = {"7": {"verdict": "accept", "head": "a" * 40}}
        self.apply(c)
        self.assertEqual(self.state["tasks"]["T000"]["state"], "done")

    def test_completed_task_cannot_reopen(self):
        self.state["tasks"]["T000"]["state"] = "done"
        with self.assertRaises(Rejected):
            self.apply(self.cmd("reopen", note="change result after done"))

    def test_review_refresh_keeps_pr(self):
        self.submit()
        self.apply(self.cmd("submit", epoch=1, pr=7, evidence=self.evidence(head="b" * 40)), now=10000)
        with self.assertRaises(Rejected):
            self.apply(self.cmd("submit", epoch=1, pr=8, evidence=self.evidence(pr=8)))

    def test_reopen_increments_epoch(self):
        self.submit()
        self.apply(
            self.cmd(
                "reopen",
                note="Closed old PR; new attempt needed",
                evidence=self.evidence(state="closed", merged=False),
            )
        )
        self.assertEqual(self.state["tasks"]["T000"]["epoch"], 2)

    def test_release_preserves_progress_handoff_event(self):
        self.claim()
        self.apply(self.cmd("release", epoch=1, note="blocked on domain review"))
        self.assertTrue(eligible(self.state, self.state["tasks"]["T000"], 101))
        self.assertEqual(self.state["events"][-1]["command"]["note"], "blocked on domain review")


class MemoryRemote(GitHub):
    """Transport fault injection: transaction succeeded, response was lost."""

    def __init__(self):
        self.state = initial(catalog())
        self.head = "h0"
        self.attempts = 0

    def api(self, endpoint, method="GET", payload=None, accept=None):
        return {"login": "alice"}, 100

    def read_file(self, path, ref):
        return POLICY, 100

    def read(self):
        return self.head, json.loads(json.dumps(self.state)), 100

    def commit(self, parent, state, message, valid_before):
        self.attempts += 1
        if parent != self.head:
            raise RuntimeError("non-fast-forward")
        self.head = "h1"
        self.state = json.loads(json.dumps(state))
        raise RuntimeError("response lost after successful ref update")


class TransportTests(unittest.TestCase):
    def test_lost_response_reconciles_once(self):
        remote = MemoryRemote()
        with patch("coordination.github.time.sleep"):
            result = remote.transact(
                {"action": "claim", "task": "T000", "op": "operation-00000001", "session": "session-00000001"}
            )
        self.assertTrue(result["replayed"])
        self.assertEqual(remote.attempts, 1)
        self.assertEqual(remote.state["tasks"]["T000"]["epoch"], 1)
        self.assertEqual(result["current_task"]["state"], "leased")


class EventCheckpointTests(unittest.TestCase):
    def command(self, **changes):
        return {
            "action": "checkpoint-events",
            "task": "_events",
            "op": "checkpoint-operation01",
            "note": "Reviewed event checkpoint under maintenance decision",
            "evidence": {"ledger_parent": "a" * 40},
            **changes,
        }

    def history(self):
        state = initial(catalog(2))
        commands: list[dict[str, Any]] = [
            dict(action="claim", task="T000", session="historical-session01"),
            dict(
                action="release",
                task="T000",
                session="historical-session01",
                epoch=1,
                note="Completed setup λ; released for the next worker",
            ),
            dict(
                action="intake-claim",
                task="_intake",
                issue=24,
                version="b" * 64,
                session="historical-intake01",
                evidence={"issue": 24, "version": "b" * 64},
            ),
            dict(
                action="intake-ack",
                task="_intake",
                issue=24,
                version="b" * 64,
                session="historical-intake01",
                epoch=1,
                disposition="waiting",
                note="Waiting for the owner's remaining decision",
                evidence={"issue": 24, "version": "b" * 64},
            ),
            dict(action="sync-catalog", task="_catalog", evidence={"catalog": catalog(2)}),
            dict(
                action="review",
                task="_review",
                pr=7,
                head="c" * 40,
                session="historical-review01",
                verdict="accept",
                note="Checked the scoped diff and regression evidence",
                evidence={
                    "pr": 7,
                    "head": "c" * 40,
                    "base": "main",
                    "state": "open",
                    "same_repository": True,
                    "task": "ADMIN",
                    "author": "alice",
                    "author_session": "historical-author01",
                },
            ),
        ]
        for index, command in enumerate(commands):
            command["op"] = f"historical-operation-{index:04}"
            state, _ = transition(state, command, "alice", 100 + index, POLICY)
        return state, commands

    def test_preserves_state_and_957_receipts_with_exact_segment_digest(self):
        state, commands = self.history()
        # Trusted history fixture: more equivalent catalog receipts, without quadratic setup.
        template = state["events"][4]
        for index in range(len(state["events"]), 957):
            event = copy.deepcopy(template)
            command = event["command"]
            command["op"] = f"historical-operation-{index:04}"
            event["at"] = 100 + index
            event["result"]["op"] = command["op"]
            state["events"].append(event)
            state["operations"][command["op"]] = {
                "fingerprint": hashlib.sha256(
                    json.dumps(
                        ["alice", {k: v for k, v in command.items() if k != "evidence"}], sort_keys=True
                    ).encode()
                ).hexdigest(),
                "result": copy.deepcopy(event["result"]),
            }
        state["future_metadata"] = {"preserve": ["Unicode λ", {"value": None}]}
        state["tasks"]["T001"].update(
            state="review",
            epoch=23,
            gate="Human scientific decision remains pending",
            lease={"actor": "bob", "session": "reserved-session001", "expires_at": 4000},
            submission={"pr": 8, "head": "d" * 40, "submitted_at": 999},
        )
        original = copy.deepcopy(state)
        updated, result = transition(state, self.command(), "alice", 2000, POLICY)
        self.assertEqual(state, original)
        self.assertEqual(
            {k: v for k, v in updated.items() if k not in {"events", "operations", "event_checkpoints"}},
            {k: v for k, v in original.items() if k not in {"events", "operations"}},
        )
        self.assertEqual(
            {k: v for k, v in updated["operations"].items() if k != self.command()["op"]},
            original["operations"],
        )
        checkpoint = result["checkpoint"]
        self.assertEqual(checkpoint, updated["event_checkpoints"][0])
        self.assertEqual(checkpoint["parent"], "a" * 40)
        self.assertEqual(checkpoint["path"], "ledger.json")
        self.assertEqual(checkpoint["event_count"], 957)
        self.assertEqual((checkpoint["earliest_at"], checkpoint["latest_at"]), (100, 1056))
        expected_bytes = json.dumps(original["events"], sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(checkpoint["events_sha256"], hashlib.sha256(expected_bytes).hexdigest())
        self.assertEqual(
            updated["events"], [{"at": 2000, "actor": "alice", "command": self.command(), "result": result}]
        )
        # Every historical action keeps its original receipt, including the now-stale claim.
        for command in commands + [state["events"][-1]["command"]]:
            replayed, receipt = transition(updated, command, "alice", 3000, POLICY)
            self.assertEqual(replayed, updated)
            self.assertEqual(receipt, dict(original["operations"][command["op"]]["result"], replayed=True))

    def test_rejects_nonmaintainer_missing_anchor_empty_segment_and_short_note(self):
        state, _ = self.history()
        for actor, command, original in (
            ("bob", self.command(), state),
            ("alice", self.command(evidence={}), state),
            ("alice", self.command(evidence={"ledger_parent": "coordination"}), state),
            ("alice", self.command(note="short"), state),
            ("alice", self.command(), initial(catalog(1))),
        ):
            with self.subTest(actor=actor, command=command), self.assertRaises(Rejected):
                transition(original, command, actor, 2000, POLICY)

    def test_checkpoint_replay_and_fingerprints_keep_existing_guards(self):
        state, commands = self.history()
        command = self.command()
        updated, receipt = transition(state, command, "alice", 2000, POLICY)
        repeated, replay = transition(
            updated, dict(command, evidence={"ledger_parent": "b" * 40}), "alice", 3000, POLICY
        )
        self.assertEqual(repeated, updated)
        self.assertEqual(replay, dict(receipt, replayed=True))
        for changed, actor in (
            (dict(command, note="A different maintenance decision"), "alice"),
            (command, "bob"),
            (dict(commands[0], task="T001"), "alice"),
            (commands[0], "bob"),
        ):
            with self.subTest(command=changed, actor=actor), self.assertRaises(Rejected):
                transition(updated, changed, actor, 3000, POLICY)
        with self.assertRaisesRegex(Rejected, "Lease belongs"):
            transition(
                updated,
                dict(
                    action="renew",
                    task="T000",
                    session="historical-session01",
                    epoch=1,
                    op="stale-worker-renew01",
                    note="Attempted renewal after release",
                ),
                "alice",
                3000,
                POLICY,
            )

    def test_ordinary_transitions_preserve_metadata_and_next_checkpoint_appends(self):
        state, _ = self.history()
        state, _ = transition(state, self.command(), "alice", 2000, POLICY)
        previous = copy.deepcopy(state["event_checkpoints"])
        # Ordinary protocol-1 clients deep-copy unknown fields, as before this addition.
        state, _ = transition(
            state,
            dict(action="claim", task="T000", session="replacement-session01", op="replacement-claim01"),
            "bob",
            2001,
            POLICY,
        )
        self.assertEqual(state["event_checkpoints"], previous)
        old_events = copy.deepcopy(state["events"])
        state, result = transition(
            state,
            self.command(op="second-checkpoint01", evidence={"ledger_parent": "d" * 40}),
            "alice",
            2002,
            POLICY,
        )
        self.assertEqual(state["event_checkpoints"][:-1], previous)
        self.assertEqual(result["checkpoint"]["event_count"], len(old_events))
        self.assertEqual(len(state["events"]), 1)


class EventCheckpointTransportTests(unittest.TestCase):
    def remote(self):
        remote = MemoryRemote()
        remote.head = "a" * 40
        remote.state, _ = EventCheckpointTests().history()
        return remote

    def test_uncertain_success_replays_without_another_checkpoint(self):
        remote = self.remote()
        command = EventCheckpointTests().command()
        original = copy.deepcopy(command)
        with patch("coordination.github.time.sleep"):
            result = remote.transact(command)
        self.assertTrue(result["replayed"])
        self.assertEqual(remote.attempts, 1)
        self.assertEqual(len(remote.state["event_checkpoints"]), 1)
        self.assertEqual(command, original)

    def test_cas_race_rebinds_parent_and_includes_racing_event(self):
        remote = self.remote()
        published: list[bool] = []

        def commit(parent, state, message, valid_before):
            self.assertEqual(valid_before, 220)
            if not published:
                remote.head = "b" * 40
                remote.state, _ = transition(
                    remote.state,
                    dict(action="claim", task="T001", session="racing-session0001", op="racing-claim00001"),
                    "bob",
                    100,
                    POLICY,
                )
                published.append(False)
                raise RuntimeError("Ref changed")
            self.assertEqual(parent, "b" * 40)
            self.assertEqual(state["event_checkpoints"][-1]["parent"], parent)
            self.assertEqual(state["event_checkpoints"][-1]["event_count"], 7)
            remote.state = state
            remote.head = "c" * 40
            return remote.head

        command = EventCheckpointTests().command(evidence={"ledger_parent": "f" * 40})
        with patch.object(remote, "commit", side_effect=commit), patch("coordination.github.time.sleep"):
            result = remote.transact(command)
        self.assertEqual(result["checkpoint"]["parent"], "b" * 40)
        self.assertEqual(len(remote.state["event_checkpoints"]), 1)
        self.assertEqual(remote.state["tasks"]["T001"]["lease"]["actor"], "bob")

    def test_checkpoint_still_uses_single_parent_nonforce_and_publication_window(self):
        remote = GitHub("x/y")
        parent = "a" * 40
        for observed_parent, server_now, publish in (
            (parent, 189, True),
            (parent, 190, False),
            ("b" * 40, 100, False),
        ):
            responses = [
                ({"tree": {"sha": "tree"}}, 100),
                ({"sha": "new-tree"}, 100),
                ({"sha": "c" * 40}, 100),
                ({"object": {"sha": observed_parent}}, server_now),
                ({}, server_now),
            ]
            with self.subTest(parent=observed_parent, server_now=server_now):
                with patch.object(remote, "api", side_effect=responses) as api:
                    if publish:
                        remote.commit(parent, {}, "checkpoint-events", 220)
                    else:
                        with self.assertRaisesRegex(RuntimeError, "publication window"):
                            remote.commit(parent, {}, "checkpoint-events", 220)
                    self.assertEqual(api.call_args_list[2].args[2]["parents"], [parent])
                    if publish:
                        self.assertEqual(api.call_args.args[1:], ("PATCH", {"sha": "c" * 40, "force": False}))
                    else:
                        self.assertFalse(any(call.args[1:2] == ("PATCH",) for call in api.call_args_list))


class CatalogTests(unittest.TestCase):
    def test_primary_freeze_does_not_unlock_unfrozen_secondary_artifacts(self):
        specs = json.loads((Path(__file__).resolve().parents[1] / "config/tasks.json").read_text())
        state = initial(specs)
        for task in state["tasks"].values():
            task["state"] = "done"
        for name in ("T013", "T014", "T016", "T017", "T018"):
            state["tasks"][name]["state"] = "ready"
            state["tasks"][name]["gate"] = None
        claim = {
            "action": "claim",
            "task": "T013",
            "op": "staged-freeze-claim01",
            "session": "staged-freeze-session01",
        }
        # Primary freezing can proceed while secondary artifacts remain unready.
        state, _ = transition(state, claim, "alice", 100, POLICY)
        self.assertEqual(state["tasks"]["T013"]["state"], "leased")
        state["tasks"]["T013"]["state"] = "done"
        state["tasks"]["T014"]["state"] = "done"
        # Even after primary generation, BugsInPy and final analysis remain gated.
        for name in ("T016", "T018"):
            isolated = copy.deepcopy(state)
            for dependency in isolated["tasks"][name]["depends_on"]:
                if dependency != "T017":
                    isolated["tasks"][dependency]["state"] = "done"
            with self.subTest(task=name), self.assertRaisesRegex(Rejected, "incomplete dependencies"):
                transition(
                    isolated, dict(claim, task=name, op=f"staged-{name}-claim01"), "alice", 100, POLICY
                )
        state["tasks"]["T017"]["state"] = "done"
        state, _ = transition(state, dict(claim, task="T016", op="staged-T016-claim02"), "alice", 100, POLICY)
        self.assertEqual(state["tasks"]["T016"]["state"], "leased")

    def test_pending_gate_description_refreshes_without_opening_it(self):
        specs = catalog(1)
        specs[0]["gate"] = "Old approval description"
        state = initial(specs)
        specs[0]["gate"] = "Lead approves frozen evidence"
        cmd: dict[str, Any] = {
            "action": "sync-catalog",
            "task": "_catalog",
            "op": "gate-description001",
            "evidence": {"catalog": specs},
        }
        updated, _ = transition(state, cmd, "alice", 100, POLICY)
        self.assertEqual(updated["tasks"]["T000"]["gate"], specs[0]["gate"])
        self.assertFalse(eligible(updated, updated["tasks"]["T000"], 100))
        state["tasks"]["T000"]["epoch"] = 1
        with self.assertRaises(Rejected):
            transition(state, cmd, "alice", 100, POLICY)

    def test_catalog_does_not_reclose_enabled_gate(self):
        specs = catalog(1)
        specs[0]["gate"] = "Lead approval"
        state = initial(specs)
        state["tasks"]["T000"]["gate"] = None
        cmd: dict[str, Any] = {
            "action": "sync-catalog",
            "task": "_catalog",
            "op": "gate-description001",
            "evidence": {"catalog": specs},
        }
        updated, _ = transition(state, cmd, "alice", 100, POLICY)
        self.assertIsNone(updated["tasks"]["T000"]["gate"])

    def test_catalog_cannot_silently_remove_pending_gate(self):
        specs = catalog(1)
        specs[0]["gate"] = "Lead approval"
        state = initial(specs)
        specs[0]["gate"] = None
        cmd: dict[str, Any] = {
            "action": "sync-catalog",
            "task": "_catalog",
            "op": "gate-description001",
            "evidence": {"catalog": specs},
        }
        updated, _ = transition(state, cmd, "alice", 100, POLICY)
        self.assertEqual(updated["tasks"]["T000"]["gate"], "Lead approval")

    def test_add_task_and_idempotent_retry(self):
        state = initial(catalog(2))
        cmd: dict[str, Any] = {
            "action": "sync-catalog",
            "task": "_catalog",
            "op": "catalog-operation001",
            "evidence": {"catalog": catalog(3)},
        }
        state, _ = transition(state, cmd, "alice", 100, POLICY)
        self.assertEqual(len(state["tasks"]), 3)
        _, result = transition(state, cmd, "alice", 100, POLICY)
        self.assertTrue(result["replayed"])

    def test_cannot_remove_or_rewrite_started_work(self):
        state = initial(catalog(2))
        cmd: dict[str, Any] = {
            "action": "sync-catalog",
            "task": "_catalog",
            "op": "catalog-operation001",
            "evidence": {"catalog": catalog(1)},
        }
        with self.assertRaises(Rejected):
            transition(state, cmd, "alice", 100, POLICY)
        state["tasks"]["T000"]["epoch"] = 1
        changed = catalog(2)
        changed[0]["title"] = "changed scope"
        cmd["evidence"]["catalog"] = changed
        with self.assertRaises(Rejected):
            transition(state, cmd, "alice", 100, POLICY)

    def test_ready_retry_allows_spacing_only_and_preserves_history(self):
        specs = catalog(1)
        specs[0].update(title="Review20 tasks", acceptance=["Use2 reviewers", "Keep seeds11/22/33"])
        state = initial(specs)
        state, _ = transition(
            state,
            dict(action="claim", task="T000", op="spacing-claim00001", session="spacing-session001"),
            "alice",
            100,
            POLICY,
        )
        state, _ = transition(
            state,
            dict(
                action="release",
                task="T000",
                op="spacing-release01",
                session="spacing-session001",
                epoch=1,
                note="Setup smoke complete; no research work performed",
            ),
            "alice",
            101,
            POLICY,
        )
        original = copy.deepcopy(state)
        specs[0].update(title="Review 20 tasks", acceptance=["Use 2 reviewers", "Keep seeds 11/22/33"])
        cmd = dict(
            action="sync-catalog", task="_catalog", op="spacing-catalog01", evidence={"catalog": specs}
        )
        updated, _ = transition(state, cmd, "alice", 102, POLICY)
        self.assertEqual(state, original)
        self.assertEqual(updated["events"][:-1], original["events"])
        self.assertEqual(updated["tasks"]["T000"]["epoch"], 1)
        self.assertEqual(updated["tasks"]["T000"]["acceptance"], specs[0]["acceptance"])
        self.assertIsNone(updated["tasks"]["T000"]["lease"])
        again, result = transition(updated, cmd, "alice", 103, POLICY)
        self.assertTrue(result["replayed"])
        self.assertEqual(again, updated)

    def test_spacing_exception_rejects_semantic_structure_and_gate_edits(self):
        specs = catalog(1)
        specs[0].update(
            title="Review20 tasks", acceptance=["Use2 reviewers", "Keep seeds11/22/33"], gate="Wait1 approval"
        )
        state = initial(specs)
        state["tasks"]["T000"]["epoch"] = 2
        edits = [
            {"title": "Review 21 tasks"},
            {"acceptance": ["Use 3 reviewers", "Keep seeds 11/22/33"]},
            {"acceptance": ["Use2 reviewers Keep seeds11/22/33"]},
            {"acceptance": ["Keep seeds11/22/33", "Use2 reviewers"]},
            {"acceptance": [["Use2 reviewers"], "Keep seeds11/22/33"]},
            {"gate": "Wait 1 approval"},
            {"resources": ["other-resource"]},
        ]
        for edit in edits:
            with self.subTest(edit=edit):
                proposed = copy.deepcopy(specs)
                proposed[0].update(edit)
                cmd = dict(
                    action="sync-catalog",
                    task="_catalog",
                    op="spacing-reject001",
                    evidence={"catalog": proposed},
                )
                with self.assertRaises(Rejected):
                    transition(state, cmd, "alice", 100, POLICY)

    def test_spacing_exception_rejects_active_completed_or_reserved_tasks(self):
        specs = catalog(1)
        specs[0]["title"] = "Review20 tasks"
        original = initial(specs)
        specs[0]["title"] = "Review 20 tasks"
        cmd = dict(
            action="sync-catalog", task="_catalog", op="spacing-reject002", evidence={"catalog": specs}
        )
        for fields in (
            {"state": "leased"},
            {"state": "review"},
            {"state": "done"},
            {"state": "cancelled"},
            {"lease": {"actor": "bob"}},
            {"submission": {"pr": 7}},
        ):
            with self.subTest(fields=fields):
                state = copy.deepcopy(original)
                state["tasks"]["T000"].update(epoch=2, **fields)
                with self.assertRaises(Rejected):
                    transition(state, cmd, "alice", 100, POLICY)

    def test_member_cannot_edit_catalog(self):
        cmd: dict[str, Any] = {
            "action": "sync-catalog",
            "task": "_catalog",
            "op": "catalog-operation001",
            "evidence": {"catalog": catalog(2)},
        }
        with self.assertRaises(Rejected):
            transition(initial(catalog(2)), cmd, "bob", 100, POLICY)


class ReviewCapacityTests(unittest.TestCase):
    def test_already_claimed_worker_can_submit_despite_backlog(self):
        state = initial(catalog(8))
        cmd: dict[str, Any] = {
            "action": "claim",
            "task": "T000",
            "op": "review-cap-claim001",
            "session": "session-00000001",
        }
        state, _ = transition(state, cmd, "alice", 100, POLICY)
        for i in range(1, 7):
            state["tasks"][f"T{i:03}"]["state"] = "review"
        cmd = dict(
            cmd,
            action="submit",
            op="review-cap-submit01",
            epoch=1,
            pr=7,
            evidence={
                "pr": 7,
                "author": "alice",
                "base": "main",
                "state": "open",
                "same_repository": True,
                "head": "a" * 40,
            },
        )
        state, _ = transition(state, cmd, "alice", 101, POLICY)
        self.assertEqual(state["tasks"]["T000"]["state"], "review")

    def test_cannot_reassign_mergeable_review(self):
        state = initial(catalog(1))
        state["tasks"]["T000"].update(state="review", submission={"pr": 7, "head": "a" * 40})
        cmd: dict[str, Any] = {
            "action": "reopen",
            "task": "T000",
            "op": "review-reopen-0001",
            "note": "Reassign stale review",
        }
        with self.assertRaisesRegex(Rejected, "Close"):
            transition(state, cmd, "alice", 100, POLICY)


class LedgerTransportSizeTests(unittest.TestCase):
    def test_small_file_contents_route_is_unchanged(self):
        remote = GitHub("x/y")
        with patch.object(remote, "api", return_value=({"events": []}, 123)) as api:
            state, now = remote.read_file("config/coordination.json", "a" * 40)
        self.assertEqual(state, {"events": []})
        self.assertEqual(now, 123)
        self.assertEqual(api.call_args.kwargs["accept"], "application/vnd.github.raw+json")

    def blob_fixture(self):
        state = {"retained": "x" * 1_100_000}
        raw = json.dumps(state).encode()
        sha = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        responses = [
            ({"tree": {"sha": "b" * 40}}, 121),
            (
                {
                    "truncated": False,
                    "tree": [{"path": "ledger.json", "type": "blob", "mode": "100644", "sha": sha}],
                },
                122,
            ),
            (
                {
                    "encoding": "base64",
                    "sha": sha,
                    "size": len(raw),
                    "content": base64.encodebytes(raw).decode(),
                },
                123,
            ),
        ]
        return state, responses

    def test_large_immutable_ledger_uses_verified_blob(self):
        expected, responses = self.blob_fixture()
        remote = GitHub("x/y")
        with patch.object(remote, "api", side_effect=responses) as api:
            state, now = remote.read_file("ledger.json", "a" * 40)
        self.assertEqual(state, expected)
        self.assertEqual(now, 123)
        self.assertEqual(api.call_args_list[0].args, ("repos/x/y/git/commits/" + "a" * 40,))
        self.assertTrue(all("/contents/" not in call.args[0] for call in api.call_args_list))

    def test_incomplete_foreign_or_corrupt_ledger_is_refused(self):
        for field, value in (
            ("truncated", True),
            ("missing", None),
            ("duplicate", None),
            ("mode", "120000"),
            ("type", "tree"),
            ("encoding", "utf-8"),
            ("sha", "c" * 40),
            ("size", 1),
            ("content", "e30="),
        ):
            with self.subTest(field=field):
                _, responses = self.blob_fixture()
                if field == "truncated":
                    responses[1][0][field] = value
                elif field == "missing":
                    responses[1][0]["tree"] = []
                elif field == "duplicate":
                    responses[1][0]["tree"] *= 2
                elif field in ("mode", "type"):
                    responses[1][0]["tree"][0][field] = value
                else:
                    responses[2][0][field] = value
                    if field == "content":
                        responses[2][0]["size"] = 2  # Same declared size, wrong Git identity.
                with patch.object(GitHub, "api", side_effect=responses):
                    with self.assertRaises(RuntimeError):
                        GitHub("x/y").read_file("ledger.json", "a" * 40)


class LeadReviewFixture:
    def setUp(self):
        self.state = initial(catalog(2))
        self.state["tasks"]["T000"].update(
            state="review",
            epoch=1,
            lease={"actor": "bob", "session": "author-session0001"},
            submission={"pr": 7, "head": "a" * 40, "submitted_at": 100},
        )
        self.count = 0

    def command(self, verdict="accept", head="a" * 40):
        self.count += 1
        return {
            "action": "review",
            "task": "_review",
            "pr": 7,
            "head": head,
            "session": "reviewer-session01",
            "verdict": verdict,
            "note": "Verified scoped diff and regression evidence",
            "op": f"review-operation-{self.count:04}",
            "evidence": {
                "pr": 7,
                "head": head,
                "base": "main",
                "state": "open",
                "same_repository": True,
                "task": "T000",
                "epoch": 1,
                "author": "bob",
            },
        }

    def apply(self, command, actor="alice"):
        self.state, r = transition(self.state, command, actor, 100, POLICY)
        return r["review"]


class LeadReviewTests(LeadReviewFixture, unittest.TestCase):
    def test_lead_can_refresh_teammate_head_without_stealing_identity(self):
        original = copy.deepcopy(self.state["tasks"]["T000"]["lease"])
        self.apply(self.command(head="b" * 40))
        self.assertEqual(self.state["tasks"]["T000"]["submission"]["head"], "b" * 40)
        self.assertEqual(self.state["tasks"]["T000"]["lease"], original)

    def test_nonlead_cannot_record_review(self):
        with self.assertRaises(Rejected):
            self.apply(self.command(), "bob")

    def test_author_session_cannot_self_review(self):
        c = self.command()
        c["session"] = "author-session0001"
        with self.assertRaises(Rejected):
            self.apply(c)

    def test_moved_head_and_wrong_epoch_rejected(self):
        c = self.command()
        c["evidence"]["head"] = "b" * 40
        with self.assertRaises(Rejected):
            self.apply(c)
        c = self.command()
        c["evidence"]["epoch"] = 2
        with self.assertRaises(Rejected):
            self.apply(c)

    def test_two_author_fix_rounds_then_recovery(self):
        self.assertEqual(self.apply(self.command("changes"))["fix_rounds"], 1)
        self.assertEqual(self.apply(self.command("changes", "b" * 40))["fix_rounds"], 2)
        self.assertEqual(self.apply(self.command("changes", "c" * 40))["verdict"], "recovery")
        with self.assertRaisesRegex(Rejected, "Recovery required"):
            self.apply(self.command("accept", "c" * 40))

    def test_same_head_and_duplicate_operation_do_not_consume_rounds(self):
        c = self.command("changes")
        self.apply(c)
        self.apply(c)
        self.assertEqual(self.apply(self.command("changes"))["fix_rounds"], 1)

    def test_one_diagnosed_recovery_then_replace_instead_of_looping(self):
        self.apply(self.command("recovery"))
        self.assertEqual(self.apply(self.command("resume"))["recoveries"], 1)
        self.apply(self.command("recovery"))
        with self.assertRaisesRegex(Rejected, "split or replace"):
            self.apply(self.command("resume"))

    def test_accept_after_second_fix_response_allowed(self):
        self.apply(self.command("changes"))
        self.apply(self.command("changes", "b" * 40))
        self.assertEqual(self.apply(self.command("accept", "c" * 40))["verdict"], "accept")

    def test_admin_review_still_needs_distinct_session(self):
        c = self.command()
        c["evidence"].update(task="ADMIN", author="alice", author_session=c["session"])
        with self.assertRaises(Rejected):
            self.apply(c)
        c["session"] = "fresh-reviewer-0001"
        self.assertEqual(self.apply(c)["verdict"], "accept")


class RecoveryBoundTests(LeadReviewFixture, unittest.TestCase):
    def test_recovery_does_not_grant_another_fix_round(self):
        self.apply(self.command("changes"))
        self.apply(self.command("changes", "b" * 40))
        self.apply(self.command("changes", "c" * 40))
        r = self.apply(self.command("resume", "c" * 40))
        self.assertEqual(r["fix_rounds"], 2)
        self.assertEqual(self.apply(self.command("changes", "d" * 40))["verdict"], "recovery")

    def test_admin_missing_author_session_rejected(self):
        c = self.command()
        c["evidence"].update(task="ADMIN", author="alice")
        with self.assertRaisesRegex(Rejected, "implementation Session"):
            self.apply(c)


class IntakeTests(unittest.TestCase):
    def setUp(self):
        from coordination.intake import snapshot

        self.issue = {
            "number": 24,
            "title": "Owner question",
            "body": "Choose a budget",
            "state": "open",
            "user": {"login": "alice"},
            "comments": 0,
            "labels": [],
            "html_url": "https://github.com/x/y/issues/24",
        }
        self.evidence = snapshot(self.issue, [])["evidence"]
        self.state = initial(catalog(1))
        self.counter = 0

    def command(self, action="intake-claim", **changes):
        self.counter += 1
        return {
            "action": action,
            "task": "_intake",
            "issue": 24,
            "version": self.evidence["version"],
            "evidence": self.evidence,
            "session": "intake-session0001",
            "op": f"intake-operation-{self.counter:04}",
            **changes,
        }

    def apply(self, command, actor="alice", now=100):
        self.state, result = transition(self.state, command, actor, now, POLICY)
        return result

    def test_only_lead_and_one_consumer(self):
        with self.assertRaises(Rejected):
            self.apply(self.command(), actor="bob")
        self.apply(self.command())
        with self.assertRaises(Rejected):
            self.apply(self.command(session="different-session1"))

    def test_ack_revision_and_replay(self):
        self.apply(self.command())
        command = self.command(
            "intake-ack", epoch=1, disposition="waiting", note="Waiting for the owner to specify the budget"
        )
        self.apply(command)
        self.assertTrue(self.apply(command)["replayed"])
        with self.assertRaises(Rejected):
            self.apply(self.command())

    def test_expired_and_reclaimed_session_fenced(self):
        self.apply(self.command())
        with self.assertRaises(Rejected):
            self.apply(
                self.command(
                    "intake-ack", epoch=1, disposition="handled", note="Recorded answer in the existing task"
                ),
                now=1000,
            )
        self.apply(self.command(session="different-session1"), now=1000)
        with self.assertRaises(Rejected):
            self.apply(
                self.command(
                    "intake-ack", epoch=1, disposition="handled", note="Recorded answer in the existing task"
                ),
                now=1001,
            )

    def test_stale_observation_rejected(self):
        with self.assertRaises(Rejected):
            self.apply(self.command(version="f" * 64))

    def test_edits_deletion_closed_issue_and_labels(self):
        from coordination.intake import snapshot

        original = self.evidence["version"]
        self.issue["labels"] = [{"name": "intake:pending"}]
        self.assertEqual(snapshot(self.issue, [])["evidence"]["version"], original)
        self.issue["comments"] = 1
        comment = {
            "id": 4,
            "user": {"login": "alice"},
            "body": "Choose A",
            "updated_at": "one",
            "html_url": "https://github.com/x/y/issues/24#issuecomment-4",
        }
        first = snapshot(self.issue, [comment])["evidence"]["version"]
        comment["body"] = "Choose B"
        self.assertNotEqual(snapshot(self.issue, [comment])["evidence"]["version"], first)
        self.issue["comments"] = 0
        self.assertNotEqual(snapshot(self.issue, [])["evidence"]["version"], first)
        self.issue["state"] = "closed"
        self.assertNotEqual(snapshot(self.issue, [])["evidence"]["version"], original)
        self.issue["comments"] = 1
        with self.assertRaises(RuntimeError):
            snapshot(self.issue, [])

    def test_baseline_never_consumes_comment_or_overwrites_receipt(self):
        self.apply(self.command("intake-baseline", evidence={"items": [self.evidence]}))
        self.assertEqual(self.state["intake"]["24"]["receipt"]["disposition"], "baseline")
        invalid = dict(self.evidence, sources=[{}, {}])
        with self.assertRaises(Rejected):
            self.apply(self.command("intake-baseline", evidence={"items": [invalid]}))


class IntakeTransportTests(unittest.TestCase):
    def test_replayed_claim_reports_current_replacement_not_historical_authority(self):
        remote = MemoryRemote()
        command = {
            "action": "intake-claim",
            "task": "_intake",
            "issue": 24,
            "version": "a" * 64,
            "session": "intake-session0001",
            "op": "intake-replay00001",
            "evidence": {"issue": 24, "version": "a" * 64},
        }
        with patch("coordination.github.time.sleep"):
            first = remote.transact(command)
        self.assertEqual(first["current_intake"]["epoch"], 1)
        remote.state["intake"]["24"]["epoch"] = 2
        remote.state["intake"]["24"]["lease"]["session"] = "newer-session00001"
        result = remote.transact(command)
        self.assertTrue(result["replayed"])
        self.assertEqual(result["intake"]["epoch"], 1)
        self.assertEqual(result["current_intake"]["epoch"], 2)
        self.assertEqual(result["server_time"], 100)
