from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.human_review.storage import ConflictError, ReviewStore, StorageError


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.directory = self.root / "private"

    def tearDown(self):
        self.temp.cleanup()

    def test_persistence_idempotency_revision_and_private_views(self):
        form = {"reviewer": "alice", "packet_id": "1", "submission_id": "first", "rationale": "My finding"}
        with ReviewStore(self.directory) as store:
            store.save_draft({"reviewer": "alice", "packet_id": "1", "rationale": "Draft"})
            first, duplicate = store.submit(form, {"source_commit": "fixed"})
            self.assertFalse(duplicate)
            self.assertEqual(store.submit(form, {"source_commit": "fixed"}), (first, True))
            with self.assertRaises(ConflictError):
                store.submit({**form, "rationale": "Changed"}, {})
            store.submit({**form, "submission_id": "revision", "rationale": "Revision"}, {})
            store.submit({**form, "reviewer": "bob", "submission_id": "bob", "rationale": "Private Bob"}, {})
        with ReviewStore(self.directory) as reopened:
            self.assertEqual(reopened.submit(form, {"source_commit": "fixed"}), (first, True))
            state = reopened.view("alice", ["alice", "bob"], ["1"])
            self.assertEqual(state["drafts"]["1"]["rationale"], "Draft")
            self.assertEqual([record["rationale"] for record in state["records"]], ["My finding", "Revision"])
            self.assertEqual(state["records"][0], first)
            self.assertEqual(state["counts"], {"alice": {"1": 2}, "bob": {"1": 1}})
            self.assertNotIn("Private Bob", json.dumps(state))
        self.assertEqual(os.stat(self.directory).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(self.directory / "state.json").st_mode & 0o777, 0o600)

    def test_exclusive_lifetime_lock(self):
        with ReviewStore(self.directory):
            with self.assertRaises(StorageError):
                ReviewStore(self.directory)
        with ReviewStore(self.directory):
            pass

    def test_rejects_symlink_directories_and_files(self):
        target = self.root / "real"
        target.mkdir()
        link = self.root / "link"
        link.symlink_to(target, target_is_directory=True)
        with self.assertRaises(StorageError):
            ReviewStore(link / "nested")
        self.directory.mkdir()
        state_target = self.root / "target.json"
        state_target.write_text("private content")
        (self.directory / "state.json").symlink_to(state_target)
        with self.assertRaises((OSError, StorageError)):
            ReviewStore(self.directory)
        self.assertEqual(state_target.read_text(), "private content")

    def test_failed_save_does_not_report_or_retain_success(self):
        with ReviewStore(self.directory) as store:
            with patch("scripts.human_review.storage.os.replace", side_effect=OSError("disk failure")):
                with self.assertRaises(OSError):
                    store.save_draft({"reviewer": "alice", "packet_id": "1", "rationale": "Unsaved"})
            self.assertEqual(store.view("alice", ["alice"], ["1"])["drafts"], {})
            self.assertEqual(list(self.directory.glob(".state-*.tmp")), [])

    def test_corruption_is_not_silently_overwritten(self):
        self.directory.mkdir()
        state = self.directory / "state.json"
        state.write_text('{"version": 1, "version": 2}')
        with self.assertRaises(StorageError):
            ReviewStore(self.directory)
        self.assertEqual(state.read_text(), '{"version": 1, "version": 2}')

    def test_uncertain_directory_sync_preserves_idempotency_on_retry(self):
        form = {"reviewer": "alice", "packet_id": "1", "submission_id": "same", "rationale": "Finding"}
        with ReviewStore(self.directory) as store:
            real_fsync = os.fsync
            calls = 0

            def fail_directory_sync(fd):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("Directory sync failed")
                real_fsync(fd)

            with patch("scripts.human_review.storage.os.fsync", side_effect=fail_directory_sync):
                with self.assertRaises(OSError):
                    store.submit(form, {})
            persisted = json.loads((self.directory / "state.json").read_text())["records"][0]
            record, duplicate = store.submit(form, {})
            self.assertTrue(duplicate)
            self.assertEqual(record, persisted)
            self.assertEqual(len(store.view("alice", ["alice"], ["1"])["records"]), 1)


if __name__ == "__main__":
    unittest.main()
