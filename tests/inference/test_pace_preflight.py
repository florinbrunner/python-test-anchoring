"""Inert local processes exercise bounds; no SSH, packages, models or jobs."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.slurm import pace_metadata as remote
from scripts.slurm import pace_preflight as local


def sample() -> dict:
    return {
        "schema_version": 1,
        "observed_utc": "2026-11-07T10:00:00+00:00",
        "identity": {"hostname": "login-fixture", "uid": 123, "principal": "fbrunner3"},
        "platform": {"system": "Linux", "architecture": "x86_64", "libc": ["glibc", "2.34"]},
        "known_python": {"path": str(remote.KNOWN_PYTHON), "exists": False},
        "course_root": {
            "components": [
                {"path": str(p), "exists": False} for p in reversed((remote.COURSE, *remote.COURSE.parents))
            ],
            "fresh_root_candidate": False,
            "existing_root_refused": False,
        },
        "tools": {tool: {"path": None, "exists": False} for tool in remote.TOOLS},
        "commands": {
            name: {"argv": [], "exit": None, "status": "unavailable", "stdout": ""}
            for name in local.EXPECTED_COMMANDS
        },
        "nil_documentation": {"documents": [], "support_verified": False},
        "launch_authorized": False,
        "runtime_verified": False,
    }


def frame(data: dict) -> bytes:
    return (remote.BEGIN + "\r\n" + json.dumps(data) + "\r\n" + remote.END + "\r\n").encode()


class PacePreflightTests(unittest.TestCase):
    def test_split_markers_and_discard_authentication(self):
        capture = local.MetadataCapture()
        content = b"Password prompt and unrelated banner\r\n" + frame(sample()) + b"Session closed\n"
        for start in range(0, len(content), 7):
            capture.feed(content[start : start + 7])
        self.assertEqual(capture.result(), sample())
        self.assertNotIn(b"Password", capture.payload)

    def test_incomplete_duplicate_unexpected_and_control_data_refused(self):
        capture = local.MetadataCapture()
        capture.feed((remote.BEGIN + "\n{}").encode())
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            capture.result()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            capture.feed(("\n" + remote.BEGIN + "\n").encode())
        for key, value in [("launch_authorized", True), ("credential_dump", "secret")]:
            data = sample()
            data[key] = value
            with self.assertRaises(ValueError):
                local.validate_metadata(data)
        data = sample()
        data["commands"]["quota"]["stdout"] = "\x1b[0m"
        with self.assertRaises(ValueError):
            local.validate_metadata(data)

    def test_capture_memory_bound_before_and_inside_frame(self):
        for prefix in [b"", (remote.BEGIN + "\n").encode()]:
            capture = local.MetadataCapture()
            with self.assertRaises(ValueError):
                capture.feed(prefix + b"x" * (local.REPORT_LIMIT + 1))

    def test_command_output_limit_and_timeout_reap_children(self):
        row = remote.bounded_command(
            [sys.executable, "-I", "-S", "-c", "import os; os.write(1,b'x'*1000000)"], time.monotonic() + 3
        )
        self.assertEqual(row["status"], "output_limit")
        self.assertEqual(len(row["stdout"]), remote.OUTPUT_LIMIT)
        start = time.monotonic()
        row = remote.bounded_command(
            [sys.executable, "-I", "-S", "-c", "import time; time.sleep(20)"], start + 0.15
        )
        self.assertEqual(row["status"], "timeout")
        self.assertIsNotNone(row["exit"])
        self.assertLess(time.monotonic() - start, 3)

    def test_whole_session_deadline_and_nonzero_refused(self):
        child = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", "import time; time.sleep(20)"], stdout=subprocess.PIPE
        )
        with self.assertRaises(TimeoutError):
            local.read_session(child, io.BytesIO(), seconds=0.15)
        self.assertIsNotNone(child.poll())
        child = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", "raise SystemExit(3)"], stdout=subprocess.PIPE
        )
        with self.assertRaisesRegex(ValueError, "SSH session failed"):
            local.read_session(child, io.BytesIO(), seconds=3)

    def test_descendants_are_stopped_even_after_leader_exit(self):
        process = unittest.mock.Mock()
        process.pid = 912345
        process.poll.return_value = 0
        with patch.object(remote.os, "killpg") as kill:
            remote.stop_child(process)
        kill.assert_called_once_with(912345, remote.signal.SIGKILL)
        process.wait.assert_called_once()

    def test_total_stream_flood_is_bounded(self):
        child = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", "import os; os.write(1,b'banner\\n'*100000)"],
            stdout=subprocess.PIPE,
        )
        display = io.BytesIO()
        with self.assertRaisesRegex(ValueError, "Whole-session output limit"):
            local.read_session(child, display, seconds=3)
        self.assertLessEqual(len(display.getvalue()), local.STREAM_LIMIT)
        self.assertIsNotNone(child.poll())

    def test_user_owned_executable_is_not_invoked(self):
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / "python"
            executable.write_text("inert fixture")
            executable.chmod(0o755)
            self.assertFalse(remote.trusted_executable(executable))

    def test_exclusive_destination_refuses_existing_dangling_and_parent_links(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            target = root / "result.json"
            fd = local.report_directory(target)
            os.close(fd)
            target.write_text("owner evidence")
            with self.assertRaises(FileExistsError):
                local.report_directory(target)
            self.assertEqual(target.read_text(), "owner evidence")
            target.unlink()
            target.symlink_to(root / "absent")
            with self.assertRaises(FileExistsError):
                local.report_directory(target)
            (root / "link").symlink_to(root, target_is_directory=True)
            with self.assertRaises(OSError):
                local.report_directory(root / "link" / "fresh.json")

    def test_course_root_lstat_refuses_dangling_or_existing_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve() / "course"
            with patch.object(remote, "COURSE", root):
                self.assertTrue(remote.course_metadata()["fresh_root_candidate"])
                root.symlink_to(root.parent / "absent")
                self.assertTrue(remote.course_metadata()["existing_root_refused"])
                self.assertFalse(remote.course_metadata()["fresh_root_candidate"])
                root.unlink()
                root.mkdir()
                self.assertTrue(remote.course_metadata()["existing_root_refused"])

    def test_transport_preserves_confinement_and_isolated_startup(self):
        joined = " ".join(local.command("print('fixture')"))
        for token in [
            "tid-pace-policy-check",
            "/run/tid-pace-vpn.pid",
            "128.61.254.151",
            "128.61.254.154",
            "dev tid-pace-tun",
            "ControlMaster=no",
            "ControlPath=none",
            "ForwardAgent=no",
            "StrictHostKeyChecking=yes",
            "/usr/bin/python3 -I -S -B",
            "/root/tid-pace/known-hosts",
        ]:
            self.assertIn(token, joined)
        self.assertNotIn("sbatch", joined)

    def test_noninteractive_collection_refused_before_process_creation(self):
        with patch("sys.stdin.isatty", return_value=False), patch.object(local.subprocess, "Popen") as spawn:
            with self.assertRaisesRegex(ValueError, "manually"):
                local.collect_report(Path("/not-created.json"))
            spawn.assert_not_called()


if __name__ == "__main__":
    unittest.main()
