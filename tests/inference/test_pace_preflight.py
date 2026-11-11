"""Inert local processes exercise bounds; no SSH, packages, models or jobs."""

from __future__ import annotations

import ast
import base64
import copy
import csv
import hashlib
import inspect
import io
import json
import os
import shutil
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from contextlib import ExitStack, contextmanager, redirect_stdout
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, ClassVar
from unittest.mock import patch

from scripts.slurm import install_course_cpu as ordinary_install
from scripts.slurm import pace_admission as admission_remote
from scripts.slurm import pace_directory_review as directory_remote
from scripts.slurm import pace_directory_review_validation as directory_validation
from scripts.slurm import pace_export as export
from scripts.slurm import pace_followup as followup
from scripts.slurm import pace_followup_validation as followup_validation
from scripts.slurm import pace_home as home_remote
from scripts.slurm import pace_home_quota as home_quota
from scripts.slurm import pace_home_validation as home_validation
from scripts.slurm import pace_install as install
from scripts.slurm import pace_launch as launch
from scripts.slurm import pace_layout as layout
from scripts.slurm import pace_metadata as remote
from scripts.slurm import pace_preflight as local
from scripts.slurm import pace_provision as provision
from scripts.slurm import pace_runtime as runtime
from scripts.slurm import pace_storage as storage_remote
from scripts.slurm import pace_storage_validation as storage_validation
from scripts.slurm import pace_trampoline as trampoline
from scripts.slurm import pace_wheels as wheels


def native_home_observation():
    """Archived bytes in an explicitly fresh inert fixture; never runtime evidence."""
    path = Path(__file__).resolve().parents[2] / "records/compute/2026-11-10-home-assessment/report.json"
    data = json.loads(path.read_text())["metadata"]
    now = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()

    def refresh(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"started_utc", "finished_utc", "observed_utc"}:
                    value[key] = now
                else:
                    refresh(child)
        elif isinstance(value, list):
            for child in value:
                refresh(child)

    refresh(data)
    return data


def native_quota_text():
    return json.dumps(native_home_observation())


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
    def test_producer_separates_unterminated_authentication_prompt(self):
        for prompt in ["Password: ", "Password: \r", "Password: \r\n"]:
            with self.subTest(prompt=repr(prompt)):
                output = io.StringIO()
                output.write(prompt)
                with (
                    patch.object(remote, "collect", return_value=sample()),
                    patch.object(remote.signal, "signal"),
                    patch.object(remote.signal, "alarm"),
                    redirect_stdout(output),
                ):
                    remote.main()
                capture = local.MetadataCapture()
                content = output.getvalue().encode()
                for start in range(0, len(content), 7):
                    capture.feed(content[start : start + 7])
                self.assertEqual(capture.result(), sample())
                self.assertNotIn(b"Password", capture.payload)

    def test_fixed_diagnostics_do_not_echo_external_exception_text(self):
        capture = local.MetadataCapture()
        capture.feed((remote.BEGIN + '\n{"secret": invalid}\n' + remote.END + "\n").encode())
        with self.assertRaises(local.CollectionError) as invalid_json:
            capture.result()
        for error, expected in [
            (invalid_json.exception, "Invalid metadata JSON"),
            (local.CollectionError("Invalid metadata end"), "Invalid metadata end"),
            (ValueError("secret authentication text"), "ValueError"),
            (OSError("secret authentication text"), "OSError"),
            (json.JSONDecodeError("secret authentication text", "secret", 0), "JSONDecodeError"),
        ]:
            with (
                self.subTest(error=type(error).__name__),
                patch.object(sys, "argv", ["pace_preflight", "collect", "--report", "/unused.json"]),
                patch.object(local, "collect_report", side_effect=error),
                self.assertRaises(SystemExit) as raised,
            ):
                local.main()
            self.assertEqual(
                str(raised.exception),
                "Collection incomplete: " + expected + ". No successful report; tell the lead.",
            )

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
        data["commands"]["quota"]["stdout"] = "\x1b[2J"
        with self.assertRaises(ValueError):
            local.validate_metadata(data)

    def test_quota_sgr_preserved_in_frame_and_json_evidence(self):
        data = sample()
        data["commands"]["quota"]["stdout"] = "\x1b[91mICE Storage\x1b[m\n\x1b[94m232 / 300 GB\x1b[m\n"
        capture = local.MetadataCapture()
        capture.feed(b"Password prompt\r\n" + frame(data))
        recovered = capture.result()
        self.assertEqual(recovered, data)
        serialized = json.dumps(recovered)
        self.assertNotIn("\x1b", serialized)
        self.assertEqual(json.loads(serialized), data)
        self.assertNotIn(b"Password", capture.payload)

    def test_quota_other_controls_and_sgr_in_other_fields_refused(self):
        for control in ["\x1b[2J", "\x1b]0;title\x07", "\x1b[31m\x08", "\x1b[?25l", "\x00"]:
            with self.subTest(control=repr(control)):
                data = sample()
                data["commands"]["quota"]["stdout"] = control
                with self.assertRaises(ValueError):
                    local.validate_metadata(data)
        for location in ["identity", "path", "argv", "other_stdout"]:
            with self.subTest(location=location):
                data = sample()
                if location == "identity":
                    data["identity"]["hostname"] = "\x1b[31mhost"
                elif location == "path":
                    data["known_python"]["realpath"] = "\x1b[31m/path"
                elif location == "argv":
                    data["commands"]["quota"]["argv"] = ["\x1b[31mquota"]
                else:
                    data["commands"]["slurm_help"]["stdout"] = "\x1b[31mhelp"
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


class PaceAdmissionTests(unittest.TestCase):
    @unittest.skipUnless(hasattr(signal, "SIGALRM"), "POSIX payload alarm required")
    def test_hard_alarm_aborts_slow_path_observation_without_later_work_or_frame(self):
        previous_handler = signal.getsignal(signal.SIGALRM)
        output = io.StringIO()
        events = []

        def slow_stat(_path):
            events.append("path-read-started")
            time.sleep(10)
            self.fail("Payload deadline did not interrupt the path read")

        started = time.monotonic()
        try:
            with (
                patch.object(admission_remote, "HARD_SECONDS", 1),
                patch.object(Path, "lstat", slow_stat),
                patch.object(admission_remote, "filesystem_metadata") as filesystem,
                patch.object(admission_remote, "run_command") as command,
                patch.object(admission_remote, "cgroup_metadata") as cgroup,
                redirect_stdout(output),
                self.assertRaisesRegex(SystemExit, "Read-only admission observation incomplete"),
            ):
                admission_remote.main()
            filesystem.assert_not_called()
            command.assert_not_called()
            cgroup.assert_not_called()
            self.assertEqual(events, ["path-read-started"])
            self.assertEqual(output.getvalue(), "")
            self.assertLess(time.monotonic() - started, 5)
            self.assertEqual(signal.alarm(0), 0)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous_handler)

    def test_v2_capture_preserves_v1_and_discards_authentication_bytes(self):
        data = self.admission_validation_sample()
        content = (
            "Password: \n"
            + admission_remote.BEGIN
            + "\n"
            + json.dumps(data)
            + "\n"
            + admission_remote.END
            + "\n"
        ).encode()
        capture = local.MetadataCapture("admission-v2")
        for index in range(0, len(content), 7):
            capture.feed(content[index : index + 7])
        self.assertEqual(capture.result(), data)
        self.assertNotIn(b"Password", capture.payload)
        legacy = local.MetadataCapture()
        legacy.feed(frame(sample()))
        self.assertEqual(legacy.result(), sample())
        wrong = local.MetadataCapture("admission-v2")
        wrong.feed(frame(sample()))
        with self.assertRaisesRegex(local.CollectionError, "Incomplete"):
            wrong.result()
        duplicate = local.MetadataCapture("admission-v2")
        raw = json.dumps(data).replace('"schema_version": 2', '"schema_version": 2, "schema_version": 2')
        duplicate.feed((admission_remote.BEGIN + "\n" + raw + "\n" + admission_remote.END + "\n").encode())
        with self.assertRaisesRegex(local.CollectionError, "Duplicate"):
            duplicate.result()

    def test_fixed_read_only_commands_and_inherited_limit_requests(self):
        self.assertEqual(
            set(admission_remote.COMMANDS), {"quota", "association", "qos", "partition", "config"}
        )
        self.assertEqual(admission_remote.COMMANDS["quota"], ["/opt/pace-common/bin/pace-quota"])
        for name in ("association", "qos"):
            self.assertEqual(
                admission_remote.COMMANDS[name][:3], ["/opt/slurm/26.05.4/bin/sacctmgr", "-r", "-nP"]
            )
            self.assertNotIn("WOPLimits", " ".join(admission_remote.COMMANDS[name]))
        self.assertIn("name=coc-ice,coc-cpu", admission_remote.COMMANDS["qos"])
        self.assertEqual(
            admission_remote.COMMANDS["partition"],
            ["/opt/slurm/26.05.4/bin/scontrol", "-o", "show", "partition", "coc-cpu"],
        )
        self.assertEqual(admission_remote.HARD_SECONDS, 155)

    def test_config_projection_preserves_exact_selected_lines_and_unknown_fields(self):
        raw = "AuthInfo = fixture-secret\nClusterName = ice-slurm\nKillWait = 30\nKillWait = 40\nTaskPlugin = task/cgroup\n"
        selected = admission_remote.project_output("config", raw)
        self.assertNotIn("fixture-secret", selected)
        self.assertEqual(selected, raw.split("\n", 1)[1])
        fields = admission_remote.parse_fields("config", selected, "ok")
        self.assertEqual(fields["ClusterName"], "ice-slurm")
        self.assertIsNone(fields["KillWait"])
        self.assertIsNone(fields["SLURM_CONF"])
        for status in ("timeout", "output_limit", "invalid", "unavailable", "nonzero"):
            self.assertTrue(
                all(
                    value is None
                    for value in admission_remote.parse_fields("config", selected, status).values()
                )
            )
        self.assertIsNone(admission_remote.parse_fields("config", "KillWait =\n", "ok")["KillWait"])

    def test_partition_and_account_rows_refuse_missing_duplicate_and_truncated_identity(self):
        output = admission_remote.project_output(
            "partition", "PartitionName=coc-cpu State=UP Nodes=private-node MaxTime=00:30:00\n"
        )
        self.assertNotIn("private-node", output)
        self.assertEqual(admission_remote.parse_fields("partition", output, "ok")["State"], "UP")
        self.assertIsNone(admission_remote.parse_fields("partition", output + output, "ok")["State"])
        values = ["ice-slurm", "coc", "fbrunner3", "", "coc-ice", "", "", "", "", "", "", ""]
        row = "|".join(values) + "\n"
        parsed = admission_remote.parse_fields("association", row, "ok")["rows"]
        self.assertIsNone(parsed[0]["MaxTRES"])
        for broken in (row + row, row.replace("fbrunner3", "other"), "ice-slurm|coc|\n"):
            self.assertIsNone(admission_remote.parse_fields("association", broken, "ok")["rows"])
        qos = "coc-ice|" + "|" * (len(admission_remote.QOS_FIELDS) - 1) + "\n"
        self.assertIsNone(admission_remote.parse_fields("qos", qos, "ok")["rows"])

    def test_mount_selection_is_longest_component_match_without_policy_inference(self):
        rows = (
            "1 0 0:1 / / rw - rootfs rootfs rw\n"
            "2 1 8:1 / /storage rw - xfs /dev/example rw\n"
            "3 2 8:2 / /storage/ice1 rw - gpfs fixture rw\n"
            "4 2 8:3 / /storage/ice10 rw - xfs wrong rw\n"
        )
        result = admission_remote.parse_mountinfo(rows, admission_remote.PARENT)
        assert result is not None
        self.assertEqual(result["mount_id"], "3")
        self.assertEqual(set(result), set(admission_remote.MOUNT_FIELDS))
        self.assertIsNone(admission_remote.parse_mountinfo(rows.rstrip(), admission_remote.PARENT))
        self.assertIsNone(
            admission_remote.parse_mountinfo(
                rows + rows.splitlines(keepends=True)[2], admission_remote.PARENT
            )
        )
        self.assertIsNone(admission_remote.parse_mountinfo("malformed\n", admission_remote.PARENT))

    def test_no_cgroup_search_without_observed_canonical_config_path(self):
        for value in (None, "", "relative/slurm.conf", "/etc/../slurm.conf", "/etc/slurm/other.conf"):
            with self.subTest(value=value), patch.object(admission_remote, "open_directory") as opened:
                row = admission_remote.cgroup_metadata({"SLURM_CONF": value})
                self.assertEqual(row["status"], "unavailable")
                self.assertIsNone(row["path"])
                opened.assert_not_called()

    def test_cgroup_projection_and_symlink_refusal_are_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            target = root / "cgroup.conf"
            content = "UnrelatedSecret = fixture-secret\nCgroupPlugin = cgroup/v2\nCgroupJobIdPaths = no\n"
            target.write_text(content)
            original_open = admission_remote.open_directory
            original_fstat = os.fstat

            def owned(fd):
                info = original_fstat(fd)
                values = {
                    key: getattr(info, key)
                    for key in (
                        "st_mode",
                        "st_nlink",
                        "st_gid",
                        "st_dev",
                        "st_ino",
                        "st_size",
                        "st_mtime_ns",
                        "st_ctime_ns",
                    )
                }
                return SimpleNamespace(st_uid=0, **values)

            with (
                patch.object(
                    admission_remote, "open_directory", side_effect=lambda path, **_: original_open(path)
                ),
                patch.object(admission_remote.os, "fstat", side_effect=owned),
            ):
                observed = admission_remote.cgroup_metadata({"SLURM_CONF": str(root / "slurm.conf")})
                self.assertEqual(observed["status"], "ok")
                self.assertNotIn("fixture-secret", json.dumps(observed))
                self.assertEqual(observed["observed_sha256"], hashlib.sha256(content.encode()).hexdigest())
                self.assertEqual(observed["fields"]["CgroupJobIdPaths"], "no")
                self.assertEqual(target.read_text(), content)
                target.unlink()
                target.symlink_to(root / "missing")
                self.assertEqual(
                    admission_remote.cgroup_metadata({"SLURM_CONF": str(root / "slurm.conf")})["status"],
                    "error",
                )

    def test_untrusted_or_expired_command_never_spawns(self):
        with (
            patch.object(admission_remote, "trusted_executable", return_value=False),
            patch.object(admission_remote.subprocess, "Popen") as spawn,
        ):
            for name in admission_remote.COMMANDS:
                row = admission_remote.run_command(name, time.monotonic() + 1)
                self.assertEqual(row["status"], "unavailable")
                self.assertEqual(row["argv"], admission_remote.COMMANDS[name])
            spawn.assert_not_called()

    @unittest.skipUnless(hasattr(os, "waitid"), "Linux waitid(WNOWAIT) required")
    def test_real_inert_command_filters_before_retention_and_bounds_flood(self):
        raw = "AuthInfo = fixture-secret\nClusterName = ice-slurm\n"
        command = [sys.executable, "-I", "-S", "-B", "-c", f"print({raw!r}, end='')"]
        with (
            patch.dict(admission_remote.COMMANDS, {"config": command}),
            patch.object(admission_remote, "trusted_executable", return_value=True),
        ):
            row = admission_remote.run_command("config", time.monotonic() + 3)
        self.assertEqual(row["status"], "ok")
        self.assertEqual(row["stdout"], "ClusterName = ice-slurm\n")
        # The injected test argv itself contains fixture text; production argv
        # is fixed and contains no configuration values.
        self.assertNotIn(
            "fixture-secret", json.dumps({key: value for key, value in row.items() if key != "argv"})
        )
        self.assertEqual(row["observed_sha256"], hashlib.sha256(raw.encode()).hexdigest())
        for code in ("import os; os.write(1, b'x' * 100000)", "import time; time.sleep(10)"):
            with (
                patch.dict(
                    admission_remote.COMMANDS, {"config": [sys.executable, "-I", "-S", "-B", "-c", code]}
                ),
                patch.object(admission_remote, "trusted_executable", return_value=True),
            ):
                row = admission_remote.run_command("config", time.monotonic() + 0.2)
            self.assertIn(row["status"], {"timeout", "output_limit"})
            self.assertLessEqual(row["observed_bytes"], admission_remote.INPUT_LIMIT)
            self.assertTrue(all(value is None for value in row["fields"].values()))

    def admission_validation_sample(self):
        from scripts.slurm import pace_admission as admission

        timestamp = "2026-11-07T10:00:00+00:00"
        empty_sha = hashlib.sha256(b"").hexdigest()
        return {
            "schema_version": 2,
            "mode": "read-only-admission",
            "observed_utc": timestamp,
            "identity": {
                "hostname": "login-fixture",
                "uid": admission.EXPECTED_UID,
                "principal": "fbrunner3",
            },
            "course_root": {
                "components": [
                    {"path": str(path), "exists": False}
                    for path in reversed((admission.COURSE, *admission.COURSE.parents))
                ],
                "fresh_root_candidate": False,
                "existing_root_refused": False,
            },
            "filesystem": {
                "path": str(admission.PARENT),
                "status": "unavailable",
                "observed_utc": timestamp,
                "st_dev": None,
                "statvfs": None,
                "mountinfo": {
                    "status": "unavailable",
                    "observed_bytes": 0,
                    "observed_sha256": empty_sha,
                    "selected_line": "",
                    "mount": None,
                },
            },
            "commands": {
                name: {
                    "argv": list(argv),
                    "started_utc": timestamp,
                    "finished_utc": timestamp,
                    "status": "unavailable",
                    "exit": None,
                    "stdout": "",
                    "stdout_sha256": empty_sha,
                    "observed_bytes": 0,
                    "observed_sha256": empty_sha,
                    "projection": admission.PROJECTIONS[name],
                    "fields": admission.parse_fields(name, "", "unavailable"),
                }
                for name, argv in admission.COMMANDS.items()
            },
            "cgroup_config": {
                "path": None,
                "observed_utc": timestamp,
                "status": "unavailable",
                "stdout": "",
                "stdout_sha256": empty_sha,
                "observed_bytes": 0,
                "observed_sha256": empty_sha,
                "fields": admission.parse_settings("", admission.CGROUP_FIELDS, "unavailable"),
                "identity": None,
            },
            "launch_authorized": False,
            "provisioning_authorized": False,
            "runtime_verified": False,
            "allocation_bound_verified": False,
            "containment_verified": False,
        }

    def test_admission_validator_preserves_missing_observations_without_granting_authority(self):
        from scripts.slurm import pace_admission_validation as validation

        data = self.admission_validation_sample()
        before = json.dumps(data, sort_keys=True)
        validation.validate_metadata(data)
        self.assertEqual(json.dumps(data, sort_keys=True), before)
        for key in (
            "launch_authorized",
            "provisioning_authorized",
            "runtime_verified",
            "allocation_bound_verified",
            "containment_verified",
        ):
            with self.subTest(key=key):
                modified = self.admission_validation_sample()
                modified[key] = True
                with self.assertRaises(validation.CollectionError):
                    validation.validate_metadata(modified)

    def retained_admission(self):
        archive = Path(__file__).resolve().parents[2] / "records/compute/2026-11-08-admission-report"
        return archive, json.loads((archive / "report.json").read_bytes())

    def test_retained_report_validates_with_exact_original_helper_snapshots(self):
        import scripts.slurm as package

        archive, report = self.retained_admission()
        snapshots = {}
        for name, field in (
            ("pace_admission", "payload_sha256"),
            ("pace_admission_validation", "validator_sha256"),
            ("pace_preflight", "transport_sha256"),
        ):
            raw = (archive / f"{name}.py.txt").read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), report[field])
            snapshots[name] = raw
        # These are the exact reviewed collector helpers, never research Python.
        # Loading with another module name cannot invoke either collection main.
        original_producer = ModuleType("original_admission")
        exec(compile(snapshots["pace_admission"], "archived-producer", "exec"), original_producer.__dict__)
        original_validator = ModuleType("original_admission_validation")
        with patch.object(package, "pace_admission", original_producer):
            exec(
                compile(snapshots["pace_admission_validation"], "archived-validator", "exec"),
                original_validator.__dict__,
            )
        original_validator.validate_metadata(report["metadata"])
        for name in ("association", "qos"):
            self.assertEqual(report["metadata"]["commands"][name]["fields"], {"rows": None})

    def test_archival_checksums_and_separate_derivation_match_retained_evidence(self):
        archive, report = self.retained_admission()
        for line in (archive / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split("  ")
            self.assertEqual(hashlib.sha256((archive / name).read_bytes()).hexdigest(), digest)
        derivation = json.loads((archive / "derivation.json").read_text())
        self.assertEqual(
            hashlib.sha256((archive / "report.json").read_bytes()).hexdigest(), derivation["source"]["sha256"]
        )
        for name in ("association", "qos"):
            raw = report["metadata"]["commands"][name]
            self.assertEqual(derivation["commands"][name]["original_fields"], {"rows": None})
            self.assertEqual(
                derivation["commands"][name]["derived_fields"],
                admission_remote.parse_fields(name, raw["stdout"], raw["status"]),
            )
        self.assertTrue(all(value is False for value in derivation["gates"].values()))

    def test_actual_retained_parsable2_rows_preserve_empty_final_columns(self):
        from scripts.slurm import pace_admission_validation as validation

        archive, report = self.retained_admission()
        before = (archive / "report.json").read_bytes()
        derived = json.loads(json.dumps(report["metadata"]))
        for name, fields in (
            ("association", admission_remote.ASSOCIATION_FIELDS),
            ("qos", admission_remote.QOS_FIELDS),
        ):
            row = derived["commands"][name]
            self.assertTrue(all(len(line.split("|")) == len(fields) for line in row["stdout"].splitlines()))
            row["fields"] = admission_remote.parse_fields(name, row["stdout"], row["status"])
        association = derived["commands"]["association"]["fields"]["rows"]
        self.assertEqual(len(association), 1)
        self.assertEqual((association[0]["QOS"], association[0]["DefaultQOS"]), ("coc-ice", "coc-ice"))
        self.assertIsNone(association[0]["GrpSubmit"])
        qos = {row["Name"]: row for row in derived["commands"]["qos"]["fields"]["rows"]}
        self.assertEqual(qos["coc-cpu"]["GrpTRES"], "cpu=2536")
        self.assertIsNone(qos["coc-cpu"]["MaxSubmitJobsPerUser"])
        self.assertEqual(qos["coc-ice"]["MaxSubmitJobsPerUser"], "50")
        validation.validate_metadata(derived)
        self.assertEqual(derived["commands"]["quota"]["status"], "timeout")
        self.assertEqual(derived["filesystem"]["mountinfo"]["status"], "output_limit")
        self.assertEqual(derived["cgroup_config"]["status"], "error")
        self.assertEqual((archive / "report.json").read_bytes(), before)

    def test_parsable2_rows_refuse_extra_missing_duplicate_and_failed_observations(self):
        _, report = self.retained_admission()
        for name in ("association", "qos"):
            output = report["metadata"]["commands"][name]["stdout"]
            self.assertIsNotNone(admission_remote.parse_fields(name, output, "ok")["rows"])
            lines = output.splitlines()
            bad_rows = (
                output.replace("\n", "|\n"),
                "\n".join(line.rsplit("|", 1)[0] for line in lines) + "\n",
                output + lines[0] + "\n",
                output.rstrip("\n"),
            )
            for invalid in bad_rows:
                with self.subTest(name=name, invalid=invalid):
                    self.assertIsNone(admission_remote.parse_fields(name, invalid, "ok")["rows"])
            for status in ("timeout", "output_limit", "nonzero", "invalid", "unavailable"):
                with self.subTest(name=name, status=status):
                    self.assertIsNone(admission_remote.parse_fields(name, output, status)["rows"])

    def test_complete_stdout_counts_and_hashes_bind_actual_retained_output(self):
        from scripts.slurm import pace_admission_validation as validation

        _, report = self.retained_admission()
        baseline = json.loads(json.dumps(report["metadata"]))
        for name in ("association", "qos"):
            row = baseline["commands"][name]
            row["fields"] = admission_remote.parse_fields(name, row["stdout"], row["status"])
        validation.validate_metadata(baseline)
        for name in ("quota", "association", "qos"):
            for fault in ("short_count", "digest"):
                with self.subTest(name=name, fault=fault):
                    changed = json.loads(json.dumps(baseline))
                    row = changed["commands"][name]
                    if fault == "short_count":
                        row["observed_bytes"] -= 1
                    else:
                        row["observed_sha256"] = "f" * 64
                    with self.assertRaisesRegex(validation.CollectionError, "Complete stdout"):
                        validation.validate_metadata(changed)
        changed = json.loads(json.dumps(baseline))
        changed["commands"]["association"]["observed_bytes"] += 1
        with self.assertRaisesRegex(validation.CollectionError, "Complete stdout"):
            validation.validate_metadata(changed)
        # A timeout can preserve complete lines while its longer observed prefix
        # contains an unterminated line. Do not invent equality or success.
        failed = json.loads(json.dumps(baseline))
        row = failed["commands"]["quota"]
        prefix = row["stdout"].encode() + b"partial"
        row.update(observed_bytes=len(prefix), observed_sha256=hashlib.sha256(prefix).hexdigest())
        validation.validate_metadata(failed)
        self.assertEqual(row["status"], "timeout")

    def test_admission_validator_rejects_unbound_commands_digests_and_field_claims(self):
        from scripts.slurm import pace_admission_validation as validation

        for fault in (
            "argv",
            "digest",
            "prefix_digest",
            "prefix_size",
            "projection",
            "fields",
            "exit",
            "time",
            "timezone",
        ):
            with self.subTest(fault=fault):
                data = self.admission_validation_sample()
                row = data["commands"]["quota"]
                if fault == "argv":
                    row["argv"].append("--unreviewed")
                elif fault == "digest":
                    row["stdout_sha256"] = "f" * 64
                elif fault == "prefix_digest":
                    row["observed_sha256"] = "f" * 64
                elif fault == "prefix_size":
                    row["observed_bytes"] = True
                elif fault == "projection":
                    row["projection"] = "unreviewed"
                elif fault == "fields":
                    row["fields"] = {"quota_reserved": True}
                elif fault == "exit":
                    row["status"], row["exit"] = "ok", True
                elif fault == "time":
                    row["finished_utc"] = "2026-11-07T09:59:59+00:00"
                else:
                    row["finished_utc"] = "2026-11-07T10:00:00"
                with self.assertRaises(validation.CollectionError):
                    validation.validate_metadata(data)

    def test_admission_validator_quota_controls_are_narrow_and_exact_bytes_remain(self):
        from scripts.slurm import pace_admission_validation as validation

        data = self.admission_validation_sample()
        row = data["commands"]["quota"]
        output = "\x1b[91mICE Storage\x1b[m\n"
        row.update(
            stdout=output,
            stdout_sha256=hashlib.sha256(output.encode()).hexdigest(),
            observed_bytes=len(output.encode()),
            observed_sha256=hashlib.sha256(output.encode()).hexdigest(),
        )
        validation.validate_metadata(data)
        self.assertEqual(row["stdout"], output)
        for output in ("\x1b[2J", "\x1b]0;title\x07", "\x00", "\x7f"):
            with self.subTest(output=repr(output)):
                row.update(stdout=output, stdout_sha256=hashlib.sha256(output.encode()).hexdigest())
                with self.assertRaises(validation.CollectionError):
                    validation.validate_metadata(data)
        data = self.admission_validation_sample()
        data["identity"]["hostname"] = "\x1b[31mhost"
        with self.assertRaises(validation.CollectionError):
            validation.validate_metadata(data)

    def test_admission_validator_checks_mount_source_and_raw_statvfs_without_policy_claim(self):
        from scripts.slurm import pace_admission as admission
        from scripts.slurm import pace_admission_validation as validation

        data = self.admission_validation_sample()
        fs = data["filesystem"]
        line = "33 22 8:1 / /storage rw - xfs /dev/fixture rw\n"
        fs.update(status="ok", st_dev=1, statvfs={key: 4096 for key in admission.STATVFS_FIELDS})
        fs["mountinfo"] = {
            "status": "ok",
            "observed_bytes": len(line.encode()),
            "observed_sha256": hashlib.sha256(line.encode()).hexdigest(),
            "selected_line": line,
            "mount": admission.parse_mountinfo(line, admission.PARENT),
        }
        validation.validate_metadata(data)
        self.assertFalse(data["allocation_bound_verified"])
        fs["mountinfo"]["mount"]["source"] = "/dev/unobserved"
        with self.assertRaises(validation.CollectionError):
            validation.validate_metadata(data)
        fs["mountinfo"]["mount"] = admission.parse_mountinfo(line, admission.PARENT)
        fs["statvfs"][admission.STATVFS_FIELDS[0]] = True
        with self.assertRaises(validation.CollectionError):
            validation.validate_metadata(data)

    def test_admission_validator_requires_derived_cgroup_path_and_trusted_file_identity(self):
        from scripts.slurm import pace_admission as admission
        from scripts.slurm import pace_admission_validation as validation

        data = self.admission_validation_sample()
        output = admission.project_output("config", "SLURM_CONF = /etc/slurm/slurm.conf\n")
        row = data["commands"]["config"]
        row.update(
            status="ok",
            exit=0,
            stdout=output,
            stdout_sha256=hashlib.sha256(output.encode()).hexdigest(),
            observed_bytes=len(output.encode()),
            observed_sha256=hashlib.sha256(output.encode()).hexdigest(),
            fields=admission.parse_fields("config", output, "ok"),
        )
        config = data["cgroup_config"]
        output = admission.project_settings("CgroupPlugin = cgroup/v2\n", admission.CGROUP_FIELDS)
        config.update(
            path="/etc/slurm/cgroup.conf",
            status="ok",
            stdout=output,
            stdout_sha256=hashlib.sha256(output.encode()).hexdigest(),
            observed_bytes=len(output.encode()),
            observed_sha256=hashlib.sha256(output.encode()).hexdigest(),
            fields=admission.parse_settings(output, admission.CGROUP_FIELDS, "ok"),
            identity={
                "uid": 0,
                "gid": 0,
                "mode": stat.S_IFREG | 0o644,
                "device": 1,
                "inode": 5,
                "size": len(output.encode()),
            },
        )
        validation.validate_metadata(data)
        self.assertFalse(data["containment_verified"])
        original = json.loads(json.dumps(data))
        for fault in ("path", "owner", "writable", "symlink", "size", "extra_setting", "field_claim"):
            with self.subTest(fault=fault):
                changed = json.loads(json.dumps(original))
                config = changed["cgroup_config"]
                if fault == "path":
                    config["path"] = "/etc/elsewhere/cgroup.conf"
                elif fault == "owner":
                    config["identity"]["uid"] = admission.EXPECTED_UID
                elif fault == "writable":
                    config["identity"]["mode"] |= 0o020
                elif fault == "symlink":
                    config["identity"]["mode"] = stat.S_IFLNK | 0o777
                elif fault == "size":
                    config["identity"]["size"] += 1
                elif fault == "extra_setting":
                    config["stdout"] += "UnreviewedSetting = secret\n"
                    config["stdout_sha256"] = hashlib.sha256(config["stdout"].encode()).hexdigest()
                else:
                    config["fields"]["InventedContainment"] = "yes"
                with self.assertRaises(validation.CollectionError):
                    validation.validate_metadata(changed)

    def test_admission_validator_malformed_records_have_fixed_local_diagnostics(self):
        from scripts.slurm import pace_admission_validation as validation

        for key in ("identity", "course_root", "filesystem", "commands", "cgroup_config"):
            with self.subTest(key=key):
                data = self.admission_validation_sample()
                data[key] = "external-secret-text"
                with self.assertRaises(validation.CollectionError) as caught:
                    validation.validate_metadata(data)
                self.assertNotIn("external-secret-text", str(caught.exception))

    def test_admission_validator_accepts_actual_collector_with_unavailable_tools(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from scripts.slurm import pace_admission as admission
        from scripts.slurm import pace_admission_validation as validation

        sample = self.admission_validation_sample()
        with (
            patch.object(admission.os, "getuid", return_value=admission.EXPECTED_UID),
            patch.object(admission.pwd, "getpwuid", return_value=SimpleNamespace(pw_name="fbrunner3")),
            patch.object(admission.platform, "node", return_value="login-fixture"),
            patch.object(admission, "course_metadata", return_value=sample["course_root"]),
            patch.object(admission, "filesystem_metadata", return_value=sample["filesystem"]),
            patch.object(admission, "trusted_executable", return_value=False),
            patch.object(admission.subprocess, "Popen") as spawn,
        ):
            observed = admission.collect()
        spawn.assert_not_called()
        validation.validate_metadata(observed)
        self.assertTrue(all(row["status"] == "unavailable" for row in observed["commands"].values()))
        self.assertFalse(observed["containment_verified"])


class WheelStageTests(unittest.TestCase):
    def fixture(self, names=("fixture/data.txt",), mode=None):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in names:
                info = zipfile.ZipInfo(name)
                if mode is not None:
                    info.create_system = 3
                    info.external_attr = mode << 16
                archive.writestr(info, b"inert content")
        data = output.getvalue()
        footer = data[-22:]
        fields = struct.unpack("<4s4H2LH", footer)
        central = data[fields[6] : fields[6] + fields[5]]
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
        filename = "fixture-1.0-py3-none-any.whl"
        wheel = wheels.Wheel(
            "fixture",
            "1.0",
            filename,
            "https://files.pythonhosted.org/packages/aa/bb/" + "c" * 60 + "/" + filename,
            hashlib.sha256(data).hexdigest(),
            len(data),
            len(entries),
            sum(x.file_size for x in entries),
            max(x.file_size for x in entries),
            fields[6],
            fields[5],
            hashlib.sha256(central).hexdigest(),
            hashlib.sha256(footer).hexdigest(),
        )
        return data, wheel

    def response(self, data, wheel, **overrides):
        class Response(io.BytesIO):
            status = 200
            headers = {"Content-Length": str(wheel.size)}

            def geturl(self):
                return wheel.url

        response = Response(data)
        for key, value in overrides.items():
            setattr(response, key, value)
        return response

    def stage(self, data, wheel, directory, **kwargs):
        with patch.object(
            wheels.urllib.request.OpenerDirector, "open", return_value=self.response(data, wheel)
        ):
            return wheels.stage_wheel(
                wheel,
                directory,
                deadline=time.monotonic() + 10,
                max_allocated_bytes=kwargs.get("budget", 2_000_000),
            )

    def test_reviewed_inventory_is_complete_and_independently_bound(self):
        root = Path(__file__).resolve().parents[2]
        evidence = root / "records/compute/2026-11-07-wheel-admission"
        digest = hashlib.sha256((evidence / "SHA256SUMS").read_bytes()).hexdigest()
        inventory = wheels.load_inventory(
            evidence, root / "requirements/inference.txt", manifest_sha256=digest
        )
        self.assertEqual(len(inventory), 198)
        self.assertEqual(sum(w.size for w in inventory), 4_264_939_436)
        self.assertEqual(sum(w.unpacked_bytes for w in inventory), 9_272_255_489)
        with self.assertRaisesRegex(ValueError, "binding"):
            wheels.load_inventory(evidence, root / "requirements/inference.txt", manifest_sha256="0" * 64)
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp).resolve() / "evidence"
            shutil.copytree(evidence, copy)
            (copy / "selection.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "checksum"):
                wheels.load_inventory(copy, root / "requirements/inference.txt", manifest_sha256=digest)

    def test_good_wheel_is_verified_without_extracting_or_reusing(self):
        data, wheel = self.fixture()
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp).resolve()
            destination = self.stage(data, wheel, directory)
            self.assertEqual(destination.read_bytes(), data)
            self.assertEqual(list(directory.iterdir()), [destination])
            self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)
            with patch.object(wheels.urllib.request.OpenerDirector, "open") as opener:
                with self.assertRaises(FileExistsError):
                    wheels.stage_wheel(
                        wheel, directory, deadline=time.monotonic() + 10, max_allocated_bytes=2_000_000
                    )
                opener.assert_not_called()

    def test_failed_download_is_retained_and_never_exceeds_declared_length(self):
        data, wheel = self.fixture()
        for payload, candidate, reason in [
            (data[:-1], wheel, "size"),
            (data + b"unexpected", wheel, "Oversized"),
            (data[:-1] + b"x", wheel, "hash"),
            (data, replace(wheel, sha256="0" * 64), "hash"),
        ]:
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as temp:
                directory = Path(temp).resolve()
                with self.assertRaisesRegex(ValueError, reason):
                    self.stage(payload, candidate, directory)
                self.assertLessEqual((directory / wheel.filename).stat().st_size, wheel.size)

    def test_response_contract_refuses_redirect_range_and_encoding_before_body(self):
        data, wheel = self.fixture()
        cases: list[dict[str, Any]] = [
            {"status": 206},
            {"status": 302},
            {"geturl": lambda: "https://example.com/"},
            {"headers": {}},
            {"headers": {"Content-Length": str(wheel.size), "Content-Encoding": "gzip"}},
            {"headers": {"Content-Length": str(wheel.size), "Transfer-Encoding": "chunked"}},
        ]
        for changes in cases:
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as temp:
                response = self.response(data, wheel, **changes)
                with patch.object(wheels.urllib.request.OpenerDirector, "open", return_value=response):
                    with self.assertRaisesRegex(ValueError, "response"):
                        wheels.stage_wheel(
                            wheel,
                            Path(temp).resolve(),
                            deadline=time.monotonic() + 10,
                            max_allocated_bytes=2_000_000,
                        )
                self.assertEqual((Path(temp) / wheel.filename).stat().st_size, 0)
        with self.assertRaisesRegex(ValueError, "redirect"):
            wheels._NoRedirect().redirect_request(None)

    def test_deadline_rechecked_after_blocking_read_before_write(self):
        data, wheel = self.fixture()
        current = [10.0]
        response = self.response(data, wheel)
        original = response.read

        def delayed_read(size):
            current[0] = 21.0
            return original(size)

        response.read = delayed_read
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp).resolve()
            with (
                patch.object(wheels.time, "monotonic", side_effect=lambda: current[0]),
                patch.object(wheels.urllib.request.OpenerDirector, "open", return_value=response),
                self.assertRaisesRegex(ValueError, "deadline"),
            ):
                wheels.stage_wheel(wheel, directory, deadline=20.0, max_allocated_bytes=2_000_000)
            self.assertEqual((directory / wheel.filename).stat().st_size, 0)

    def test_dangerous_paths_special_entries_and_wrong_expansion_are_refused(self):
        for names, mode in [
            (("../escape",), None),
            (("/escape",), None),
            (("a//b",), None),
            (("C:escape",), None),
            (("a\\b",), None),
            (("a", "a/b"), None),
            (("link",), stat.S_IFLNK | 0o777),
            (("fifo",), stat.S_IFIFO | 0o600),
        ]:
            with self.subTest(names=names, mode=mode), tempfile.TemporaryDirectory() as temp:
                data, wheel = self.fixture(names, mode)
                with self.assertRaises(ValueError):
                    self.stage(data, wheel, Path(temp).resolve())
        data, wheel = self.fixture()
        for changed in [
            replace(wheel, unpacked_bytes=wheel.unpacked_bytes + 1),
            replace(wheel, central_sha256="0" * 64),
        ]:
            with tempfile.TemporaryDirectory() as temp, self.assertRaises(ValueError):
                self.stage(data, changed, Path(temp).resolve())
        with self.assertWarns(UserWarning):
            data, wheel = self.fixture(("duplicate", "duplicate"))
        with tempfile.TemporaryDirectory() as temp, self.assertRaisesRegex(ValueError, "duplicate"):
            self.stage(data, wheel, Path(temp).resolve())

    def test_deadline_budget_url_and_private_path_fail_before_network(self):
        data, wheel = self.fixture()
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp).resolve()
            with patch.object(wheels.urllib.request.OpenerDirector, "open") as opener:
                for deadline, budget in [(time.monotonic() - 1, 2_000_000), (time.monotonic() + 10, 1)]:
                    with self.assertRaises(ValueError):
                        wheels.stage_wheel(wheel, directory, deadline=deadline, max_allocated_bytes=budget)
                with self.assertRaisesRegex(ValueError, "URL"):
                    wheels.stage_wheel(
                        replace(wheel, url="https://example.com/a.whl"),
                        directory,
                        deadline=time.monotonic() + 10,
                        max_allocated_bytes=2_000_000,
                    )
                directory.chmod(0o755)
                with self.assertRaisesRegex(ValueError, "private"):
                    self.stage(data, wheel, directory)
                opener.assert_not_called()
            self.assertEqual(list(directory.iterdir()), [])

    def test_symlinks_hardlinks_and_sparse_logical_usage_are_refused_or_counted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            stage = root / "stage"
            stage.mkdir(mode=0o700)
            target = root / "target"
            target.write_bytes(b"keep")
            link = stage / "link"
            link.symlink_to(target)
            with self.assertRaises(ValueError):
                wheels.allocated_bytes(stage)
            link.unlink()
            os.link(target, link)
            with self.assertRaises(ValueError):
                wheels.allocated_bytes(stage)
            link.unlink()
            with (stage / "sparse").open("wb") as stream:
                stream.truncate(1_000_000)
            self.assertGreaterEqual(wheels.allocated_bytes(stage), 1_000_000)
            alias = root / "alias"
            alias.symlink_to(stage)
            with self.assertRaises(OSError):
                wheels.allocated_bytes(alias)
            self.assertEqual(target.read_bytes(), b"keep")

    def test_preallocation_cannot_hide_another_files_delayed_allocation(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp).resolve()
            delayed = directory / "delayed"
            delayed.write_bytes(b"x" * 8192)
            preallocated = directory / "preallocated"
            preallocated.touch()
            delayed_inode = delayed.stat().st_ino
            preallocated_inode = preallocated.stat().st_ino
            original = os.fstat

            def mixed_views(fd):
                info = original(fd)
                if info.st_ino not in (delayed_inode, preallocated_inode):
                    return info
                fields = {
                    key: getattr(info, key)
                    for key in ("st_size", "st_mode", "st_uid", "st_dev", "st_ino", "st_nlink")
                }
                fields["st_blocks"] = 0 if info.st_ino == delayed_inode else 16
                return SimpleNamespace(**fields)

            with patch.object(wheels.os, "fstat", side_effect=mixed_views):
                self.assertGreaterEqual(wheels.allocated_bytes(directory), 20_480)

    def test_tree_scan_count_does_not_grow_with_download_chunks(self):
        data, wheel = self.fixture()
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp).resolve()
            (directory / "previous-wheel").write_bytes(b"retained")
            with (
                patch.object(wheels, "CHUNK", 32),
                patch.object(wheels, "_usage", wraps=wheels._usage) as scans,
            ):
                result = self.stage(data, wheel, directory)
            self.assertGreater(len(data), 3 * 32)
            self.assertEqual(scans.call_count, 2)
            self.assertEqual(result.read_bytes(), data)
            self.assertEqual((directory / "previous-wheel").read_bytes(), b"retained")


class InstallerPrimitiveTests(unittest.TestCase):
    def bootstrap(self, root, names=("pip/__pip-runner__.py", "pip/_vendor/inert.txt"), mode=None):
        data, generic = WheelStageTests().fixture(names, mode)
        wheel = replace(generic, name="pip", version="26.3", filename=install.BOOTSTRAP_NAME)
        wheel = replace(wheel, url=wheel.url.rsplit("/", 1)[0] + "/" + wheel.filename)
        source = root / wheel.filename
        source.write_bytes(data)
        source.chmod(0o600)
        return source, wheel

    def extract(self, root, source, wheel, **kwargs):
        return install.extract_bootstrap(
            source,
            wheel,
            root / "bootstrap",
            deadline=kwargs.get("deadline", time.monotonic() + 30),
            max_allocated_bytes=kwargs.get("budget", 2_000_000),
        )

    def test_bootstrap_evidence_and_audited_lock_are_both_required(self):
        root = Path(__file__).resolve().parents[2]
        evidence = root / "records/compute/2026-11-07-installer-bootstrap"
        digest = hashlib.sha256((evidence / "SHA256SUMS").read_bytes()).hexdigest()
        wheel = install.load_bootstrap(evidence, root / "requirements/dev.txt", manifest_sha256=digest)
        self.assertEqual((wheel.name, wheel.version, wheel.entries), ("pip", "26.3", 513))
        with self.assertRaisesRegex(ValueError, "binding"):
            install.load_bootstrap(evidence, root / "requirements/dev.txt", manifest_sha256="0" * 64)
        with tempfile.TemporaryDirectory() as temporary:
            copy = Path(temporary).resolve() / "evidence"
            shutil.copytree(evidence, copy)
            (copy / "observation.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "checksum"):
                install.load_bootstrap(copy, root / "requirements/dev.txt", manifest_sha256=digest)
            bad_lock = Path(temporary).resolve() / "bad.txt"
            bad_lock.write_text("pip==26.2\n")
            with self.assertRaisesRegex(ValueError, "lock"):
                install.load_bootstrap(evidence, bad_lock, manifest_sha256=digest)

    def test_extraction_is_exclusive_private_and_reads_the_verified_descriptor(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source, wheel = self.bootstrap(root)
            real_verify = wheels._verify
            held = []

            def verify(stream, selected, deadline):
                held.append(stream)
                real_verify(stream, selected, deadline)

            with (
                patch.object(wheels, "_verify", side_effect=verify),
                patch.object(install.zipfile, "ZipFile", wraps=zipfile.ZipFile) as opened,
            ):
                result = self.extract(root, source, wheel)
            self.assertTrue(any(call.args[0] is held[0] for call in opened.call_args_list))
            self.assertEqual((result / "pip/__pip-runner__.py").read_bytes(), b"inert content")
            self.assertEqual(stat.S_IMODE((result / "pip").stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((result / "pip/__pip-runner__.py").stat().st_mode), 0o600)
            with self.assertRaises(FileExistsError):
                self.extract(root, source, wheel)

    def test_extraction_refuses_identity_paths_budget_and_expiry_before_destination(self):
        for fault in ("hash", "path", "symlink", "budget", "expired"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                names = ("../escape",) if fault == "path" else ("pip/inert.txt",)
                mode = stat.S_IFLNK | 0o777 if fault == "symlink" else None
                source, wheel = self.bootstrap(root, names, mode)
                if fault == "hash":
                    wheel = replace(wheel, sha256="0" * 64)
                options: dict[str, Any] = {"budget": 1} if fault == "budget" else {}
                if fault == "expired":
                    options["deadline"] = time.monotonic() - 1
                with self.assertRaises(ValueError):
                    self.extract(root, source, wheel, **options)
                self.assertFalse((root / "bootstrap").exists())

    def test_implicit_directories_and_member_rounding_are_reserved_before_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source, wheel = self.bootstrap(root, tuple(f"pip/subdir{i}/tiny" for i in range(20)))
            budget = wheels.allocated_bytes(root) + wheel.unpacked_bytes + 8192
            with self.assertRaisesRegex(ValueError, "allocation budget"):
                self.extract(root, source, wheel, budget=budget)
            self.assertFalse((root / "bootstrap").exists())

    def test_partial_extraction_is_retained_and_source_replacement_is_detected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source, wheel = self.bootstrap(root)
            real_open = zipfile.ZipFile.open
            count = 0

            def interrupt(archive, member, *args, **kwargs):
                nonlocal count
                count += 1
                if count == 2:
                    raise OSError("synthetic interruption")
                return real_open(archive, member, *args, **kwargs)

            with patch.object(zipfile.ZipFile, "open", side_effect=interrupt, autospec=True):
                with self.assertRaisesRegex(OSError, "synthetic"):
                    self.extract(root, source, wheel)
            self.assertEqual((root / "bootstrap/pip/__pip-runner__.py").read_bytes(), b"inert content")
            with self.assertRaises(FileExistsError):
                self.extract(root, source, wheel)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source, wheel = self.bootstrap(root)
            real_verify = wheels._verify

            def replaced(stream, selected, deadline):
                real_verify(stream, selected, deadline)
                source.rename(root / "held-original.whl")
                source.write_bytes(b"replacement must never be extracted")

            with patch.object(wheels, "_verify", side_effect=replaced):
                with self.assertRaisesRegex(ValueError, "changed"):
                    self.extract(root, source, wheel)
            self.assertEqual((root / "bootstrap/pip/__pip-runner__.py").read_bytes(), b"inert content")

    def installed(self, root):
        lock = Path(__file__).resolve().parents[2] / "requirements/inference.txt"
        raw = lock.read_bytes()
        site = root / "site-packages"
        site.mkdir(mode=0o700)
        paths = []
        for name, (version, _) in wheels._lock(raw).items():
            directory = site / f"{name.replace('-', '_')}-{version}.dist-info"
            directory.mkdir()
            metadata = directory / "METADATA"
            metadata.write_text(
                f"Metadata-Version: 2.4\nName: {name}\nVersion: {version}\nRequires-Dist: fixture>=1\n\n"
            )
            paths.append(metadata)
        return site, lock, hashlib.sha256(raw).hexdigest(), paths

    def inventory(self, site, lock, digest):
        return install.installed_inventory(site, lock, lock_sha256=digest, deadline=time.monotonic() + 30)

    def test_inventory_is_exact_and_pth_is_never_processed(self):
        with tempfile.TemporaryDirectory() as temporary:
            site, lock, digest, paths = self.installed(Path(temporary).resolve())
            (site / "inert.pth").write_text("import this_must_never_be_imported\n")
            before = list(sys.path)
            with patch.object(subprocess, "Popen", side_effect=AssertionError("must not start Python")):
                values = self.inventory(site, lock, digest)
            self.assertEqual(sys.path, before)
            self.assertEqual(len(values), 198)
            self.assertTrue(all(value.requires_dist == ("fixture>=1",) for value in values))
            hashes = {hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
            self.assertEqual({value.metadata_sha256 for value in values}, hashes)
            with self.assertRaisesRegex(ValueError, "binding"):
                self.inventory(site, lock, "0" * 64)

    def test_inventory_refuses_missing_extra_duplicate_and_ambiguous_metadata(self):
        for fault in ("missing", "extra", "duplicate", "version", "name", "legacy", "oversize", "suffix"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temporary:
                site, lock, digest, paths = self.installed(Path(temporary).resolve())
                first = paths[0]
                if fault == "missing":
                    shutil.rmtree(first.parent)
                elif fault == "extra":
                    extra = site / "unexpected-1.dist-info"
                    extra.mkdir()
                    (extra / "METADATA").write_text("Name: unexpected\nVersion: 1\n")
                elif fault == "duplicate":
                    duplicate = site / first.parent.name.replace("_", ".")
                    self.assertNotEqual(duplicate, first.parent)
                    shutil.copytree(first.parent, duplicate)
                elif fault == "legacy":
                    (site / "extra.egg-info").write_text("inert metadata")
                elif fault == "suffix":
                    extra = site / "unexpected-1.DIST-INFO"
                    extra.mkdir()
                    (extra / "METADATA").write_text("Name: unexpected\nVersion: 1\n")
                elif fault == "oversize":
                    first.write_bytes(b"x" * (install.METADATA_LIMIT + 1))
                elif fault == "name":
                    first.write_text(first.read_text() + "Name: duplicate\n")
                    # Duplicate identity belongs in headers, before the body separator.
                    first.write_text(first.read_text().replace("\n\nName:", "\nName:"))
                else:
                    first.write_text(first.read_text().replace("Version: ", "Version: wrong-"))
                with self.assertRaises(ValueError):
                    self.inventory(site, lock, digest)

    def test_inventory_refuses_linked_metadata_and_distribution_directories(self):
        for fault in ("metadata_symlink", "metadata_hardlink", "directory_symlink"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                site, lock, digest, paths = self.installed(root)
                first = paths[0]
                outside = root / "outside"
                if fault == "directory_symlink":
                    first.parent.rename(outside)
                    first.parent.symlink_to(outside)
                else:
                    outside.write_bytes(first.read_bytes())
                    first.unlink()
                    if fault == "metadata_symlink":
                        first.symlink_to(outside)
                    else:
                        os.link(outside, first)
                with self.assertRaises((OSError, ValueError)):
                    self.inventory(site, lock, digest)


class InstallerRuntimeTests(unittest.TestCase):
    def command(self, root, source, **kwargs):
        return runtime.run_command(
            [sys.executable, "-I", "-S", "-B", "-c", source],
            env=kwargs.get("env", {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}),
            cwd=root,
            deadline=time.monotonic() + kwargs.get("seconds", 3),
            max_output_bytes=kwargs.get("limit", 4096),
        )

    @unittest.skipUnless(hasattr(os, "waitid"), "PACE/Linux waitid(WNOWAIT) required")
    def test_process_output_is_combined_and_environment_is_explicit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            with patch.dict(os.environ, {"TEAM18_INHERITED_MARKER": "must-not-leak"}):
                result = self.command(
                    root,
                    "import os; os.write(1,b'out'); os.write(2,b'err'); assert 'TEAM18_INHERITED_MARKER' not in os.environ",
                )
            self.assertEqual(result.status, "ok")
            self.assertEqual(result.output, b"outerr")
            self.assertEqual(result.returncode, 0)
            self.assertTrue(result.group_cleanup_signalled)
            self.assertTrue(result.direct_child_reaped)
            with self.assertRaises(ChildProcessError):
                os.waitpid(result.pid, os.WNOHANG)
            failed = self.command(root, "raise SystemExit(7)")
            self.assertEqual((failed.status, failed.returncode), ("nonzero", 7))

    @unittest.skipUnless(hasattr(os, "waitid"), "PACE/Linux waitid(WNOWAIT) required")
    def test_process_timeout_and_output_limit_keep_partial_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            result = self.command(
                root,
                "import os,time; open('partial','w').write('retained'); os.write(1,b'ready'); time.sleep(30)",
                seconds=0.3,
            )
            self.assertEqual(result.status, "timeout")
            self.assertEqual(result.output, b"ready")
            self.assertTrue(result.group_cleanup_signalled)
            self.assertTrue(result.direct_child_reaped)
            self.assertEqual((root / "partial").read_text(), "retained")
            overflow = self.command(root, "import os; os.write(2,b'x'*100000)", limit=17)
            self.assertEqual(overflow.status, "output_limit")
            self.assertEqual(overflow.output, b"x" * 17)
            self.assertTrue(overflow.group_cleanup_signalled)
            self.assertTrue(overflow.direct_child_reaped)

    @unittest.skipUnless(hasattr(os, "waitid"), "PACE/Linux waitid(WNOWAIT) required")
    def test_exited_leader_and_term_ignoring_descendant_cannot_hold_pipe_forever(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = "import os,signal,time; child=os.fork(); os._exit(0) if child else None; signal.signal(signal.SIGTERM,signal.SIG_IGN); os.write(1,b'child'); time.sleep(30)"
            start = time.monotonic()
            result = self.command(root, source, seconds=0.3)
            self.assertLess(time.monotonic() - start, 3)
            self.assertEqual((result.status, result.returncode), ("timeout", 0))
            self.assertEqual(result.output, b"child")
            self.assertTrue(result.group_cleanup_signalled)
            self.assertTrue(result.direct_child_reaped)

    @unittest.skipUnless(hasattr(os, "waitid"), "PACE/Linux waitid(WNOWAIT) required")
    def test_supervisor_cleans_on_io_error_and_reports_incomplete_reap(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            real_read = os.read
            reads = 0

            def fail_stream(fd, count):
                nonlocal reads
                reads += 1
                # Popen uses os.read for its internal exec-error pipe first.
                if reads > 1:
                    raise OSError("inert secret diagnostic must not be returned")
                return real_read(fd, count)

            with patch.object(runtime.os, "read", side_effect=fail_stream):
                result = self.command(root, "import os,time; os.write(1,b'x'); time.sleep(30)")
            self.assertEqual(result.status, "error")
            self.assertEqual(result.output, b"")
            self.assertTrue(result.group_cleanup_signalled)
            self.assertTrue(result.direct_child_reaped)
            real_stop = runtime._stop

            def incomplete(process):
                self.assertEqual(real_stop(process), (True, True))
                return True, False

            with patch.object(runtime, "_stop", side_effect=incomplete):
                result = self.command(root, "pass")
            self.assertEqual(result.status, "cleanup_incomplete")
            self.assertFalse(result.direct_child_reaped)

    @unittest.skipUnless(hasattr(os, "waitid"), "PACE/Linux waitid(WNOWAIT) required")
    def test_output_eof_waits_for_real_exit_without_reaping_early(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            result = self.command(
                root, "import os,time; os.close(1); os.close(2); time.sleep(0.1); raise SystemExit(7)"
            )
            self.assertEqual((result.status, result.returncode), ("nonzero", 7))
            result = self.command(
                root, "import os,time; os.close(1); os.close(2); time.sleep(30)", seconds=0.1
            )
            self.assertEqual(result.status, "timeout")
            for _ in range(8):
                result = self.command(root, "pass")
                self.assertEqual((result.status, result.returncode), ("ok", 0))

    def test_cleanup_reaps_with_finite_grace_even_when_group_signal_fails(self):
        process = unittest.mock.Mock()
        process.pid = 123456
        process.wait.side_effect = subprocess.TimeoutExpired("inert", 2)
        with patch.object(runtime.os, "killpg", side_effect=PermissionError("inert")):
            self.assertEqual(runtime._stop(process), (False, False))
        process.wait.assert_called_once_with(timeout=runtime.KILL_GRACE_SECONDS)

    def test_supervisor_rejects_unsafe_inputs_before_starting(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            with patch.object(runtime.subprocess, "Popen", side_effect=AssertionError("no start")):
                for kwargs in (
                    {"env": {"PYTHONPATH": str(root)}},
                    {"env": {"UNAPPROVED_ENVIRONMENT_KEY": "inert"}},
                    {"seconds": -1},
                    {"seconds": float("nan")},
                    {"limit": 0},
                ):
                    with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                        self.command(root, "pass", **kwargs)

    def tree(self, root):
        (root / "venvs/inference/lib").mkdir(parents=True)
        (root / "venvs/inference/lib/data").write_bytes(b"a")
        (root / "venvs/inference/lib64").symlink_to("lib")

    def usage(self, root, **kwargs):
        return runtime.course_allocation(
            root,
            deadline=kwargs.get("deadline", time.monotonic() + 5),
            max_allocated_bytes=kwargs.get("budget", 20_000_000_000),
            max_entries=kwargs.get("entries", 100),
        )

    def test_course_counts_expected_link_itself_and_never_follows_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            self.tree(root)
            snapshot = self.usage(root)
            self.assertEqual(snapshot.entries, 6)
            self.assertTrue(snapshot.expected_venv_link)
            block = snapshot.allocation_unit
            expected = sum(
                wheels._entry_bytes(p.lstat(), block)
                for p in (
                    root,
                    root / "venvs",
                    root / "venvs/inference",
                    root / "venvs/inference/lib",
                    root / "venvs/inference/lib/data",
                    root / "venvs/inference/lib64",
                )
            )
            self.assertEqual(snapshot.bytes, expected)
            with self.assertRaisesRegex(ValueError, "limit"):
                self.usage(root, budget=snapshot.bytes - 1)
            with self.assertRaisesRegex(ValueError, "limit"):
                self.usage(root, entries=5)
            with self.assertRaisesRegex(ValueError, "expired"):
                self.usage(root, deadline=time.monotonic() - 1)

    def test_course_refuses_other_links_special_files_hardlinks_and_writable_content(self):
        for fault in (
            "extra_link",
            "wrong_target",
            "missing_lib",
            "lib_is_link",
            "hardlink",
            "fifo",
            "writable",
            "unsafe_root",
        ):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                self.tree(root)
                if fault == "extra_link":
                    (root / "other").symlink_to("venvs/inference/lib")
                elif fault == "wrong_target":
                    (root / "venvs/inference/lib64").unlink()
                    (root / "venvs/inference/lib64").symlink_to("../inference/lib")
                elif fault in ("missing_lib", "lib_is_link"):
                    shutil.rmtree(root / "venvs/inference/lib")
                    if fault == "lib_is_link":
                        (root / "venvs/inference/lib").symlink_to("../../")
                elif fault == "hardlink":
                    os.link(root / "venvs/inference/lib/data", root / "copy")
                elif fault == "fifo":
                    os.mkfifo(root / "fifo")
                elif fault == "writable":
                    (root / "venvs/inference/lib/data").chmod(0o666)
                else:
                    root.chmod(0o777)
                with self.assertRaises((ValueError, OSError)):
                    self.usage(root)


class InstallerControllerTests(unittest.TestCase):
    def test_initial_staging_uses_pinned_sizes_and_reserves_checkout_bytes_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            checkout, inputs = self.prepared(Path(temporary).resolve())
            inputs = replace(inputs, allocation_unit_upper_bound=32768)
            required = provision.initial_requirements(inputs, checkout)
            self.assertEqual(required["staging_bytes"], 4_276_813_824)
            self.assertEqual(required["staging_entries"], 199)
            startup_bytes, _ = provision._startup_growth(32768)
            self.assertEqual(
                required["required_bytes"], 4_276_813_824 + startup_bytes + 65536 + provision.RESERVE
            )
            self.assertLess(required["required_bytes"], 6_300_000_000)
            self.assertLess(required["required_entries"], 400)

    def test_staging_requirement_credits_only_record_usage_and_existing_subtree_once(self):
        with self.pre_pip_fixture() as (root, inputs, attempt, *_):
            usage = {
                root: runtime.AllocationSnapshot(6_000_000_000, 100, 4096, False),
                root / "checkouts": runtime.AllocationSnapshot(1_000_000_000, 10, 4096, False),
                root / "logs": runtime.AllocationSnapshot(100_000_000, 2, 4096, False),
                attempt: runtime.AllocationSnapshot(100_000_000, 4, 4096, False),
            }
            with patch.object(runtime, "course_allocation", side_effect=lambda path, **kwargs: usage[path]):
                required = provision._phase_requirements(
                    3_000_000_000,
                    50,
                    4096,
                    time.monotonic() + 5,
                    attempt=attempt,
                )
            self.assertEqual(required["required_bytes"], 3_800_000_000)
            self.assertEqual(required["remaining_reserve_bytes"], 800_000_000)
            self.assertEqual(
                required["remaining_reserve_entries"],
                len(provision.ATTEMPT_RECORDS - set(os.listdir(attempt))),
            )
            admission = replace(
                self.admission(),
                quota_free_bytes_lower_bound=3_800_000_000,
                filesystem_free_bytes=3_800_000_000,
            )
            with patch.object(wheels, "allocated_bytes", return_value=4_000_000_000):
                self.assertEqual(provision._subtree_budget(required, admission, root), 7_000_000_000)
            after = required | {"existing_charged_bytes": 9_000_000_001}
            with self.assertRaisesRegex(ValueError, "recalibration"):
                provision._reconcile_growth(required, after, 50)

    def test_initial_refusal_precedes_attempt_and_material_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            checkout, inputs = self.prepared(root)
            with (
                patch.object(provision, "COURSE", root),
                patch.object(provision, "CHECKOUT", checkout),
                patch.object(provision, "_target"),
                patch.object(
                    provision, "fresh_admission", side_effect=ValueError("phase shortfall")
                ) as fresh,
                patch.object(provision, "_command") as command,
                self.assertRaisesRegex(ValueError, "shortfall"),
            ):
                provision.run_prepared(inputs, reviewed_sha256=inputs.digest(), job_id="123")
            self.assertLess(fresh.call_args.kwargs["required_bytes"], provision.CEILING)
            self.assertLess(fresh.call_args.kwargs["required_entries"], provision.ENTRY_CEILING)
            self.assertFalse(list(root.glob("attempt-*")))
            self.assertFalse((root / "staging").exists())
            command.assert_not_called()

    def test_staging_and_bootstrap_refresh_capacity_before_material_effects(self):
        for phase in ("stage", "extract"):
            with self.subTest(phase=phase), self.pre_pip_fixture() as (root, inputs, attempt, *_):
                _, bootstrap = InstallerPrimitiveTests().bootstrap(root / "staging/wheels")
                spec_path = attempt / "inputs.json"
                spec_path.chmod(0o600)
                spec_path.write_bytes(
                    launch.canonical(json.loads(spec_path.read_bytes()) | {"job_id": "123"})
                )
                spec_hash = hashlib.sha256(spec_path.read_bytes()).hexdigest()
                with (
                    patch.object(install, "load_bootstrap", return_value=bootstrap),
                    patch.object(
                        provision, "fresh_admission", side_effect=ValueError("phase shortfall")
                    ) as fresh,
                    patch.object(wheels, "stage_wheel") as stage,
                    patch.object(install, "extract_bootstrap") as extract,
                    self.assertRaisesRegex(ValueError, "shortfall"),
                ):
                    provision._worker([str(spec_path), spec_hash, phase, attempt.name])
                self.assertLess(fresh.call_args.kwargs["required_bytes"], provision.CEILING)
                self.assertLess(fresh.call_args.kwargs["required_entries"], provision.ENTRY_CEILING)
                stage.assert_not_called()
                extract.assert_not_called()
                self.assertFalse((root / "staging/pip").exists())

    def quota(self):
        path = (
            Path(__file__).resolve().parents[2]
            / "records/compute/2026-11-07-compatibility-transcript/metadata.json"
        )
        return json.loads(path.read_text())["commands"]["quota"]["stdout"]

    def job(self):
        return "JobId=123 UserId=fbrunner3(3030262) JobState=RUNNING Partition=coc-cpu Account=coc QOS=coc-ice NumNodes=1 NumCPUs=2 Requeue=0 Restarts=0 NodeList=ice-node TimeLimit=00:30:00 RunTime=00:01:00 MinMemoryNode=8G AllocTRES=cpu=2,mem=8G,node=1,billing=2"

    def test_reviewed_rounding_bound_charges_existing_entries_without_hiding_blocks(self):
        snapshot = runtime.AllocationSnapshot(1_000_000, 10, 4096, False)
        self.assertEqual(provision._charged(snapshot, 65536), 1_000_000 + 10 * (65536 - 4096))
        self.assertEqual(provision._charged(snapshot, 4096), 1_000_000)
        with self.assertRaises(ValueError):
            provision._charged(snapshot, 2048)

    def test_private_umask_is_inherited_and_restored_on_failure(self):
        old = os.umask(0)
        try:

            def fail(*args, **kwargs):
                observed = os.umask(0o077)
                self.assertEqual(observed, 0o077)
                raise ValueError("inert refusal")

            with (
                patch.object(provision, "_run_prepared", side_effect=fail),
                self.assertRaisesRegex(ValueError, "inert"),
            ):
                provision.run_prepared(
                    provision.ReviewedInputs({}, 4096), reviewed_sha256="0" * 64, job_id="123"
                )
            restored = os.umask(0o077)
            self.assertEqual(restored, 0)
        finally:
            os.umask(old)

    def test_quota_uses_conservative_units_and_refuses_changed_schema(self):
        quota = self.quota()
        free, entries = provision.quota_headroom(quota)
        self.assertGreater(free, 20_000_000_000)
        self.assertLess(free, 68_000_000_000)
        self.assertEqual(entries, 873917)
        for bad in (
            quota.replace("(GB)", "(GiB)"),
            quota.replace("3030262", "1"),
            quota + "\nScratch:unexpected\n",
            quota + "\x1b[2J",
            quota.replace("232.0", "nan"),
        ):
            with self.subTest(bad=bad[-50:]), self.assertRaises(ValueError):
                provision.quota_headroom(bad)

    def test_quota_accepts_only_the_retained_warning_suffix_without_relaxing_admission(self):
        quota = self.quota()
        row = next(line for line in quota.splitlines() if line.startswith("Scratch:"))
        warned = quota.replace(row, row + "   WARNING")
        self.assertEqual(provision.quota_headroom(warned), provision.quota_headroom(quota))
        for suffix in ("WARN", "warning", "WARNING extra", "WARNING WARNING"):
            with self.subTest(suffix=suffix), self.assertRaisesRegex(ValueError, "scratch quota row"):
                provision.quota_headroom(quota.replace(row, row + " " + suffix))
        archive = Path(__file__).resolve().parents[2] / "records/compute/2026-11-08-admission-followup"
        report = json.loads((archive / "report.json").read_bytes())
        retained = report["metadata"]["quota"]["stdout"]
        # The actual row now parses, but its conservative mixed-unit bound is
        # negative. This is a refusal, not evidence that actual quota is exceeded.
        with self.assertRaisesRegex(ValueError, "Conservative quota headroom is negative"):
            provision.quota_headroom(retained)
        with self.assertRaisesRegex(ValueError, "Conservative quota headroom is negative"):
            provision.quota_headroom(retained.replace("WARNING", ""))

    def test_actual_job_requires_cpu_identity_restart_and_resource_matches(self):
        self.assertEqual(provision.job_admission(self.job(), "123", "ice-node.example"), 1740)
        for old, new in [
            ("RUNNING", "PENDING"),
            ("Restarts=0", "Restarts=1"),
            ("Requeue=0", "Requeue=1"),
            ("NumCPUs=2", "NumCPUs=4"),
            ("NodeList=ice-node", "NodeList=login-node"),
            ("8G", "16G"),
            ("coc-cpu", "coc-gpu"),
            ("cpu=2,mem=8G,node=1,billing=2", "cpu=2,mem=8G,node=1,gres/gpu=1"),
        ]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                provision.job_admission(self.job().replace(old, new), "123", "ice-node")
        with self.assertRaises(ValueError):
            provision.job_admission(self.job() + " JobId=123", "123", "ice-node")

    def prepared(self, root):
        source = Path(__file__).resolve().parents[2]
        checkout = root / "checkouts/pilot"
        (root / "checkouts").mkdir(mode=0o700)
        log_directory = root / "logs"
        log_directory.mkdir(mode=0o700)
        (log_directory / "cpu-123.log").write_bytes(b"")
        files = {}
        for name in provision.FILES:
            target = checkout / name
            target.parent.mkdir(parents=True, exist_ok=True)
            raw = (source / name).read_bytes()
            target.write_bytes(raw)
            files[name] = hashlib.sha256(raw).hexdigest()
        return checkout, provision.ReviewedInputs(files, 4096)

    def admission(self):
        return provision.Admission(
            "123", "ice-node", 1740, 50_000_000_000, 800_000, 4096, time.monotonic(), self.job(), self.quota()
        )

    def installation_command(self, root, commands, fixture, *, change_layout=None):
        raw, wheel = fixture

        def command(argv, deadline, **kwargs):
            commands.append(argv)
            if "venv" in argv:
                (root / "venvs/inference/lib/python3.11/site-packages").mkdir(parents=True)
            elif "stage" == argv[-2]:
                (root / "staging/wheels" / wheel.filename).write_bytes(raw)
            elif "layout" == argv[-2]:
                output = io.StringIO()
                with redirect_stdout(output):
                    provision._worker(argv[-4:])
                if change_layout is not None:
                    return change_layout(root / argv[-1], output.getvalue().encode())
                return runtime.CommandResult("ok", 0, output.getvalue().encode(), True, True, None)
            return runtime.CommandResult("ok", 0, b"{}", True, True, None)

        return command

    @contextmanager
    def pre_pip_fixture(self, *, estimate=None):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            checkout, inputs = self.prepared(root)
            attempt = root / "attempt-12345678-1234-4234-8234-123456789abc"
            attempt.mkdir(mode=0o700)
            (root / "staging/wheels").mkdir(parents=True, mode=0o700)
            (root / "venvs/inference/lib/python3.11/site-packages").mkdir(parents=True)
            raw, wheel = InstallationLayoutTests().fixture()
            (root / "staging/wheels" / wheel.filename).write_bytes(raw)
            provision._write(
                attempt / "inputs.json",
                {
                    "files": inputs.files,
                    "allocation_unit_upper_bound": 4096,
                    "reviewed_sha256": inputs.digest(),
                    "phase_seconds": 10,
                },
            )
            spec_hash = hashlib.sha256((attempt / "inputs.json").read_bytes()).hexdigest()
            with (
                patch.object(provision, "COURSE", root),
                patch.object(provision, "CHECKOUT", checkout),
                patch.object(provision, "_target"),
                patch.object(provision.wheels, "load_inventory", return_value=(wheel,)),
                ExitStack() as stack,
            ):
                if estimate is not None:
                    stack.enter_context(
                        patch.object(layout, "estimate_installation", return_value=estimate(wheel))
                    )
                output = io.StringIO()
                previous = os.umask(0o077)
                try:
                    with redirect_stdout(output):
                        provision._worker([str(attempt / "inputs.json"), spec_hash, "layout", attempt.name])
                finally:
                    os.umask(previous)
                yield root, inputs, attempt, spec_hash, output.getvalue().encode()

    def test_remaining_budget_counts_staging_and_consumed_reserve_once(self):
        def estimate(wheel):
            return layout.InstallationLayout(13_000_000_000, 100_000, 1, wheel.entries, 4096)

        with self.pre_pip_fixture(estimate=estimate) as (root, inputs, attempt, spec_hash, output):
            usage = {
                root: runtime.AllocationSnapshot(6_000_000_000, 60_000, 4096, False),
                root / "checkouts": runtime.AllocationSnapshot(1_000_000_000, 50, 4096, False),
                root / "logs": runtime.AllocationSnapshot(100_000_000, 2, 4096, False),
                attempt: runtime.AllocationSnapshot(100_000_000, 8, 4096, False),
            }
            with (
                patch.object(provision, "_verify_inputs"),
                patch.object(runtime, "course_allocation", side_effect=lambda path, **kwargs: usage[path]),
            ):
                result = provision._pre_pip_requirements(
                    inputs, inputs.digest(), attempt, spec_hash, output, time.monotonic() + 5
                )
            self.assertEqual(result["remaining_reserve_bytes"], 800_000_000)
            self.assertEqual(result["required_bytes"], 13_800_000_000)
            self.assertEqual(result["required_entries"], 100_000 + provision.FINAL_RECEIPT_ENTRIES)
            self.assertTrue(result["course_budget_fits"])
            self.assertEqual(set(result["reserve_consumed"]), {"checkouts", "logs", attempt.name})

    def test_changed_or_excess_reserve_credit_refused(self):
        for defect in ("changed", "excess", "exhausted"):
            with (
                self.subTest(defect=defect),
                self.pre_pip_fixture() as (root, inputs, attempt, spec_hash, output),
            ):
                calls = 0

                def usage(path, *, defect=defect, **kwargs):
                    nonlocal calls
                    if path == root:
                        return runtime.AllocationSnapshot(
                            100_000_000 if defect == "excess" else 3_000_000_000, 100, 4096, False
                        )
                    calls += 1
                    size = 100_000_000 if defect != "exhausted" else 660_000_000
                    if defect == "changed" and calls > 3:
                        size += 4096
                    return runtime.AllocationSnapshot(size, 10, 4096, False)

                with (
                    patch.object(provision, "_verify_inputs"),
                    patch.object(runtime, "course_allocation", side_effect=usage),
                    self.assertRaisesRegex(ValueError, "[Rr]eserve"),
                ):
                    provision._pre_pip_requirements(
                        inputs, inputs.digest(), attempt, spec_hash, output, time.monotonic() + 5
                    )

    def test_remaining_layout_refuses_course_byte_and_entry_overflow(self):
        for defect in ("bytes", "entries"):

            def estimate(wheel, defect=defect):
                return layout.InstallationLayout(
                    provision.CEILING if defect == "bytes" else 1,
                    provision.ENTRY_CEILING if defect == "entries" else 1,
                    1,
                    wheel.entries,
                    4096,
                )

            with (
                self.subTest(defect=defect),
                self.pre_pip_fixture(estimate=estimate) as (_, inputs, attempt, spec_hash, output),
            ):
                with self.assertRaisesRegex(ValueError, "course budget"):
                    provision._pre_pip_requirements(
                        inputs, inputs.digest(), attempt, spec_hash, output, time.monotonic() + 5
                    )
                self.assertFalse(
                    json.loads((attempt / "pre-pip-requirements.json").read_bytes())["course_budget_fits"]
                )

    def test_layout_receipt_refuses_malformed_or_changed_requirements_and_bindings(self):
        for defect in (
            "hash",
            "duplicate",
            "negative",
            "boolean",
            "fraction",
            "unit",
            "venv",
            "spec",
            "wheel",
            "unsafe-wheel",
        ):
            with (
                self.subTest(defect=defect),
                self.pre_pip_fixture() as (root, inputs, attempt, spec_hash, output),
            ):
                path = attempt / "layout.json"
                record = json.loads(path.read_bytes())
                if defect == "negative":
                    record["layout"]["additional_bytes"] = -1
                elif defect == "boolean":
                    record["layout"]["additional_entries"] = True
                elif defect == "fraction":
                    record["layout"]["additional_bytes"] = 1.5
                elif defect == "unit":
                    record["layout"]["allocation_unit"] = 65536
                elif defect == "venv":
                    record["venv"] = str(root / "other")
                elif defect == "spec":
                    record["spec_sha256"] = "0" * 64
                elif defect in ("wheel", "unsafe-wheel"):
                    staged = next((root / "staging/wheels").iterdir())
                    if defect == "wheel":
                        staged.write_bytes(b"changed")
                    else:
                        staged.chmod(0o666)
                raw = json.dumps(record).encode()
                if defect == "duplicate":
                    raw = raw.replace(
                        b'"additional_bytes":', b'"additional_bytes": 0, "additional_bytes":', 1
                    )
                path.chmod(0o600)
                path.write_bytes(raw)
                if defect != "hash":
                    output = json.dumps(
                        {
                            "phase": "layout",
                            "recorded": True,
                            "receipt_sha256": hashlib.sha256(raw).hexdigest(),
                        }
                    ).encode()
                with self.assertRaises(ValueError):
                    provision._pre_pip_requirements(
                        inputs, inputs.digest(), attempt, spec_hash, output, time.monotonic() + 5
                    )

    def test_pre_pip_refusal_keeps_receipts_and_never_invokes_pip(self):
        for defect in ("quota", "filesystem", "entries", "layout"):
            with self.subTest(defect=defect), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                checkout, inputs = self.prepared(root)
                commands: list[list[str]] = []
                fixture = InstallationLayoutTests().fixture()

                def changed(attempt, output):
                    return runtime.CommandResult("ok", 0, b"{}", True, True, None)

                with (
                    patch.object(provision, "COURSE", root),
                    patch.object(provision, "CHECKOUT", checkout),
                    patch.object(provision, "_target"),
                    patch.object(
                        provision,
                        "fresh_admission",
                        side_effect=[
                            self.admission(),
                            self.admission(),
                            ValueError(f"Insufficient {defect}"),
                        ],
                    ),
                    patch.object(provision.wheels, "load_inventory", return_value=(fixture[1],)),
                    patch.object(
                        provision,
                        "_command",
                        side_effect=self.installation_command(
                            root, commands, fixture, change_layout=changed if defect == "layout" else None
                        ),
                    ),
                    patch.object(provision, "_venv_admission"),
                    patch.object(provision.metadata, "KNOWN_PYTHON", Path(sys.executable)),
                    self.assertRaises(ValueError),
                ):
                    provision.run_prepared(inputs, reviewed_sha256=inputs.digest(), job_id="123")
                self.assertFalse(any("install" in command for command in commands))
                attempt = next(root.glob("attempt-*"))
                self.assertFalse(json.loads((attempt / "failure.json").read_bytes())["automatic_retry"])
                self.assertTrue((attempt / "layout.json").is_file())
                if defect != "layout":
                    self.assertTrue((attempt / "pre-pip-requirements.json").is_file())

    def test_fresh_admission_requires_explicit_remaining_capacity(self):
        invalid: list[tuple[Any, Any]] = [(-1, 1), (True, 1), (1.5, 1), (1, -1), (1, False), (1, 1.5)]
        for byte_need, entry_need in invalid:
            with (
                self.subTest(requirements=(byte_need, entry_need)),
                self.assertRaisesRegex(ValueError, "Invalid"),
            ):
                provision.fresh_admission(
                    "123", time.monotonic() + 5, required_bytes=byte_need, required_entries=entry_need
                )
        required = 3 * 1024**3
        for fs_bytes, fs_entries, quota_bytes, quota_entries, admitted in (
            (required, 100, required, 100, True),
            (required - 1, 100, required, 100, False),
            (required, 99, required, 100, False),
            (required, 100, required - 1, 100, False),
            (required, 100, required, 99, False),
        ):
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                fs = SimpleNamespace(
                    f_frsize=4096, f_bsize=4096, f_bavail=fs_bytes // 4096, f_favail=fs_entries
                )
                results = [
                    runtime.CommandResult("ok", 0, text.encode(), True, True, None)
                    for text in ("slurm 26.05.4", self.job(), self.quota())
                ]
                with (
                    self.subTest(capacity=(fs_bytes, fs_entries, quota_bytes, quota_entries)),
                    patch.object(provision, "COURSE", root),
                    patch.object(provision, "_target"),
                    patch.object(provision.os, "fstatvfs", return_value=fs),
                    patch.object(provision.socket, "gethostname", return_value="ice-node"),
                    patch.object(provision, "_command", side_effect=results),
                    patch.object(home_quota, "observe", return_value=native_quota_text()),
                    patch.object(
                        home_quota,
                        "from_text",
                        side_effect=(
                            lambda text, quota_bytes=quota_bytes, quota_entries=quota_entries, fs_bytes=fs_bytes, fs_entries=fs_entries, **kwargs: (
                                home_quota.Capacity(
                                    quota_bytes,
                                    quota_entries,
                                    1,
                                    1000,
                                    1000,
                                    "finite_reported_limit",
                                    fs_bytes,
                                    fs_entries,
                                )
                                if quota_bytes >= kwargs["required_bytes"]
                                and quota_entries >= kwargs["required_entries"]
                                else (_ for _ in ()).throw(ValueError("Insufficient fresh quota"))
                            )
                        ),
                    ),
                ):
                    if admitted:
                        result = provision.fresh_admission(
                            "123", time.monotonic() + 5, required_bytes=required, required_entries=100
                        )
                        self.assertEqual(result.quota_free_bytes_lower_bound, required)
                        self.assertLess(result.quota_free_bytes_lower_bound, provision.CEILING)
                    else:
                        with self.assertRaises(ValueError):
                            provision.fresh_admission(
                                "123", time.monotonic() + 5, required_bytes=required, required_entries=100
                            )
                    with self.assertRaises(TypeError):
                        inspect.signature(provision.fresh_admission).bind("123", time.monotonic() + 5)

    def test_changed_export_and_extra_content_refused_before_attempt(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            checkout, inputs = self.prepared(root)
            with patch.object(provision, "COURSE", root), patch.object(provision, "CHECKOUT", checkout):
                provision._verify_inputs(inputs, inputs.digest(), prepared_only=True, job_id="123")
                (checkout / "extra.py").write_text("inert")
                with self.assertRaisesRegex(ValueError, "Unexplained"):
                    provision._verify_inputs(inputs, inputs.digest(), prepared_only=True, job_id="123")
                (checkout / "extra.py").unlink()
                (checkout / "requirements/inference.txt").write_text("changed")
                with self.assertRaisesRegex(ValueError, "changed"):
                    provision._verify_inputs(inputs, inputs.digest(), prepared_only=True, job_id="123")
            self.assertFalse(list(root.glob("attempt-*")))

    def test_prepared_root_retains_only_bounded_owned_job_log(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            checkout, inputs = self.prepared(root)
            with patch.object(provision, "COURSE", root), patch.object(provision, "CHECKOUT", checkout):
                provision._verify_inputs(inputs, inputs.digest(), prepared_only=True, job_id="123")
                extra = root / "logs/other.log"
                extra.write_bytes(b"inert")
                with self.assertRaisesRegex(ValueError, "unexpected entries"):
                    provision._verify_inputs(inputs, inputs.digest(), prepared_only=True, job_id="123")
                extra.unlink()
                log = root / "logs/cpu-123.log"
                log.chmod(0o666)
                with self.assertRaisesRegex(ValueError, "Unsafe course|Launch log"):
                    provision._verify_inputs(inputs, inputs.digest(), prepared_only=True, job_id="123")

    def test_controller_runs_pip_once_and_never_starts_target_after_install(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            checkout, inputs = self.prepared(root)
            commands: list[list[str]] = []
            fixture = InstallationLayoutTests().fixture()

            with (
                patch.object(provision, "COURSE", root),
                patch.object(provision, "CHECKOUT", checkout),
                patch.object(provision, "_target"),
                patch.object(
                    provision,
                    "fresh_admission",
                    side_effect=[
                        self.admission(),
                        self.admission(),
                        replace(
                            self.admission(),
                            quota_free_bytes_lower_bound=3_000_000_000,
                            quota_free_entries=1000,
                        ),
                    ],
                ) as capacity,
                patch.object(provision.wheels, "load_inventory", return_value=(fixture[1],)),
                patch.object(
                    provision, "_command", side_effect=self.installation_command(root, commands, fixture)
                ),
                patch.object(provision, "_venv_admission"),
                patch.object(provision.metadata, "KNOWN_PYTHON", Path(sys.executable)),
            ):
                attempt = provision.run_prepared(inputs, reviewed_sha256=inputs.digest(), job_id="123")
                with self.assertRaisesRegex(ValueError, "preparation"):
                    provision.run_prepared(inputs, reviewed_sha256=inputs.digest(), job_id="123")
                self.assertEqual(capacity.call_count, 3)
                requirements = json.loads((attempt / "pre-pip-requirements.json").read_bytes())
                self.assertLess(capacity.call_args.kwargs["required_bytes"], provision.RESERVE + 1_000_000)
                self.assertEqual(capacity.call_args.kwargs["required_bytes"], requirements["required_bytes"])
                self.assertEqual(
                    requirements["required_entries"],
                    requirements["layout"]["additional_entries"] + provision.FINAL_RECEIPT_ENTRIES,
                )
                self.assertLess(
                    json.loads((attempt / "pre-pip-admission.json").read_bytes())[
                        "quota_free_bytes_lower_bound"
                    ],
                    provision.CEILING,
                )
            pip = [i for i, c in enumerate(commands) if "install" in c]
            self.assertEqual(len(pip), 1)
            self.assertIn("--require-hashes", commands[pip[0]])
            self.assertIn("--no-deps", commands[pip[0]])
            self.assertEqual(
                [c[-2] for c in commands if "-c" in c], ["stage", "extract", "layout", "inventory"]
            )
            self.assertEqual(commands[-1][0], str(Path(sys.executable)))
            self.assertNotIn(str(root / "venvs/inference/bin/python"), [c[0] for c in commands[pip[0] + 1 :]])
            self.assertFalse(json.loads((attempt / "outcome.json").read_text())["runtime_verified"])

    def test_failed_phase_preserves_attempt_and_prevents_pip_or_retry(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            checkout, inputs = self.prepared(root)

            def fail(argv, deadline, **kwargs):
                (root / "staging/wheels/partial").write_bytes(b"inert partial")
                raise ValueError("inert stage failure")

            with (
                patch.object(provision, "COURSE", root),
                patch.object(provision, "CHECKOUT", checkout),
                patch.object(provision, "_target"),
                patch.object(provision, "fresh_admission", return_value=self.admission()),
                patch.object(provision, "_command", side_effect=fail) as command,
            ):
                with self.assertRaisesRegex(ValueError, "inert stage"):
                    provision.run_prepared(inputs, reviewed_sha256=inputs.digest(), job_id="123")
                self.assertEqual(command.call_count, 1)
                with self.assertRaises(ValueError):
                    provision.run_prepared(inputs, reviewed_sha256=inputs.digest(), job_id="123")
            attempts = list(root.glob("attempt-*"))
            self.assertEqual(len(attempts), 1)
            self.assertTrue((attempts[0] / "failure.json").exists())
            self.assertEqual((root / "staging/wheels/partial").read_bytes(), b"inert partial")

    def test_failed_command_receipt_keeps_bounded_output_before_refusal(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt = Path(temporary) / "command.json"
            result = runtime.CommandResult("timeout", -9, b"partial", True, True, 123)
            with (
                patch.object(provision.runtime, "run_command", return_value=result),
                self.assertRaisesRegex(ValueError, "cleanly"),
            ):
                provision._command(["/inert"], time.monotonic() + 1, receipt=receipt)
            self.assertEqual(json.loads(receipt.read_text())["output"], "partial")
            self.assertEqual(stat.S_IMODE(receipt.stat().st_mode), 0o444)


class PreparedExportTests(unittest.TestCase):
    def test_git_refuses_missing_objects_with_transports_blocked_and_no_inherited_policy(self):
        calls = []

        def unavailable(argv, **kwargs):
            calls.append((argv, kwargs))
            return subprocess.CompletedProcess(argv, 1, stdout=b"")

        with (
            patch.dict(os.environ, {"GIT_ALLOW_PROTOCOL": "https:file", "INERT_EXPORT_ENV": "inherited"}),
            patch.object(export.subprocess, "run", side_effect=unavailable),
            self.assertRaisesRegex(ValueError, "provenance unavailable"),
        ):
            export._git(Path("/inert"), ["ls-tree", "HEAD"], time.monotonic() + 5)
        self.assertEqual(len(calls), 1)
        environment = calls[0][1]["env"]
        self.assertEqual(environment["GIT_ALLOW_PROTOCOL"], "")
        self.assertNotIn("INERT_EXPORT_ENV", environment)
        self.assertEqual(calls[0][1]["stdin"], subprocess.DEVNULL)
        self.assertLessEqual(calls[0][1]["timeout"], 5)

    def arguments(self, root):
        evidence = root / "allocation-input.json"
        evidence.write_bytes(b'{"fixture":"inert filesystem-policy evidence"}\n')
        return {
            "allocation_unit_upper_bound": 65536,
            "allocation_evidence": evidence,
            "allocation_evidence_sha256": hashlib.sha256(evidence.read_bytes()).hexdigest(),
            "allocation_justification": "Inert test fixture; not an observed filesystem bound.",
        }

    def source(self, root):
        source = root / "source"
        original = Path(__file__).resolve().parents[2]
        for name in provision.FILES:
            target = source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((original / name).read_bytes())
        environment = {
            "PATH": os.defpath,
            "HOME": "/nonexistent",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_AUTHOR_NAME": "Inert Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Inert Fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }
        for args in (["init", "--quiet"], ["add", "."], ["commit", "--quiet", "-m", "inert fixture"]):
            subprocess.run(
                ["/usr/bin/git", "-C", str(source), *args],
                env=environment,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
        return source

    def test_exact_committed_export_has_deterministic_external_binding(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = self.source(root)
            (source / "unrelated.env").write_text("INERT_ENV=excluded")
            arguments = self.arguments(root)
            old = os.umask(0)
            try:
                first = export.export_prepared(source, root / "first", **arguments)
                second = export.export_prepared(source, root / "second", **arguments)
            finally:
                os.umask(old)
            self.assertEqual(first.manifest_sha256, second.manifest_sha256)
            self.assertEqual(
                export.load_binding(first.bundle, manifest_sha256=first.manifest_sha256), first.inputs
            )
            course = first.bundle / "course"
            checkout = course / "checkouts/pilot"
            actual = {p.relative_to(checkout).as_posix() for p in checkout.rglob("*") if p.is_file()}
            self.assertEqual(actual, provision.FILES)
            with patch.object(provision, "COURSE", course), patch.object(provision, "CHECKOUT", checkout):
                provision._verify_inputs(first.inputs, first.inputs.digest(), prepared_only=True)
            for path in first.bundle.rglob("*"):
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700 if path.is_dir() else 0o444)
            manifest = json.loads((first.bundle / "manifest.json").read_bytes())
            self.assertEqual(
                manifest["total_input_bytes"], sum((source / name).stat().st_size for name in provision.FILES)
            )
            self.assertEqual(
                manifest["allocation_basis"]["evidence_sha256"], arguments["allocation_evidence_sha256"]
            )

    def test_source_changes_and_links_are_refused_before_creation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = self.source(root)
            arguments = self.arguments(root)
            file = source / "requirements/dev.txt"
            original = file.read_bytes()
            for kind in ("changed", "symlink", "hardlink", "oversize"):
                file.unlink()
                if kind == "symlink":
                    target = root / "linked"
                    target.write_bytes(original)
                    file.symlink_to(target)
                elif kind == "hardlink":
                    target = root / "hardlinked"
                    target.write_bytes(original)
                    os.link(target, file)
                else:
                    file.write_bytes(b"changed" if kind == "changed" else b"x" * (wheels.MAX_RECORD + 1))
                destination = root / kind
                with self.subTest(kind=kind), self.assertRaises((ValueError, OSError)):
                    export.export_prepared(source, destination, **arguments)
                self.assertFalse(destination.exists())

    def test_invalid_evidence_budget_and_existing_destination_are_not_reused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = self.source(root)
            arguments = self.arguments(root)
            for changes in (
                {"allocation_evidence_sha256": "0" * 64},
                {"allocation_unit_upper_bound": 12345},
                {"allocation_justification": ""},
            ):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    export.export_prepared(source, root / "absent", **(arguments | changes))
                self.assertFalse((root / "absent").exists())
            with patch.object(export, "MAX_SOURCE_BYTES", 1), self.assertRaises(ValueError):
                export.export_prepared(source, root / "absent", **arguments)
            existing = root / "existing"
            existing.mkdir()
            (existing / "keep").write_text("owned content")
            with self.assertRaises(FileExistsError):
                export.export_prepared(source, existing, **arguments)
            self.assertEqual([p.name for p in existing.iterdir()], ["keep"])
            self.assertEqual((existing / "keep").read_text(), "owned content")

    def test_partial_write_retains_failure_without_completion_or_retry(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = self.source(root)
            arguments = self.arguments(root)
            destination = root / "partial"
            original_write = export._write
            copied: list[str] = []

            def fail(root_fd, name, raw):
                if len(copied) == 2 and name != "failure.json":
                    raise OSError("inert failure")
                original_write(root_fd, name, raw)
                copied.append(name)

            with patch.object(export, "_write", side_effect=fail), self.assertRaises(OSError):
                export.export_prepared(source, destination, **arguments)
            self.assertEqual(sum(path.is_file() for path in (destination / "course").rglob("*")), 2)
            self.assertTrue((destination / "failure.json").exists())
            self.assertFalse((destination / "manifest.json").exists())
            with self.assertRaises(FileExistsError):
                export.export_prepared(source, destination, **arguments)
            with self.assertRaises(ValueError):
                export.load_binding(destination, manifest_sha256="0" * 64)


class CPULaunchTests(unittest.TestCase):
    @contextmanager
    def prepared_course(self):
        """Real private export/journals; only native PACE observations are fixtures."""
        course = self.root / "prepared-course"
        shutil.copytree(self.bundle.bundle / "course", course)
        (course / "logs").mkdir(mode=0o700)
        course.chmod(0o700)
        intent = copy.deepcopy(self.intent)
        intent["course_root"] = str(course)
        intent["filesystem"] = str(course.parent)
        authority = self.authority(intent)
        mount = {
            "status": "ok",
            "record": {
                "mount_id": "17",
                "mountpoint": str(course.parent),
                "root": "/",
                "filesystem_type": "nfs4",
                "source": home_quota.SOURCE,
            },
        }
        quota = json.dumps(
            {
                "home": {
                    "finished_utc": datetime.now(UTC).isoformat(),
                    "candidate_before": home_remote.base.identity(course.stat()),
                    "candidate_mount_before": 17,
                    "mount_before": mount,
                }
            }
        )

        def native_capacity(text, *, required_bytes, required_entries):
            self.assertEqual(text, quota)
            if required_bytes > 10_000_000_000 or required_entries > 10000:
                raise ValueError("Insufficient inert capacity")
            return home_quota.Capacity(
                10_000_000_000, 10000, 10, 10010, 10010, "finite_reported_limit", 10_000_000_000, 10000
            )

        with (
            patch.object(provision, "COURSE", course),
            patch.object(provision, "CHECKOUT", course / "checkouts/pilot"),
            patch.object(provision, "UID", os.getuid()),
            patch.object(home_quota, "PARENT", course.parent),
            patch.object(home_remote, "mount_for_fd", return_value=mount),
            patch.object(home_quota, "from_text", side_effect=native_capacity),
        ):
            admission = launch.make_prepared_admission(intent, quota_text=quota, review_authority=authority)
            yield course, intent, authority, admission

    def held_job(self, intent):
        return (
            f"JobId=123 JobName={intent['job_name']} UserId=fbrunner3({os.getuid()}) "
            "JobState=PENDING Reason=JobHeldUser Partition=coc-cpu Account=coc QOS=coc-ice "
            "NumNodes=1 NumCPUs=2 Requeue=0 Restarts=0 TimeLimit=00:30:00 MinMemoryNode=8G "
            "ReqTRES=cpu=2,mem=8G,node=1,billing=2"
        )

    def submit_and_release(self, course, intent, authority, admission):
        state = course / "logs"
        receipt = launch.submit_once(
            state,
            intent,
            fresh_admission=admission,
            review_authority=authority,
            submit=lambda _: "123",
            lookup=lambda *_: [self.candidate(intent)],
        )
        launch.release_once(
            state,
            intent,
            receipt,
            job_text=self.held_job(intent),
            review_authority=authority,
            release=lambda _: None,
        )
        (state / "cpu-123.log").write_bytes(b"inert bounded CPU log")
        return receipt

    def test_prepared_root_submission_binds_real_export_mount_and_remaining_records(self):
        with self.prepared_course() as (course, intent, authority, admission):
            self.assertFalse(admission["course_root_absent"])
            self.assertLess(
                admission["phase_requirements"]["required_bytes"],
                intent["initial_requirements"]["required_bytes"],
            )
            self.assertLess(
                admission["phase_requirements"]["required_entries"],
                intent["initial_requirements"]["required_entries"],
            )
            altered = copy.deepcopy(admission)
            altered["prepared_root"]["inode"] += 1
            with self.assertRaisesRegex(ValueError, "identity changed"):
                launch.submit_once(
                    course / "logs",
                    intent,
                    fresh_admission=altered,
                    review_authority=authority,
                    submit=lambda _: self.fail("changed root"),
                    lookup=lambda *_: self.fail("changed root"),
                )
            self.assertEqual(list((course / "logs").iterdir()), [])
            extra = course / "checkouts/pilot/unreviewed.py"
            extra.write_text("inert")
            with self.assertRaisesRegex(ValueError, "Unexplained export"):
                launch.validate_fresh_admission(intent, admission, review_authority=authority)
            extra.unlink()
            receipt = self.submit_and_release(course, intent, authority, admission)
            self.assertEqual(launch.read_job_authority(course / "logs", intent, "123"), receipt)
            provision._verify_inputs(
                self.bundle.inputs,
                self.bundle.inputs.digest(),
                prepared_only=True,
                job_id="123",
                launch_intent=intent,
            )
            extra = course / "logs/other.log"
            extra.write_text("inert")
            with self.assertRaisesRegex(ValueError, "unexpected entries"):
                launch.read_job_authority(course / "logs", intent, "123")

    def test_retained_sources_receipt_and_stale_queue_refuse_job_entry(self):
        with self.prepared_course() as (course, intent, authority, admission):
            self.submit_and_release(course, intent, authority, admission)
            state = course / "logs"
            attempt = state / f"launch-{intent['attempt_id']}"
            for filename in (
                "authority-status.json",
                "authority-plan.json",
                "authority-source.txt",
                "job.json",
            ):
                path = attempt / filename
                original = path.read_bytes()
                path.chmod(0o600)
                path.write_bytes(original + b" ")
                with self.subTest(filename=filename), self.assertRaises(ValueError):
                    launch.read_job_authority(state, intent, "123")
                path.write_bytes(original)
                path.chmod(0o444)
            with self.assertRaises(ValueError):
                launch.read_job_authority(state, intent, "124")
            later = datetime.now(UTC) + timedelta(seconds=901)

            class Later(datetime):
                @classmethod
                def now(cls, tz=None):
                    return later

            with patch.object(launch, "datetime", Later), self.assertRaisesRegex(ValueError, "stale/future"):
                launch.read_job_authority(state, intent, "123")
            (attempt / "release-authority.json").unlink()
            with self.assertRaisesRegex(ValueError, "incomplete records"):
                launch.read_job_authority(state, intent, "123")

    def test_planted_authority_source_cannot_reach_first_submit(self):
        with self.prepared_course() as (course, intent, authority, admission):
            state = course / "logs"
            launch.write_intent(state, intent)
            attempt = state / f"launch-{intent['attempt_id']}"
            attempt.mkdir(mode=0o700)
            (attempt / "launcher.lock").write_bytes(b"")
            (attempt / "authority-status.json").write_bytes(authority.status_snapshot)
            with self.assertRaisesRegex(ValueError, "lack a bound job"):
                launch.submit_once(
                    state,
                    intent,
                    fresh_admission=admission,
                    review_authority=authority,
                    submit=lambda _: self.fail("planted source must not submit"),
                    lookup=lambda *_: self.fail("planted source must not lookup"),
                )
            self.assertFalse((attempt / "submission-started.json").exists())

    def test_partial_release_sources_are_preserved_and_not_retried(self):
        with self.prepared_course() as (course, intent, authority, admission):
            state = course / "logs"
            receipt = launch.submit_once(
                state,
                intent,
                fresh_admission=admission,
                review_authority=authority,
                submit=lambda _: "123",
                lookup=lambda *_: [self.candidate(intent)],
            )
            original = launch._write_source_once

            def interrupted(path, raw):
                original(path, raw)
                raise OSError("inert source retention interruption")

            with (
                patch.object(launch, "_write_source_once", side_effect=interrupted),
                self.assertRaises(OSError),
            ):
                launch.release_once(
                    state,
                    intent,
                    receipt,
                    job_text=self.held_job(intent),
                    review_authority=authority,
                    release=lambda _: self.fail("interrupted before release"),
                )
            attempt = state / f"launch-{intent['attempt_id']}"
            retained = (attempt / "authority-status.json").read_bytes()
            with self.assertRaisesRegex(ValueError, "reconciliation"):
                launch.release_once(
                    state,
                    intent,
                    receipt,
                    job_text=self.held_job(intent),
                    review_authority=authority,
                    release=lambda _: self.fail("must not retry release"),
                )
            self.assertEqual((attempt / "authority-status.json").read_bytes(), retained)
            self.assertFalse((attempt / "release-started.json").exists())

    def test_job_entry_rechecks_actual_retained_authority_after_observation(self):
        with self.prepared_course() as (course, intent, authority, admission):
            self.submit_and_release(course, intent, authority, admission)
            payload = base64.urlsafe_b64encode(launch.canonical(intent)).decode("ascii")
            now = [datetime.now(UTC)]

            class Clock(datetime):
                @classmethod
                def now(cls, tz=None):
                    return now[0]

            def observe(*args, **kwargs):
                now[0] += timedelta(seconds=901)
                return runtime.CommandResult("ok", 0, b"inert", True, True, 10)

            with (
                patch.object(launch, "datetime", Clock),
                patch.object(provision, "_target"),
                patch.object(provision, "_command", side_effect=observe),
                patch.object(home_quota, "observe", return_value="inert"),
                patch.object(launch.Path, "read_text", return_value="inert"),
                patch.object(launch, "verify_cpu_job"),
                patch.object(provision, "run_prepared") as installer,
                patch.dict(
                    os.environ,
                    {
                        "SLURM_JOB_ID": "123",
                        "SLURM_JOB_NAME": intent["job_name"],
                        "SLURM_CLUSTER_NAME": "ice-slurm",
                    },
                ),
                self.assertRaisesRegex(ValueError, "stale/future"),
            ):
                launch.run_job(payload)
            installer.assert_not_called()

    def test_transport_recomputes_initial_requirements_from_verified_inputs(self):
        for key in self.intent["initial_requirements"]:
            altered = copy.deepcopy(self.intent)
            altered["initial_requirements"][key] += 1
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "reviewed export"):
                launch.pack_transport(
                    self.bundle.bundle,
                    manifest_sha256=self.bundle.manifest_sha256,
                    intent=altered,
                )

    def test_initial_native_and_shared_capacity_shortfalls_refuse_before_effects(self):
        initial = self.intent["initial_requirements"]
        admitted = self.fresh_admission()
        self.assertLess(initial["required_bytes"], provision.CEILING)
        launch.validate_fresh_admission(self.intent, admitted, review_authority=self.review_authority)
        for field, required in (
            ("quota_free_bytes", initial["required_bytes"]),
            ("quota_free_entries", initial["required_entries"]),
            ("filesystem_free_bytes", initial["required_bytes"]),
            ("filesystem_free_entries", initial["required_entries"]),
        ):
            state = self.root / field
            state.mkdir(mode=0o700)
            with self.subTest(field=field), self.assertRaises(ValueError):
                launch.submit_once(
                    state,
                    self.intent,
                    fresh_admission=admitted | {field: required - 1},
                    review_authority=self.review_authority,
                    submit=lambda _: self.fail("shortfall must prevent submit"),
                    lookup=lambda *_: self.fail("shortfall must prevent lookup"),
                )
            self.assertEqual(list(state.iterdir()), [])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        fixture = PreparedExportTests()
        self.source = fixture.source(self.root)
        evidence = self.root / "allocation-basis.json"
        evidence.write_bytes(
            launch.canonical(
                {
                    "version": 1,
                    "filesystem": str(home_quota.PARENT),
                    "observed_at": "2026-11-07T10:00:00+00:00",
                    "allocation_unit_upper_bound": 4096,
                    "source": "inert fixture; not a real filesystem-policy observation",
                }
            )
        )
        self.export_arguments: dict[str, Any] = {
            "allocation_unit_upper_bound": 4096,
            "allocation_evidence": evidence,
            "allocation_evidence_sha256": hashlib.sha256(evidence.read_bytes()).hexdigest(),
            "allocation_justification": "Inert fixture only; not allocation-policy evidence.",
        }
        self.bundle = export.export_prepared(self.source, self.root / "bundle", **self.export_arguments)
        self.intent = launch.make_intent(
            self.bundle.bundle,
            manifest_sha256=self.bundle.manifest_sha256,
            authority_actor="florinbrunner",
            session="62078662-bb97-46a3-b741-de7d9ae5ee1c",
            epoch=6,
            attempt_id="12345678-1234-4234-8234-123456789abc",
            reviewed_plan_sha256="a" * 64,
        )

    @staticmethod
    def candidate(intent, job_id="123"):
        return {
            "id": job_id,
            "name": intent["job_name"],
            "principal": "fbrunner3",
            "cluster": "ice-slurm",
        }

    def authority(self, intent):
        source = "https://example.invalid/owner-decision-fixture"
        plan = launch.canonical(
            {
                "version": 1,
                "task": "T030",
                "course_root": intent["course_root"],
                "home_adoption_proposal": {
                    "root": intent["course_root"],
                    "authorized": True,
                    "owner_decision": source,
                },
            }
        )
        intent["reviewed_plan_sha256"] = hashlib.sha256(plan).hexdigest()
        status = launch.canonical(
            {
                "ledger_head": "d" * 40,
                "server_time": int(datetime.now(UTC).timestamp()),
                "tasks": [
                    {
                        "id": "T030",
                        "state": "review",
                        "epoch": 6,
                        "lease": {"actor": "florinbrunner", "session": intent["session"], "expires_at": 1},
                        "submission": {"pr": 110, "head": intent["source_commit"], "submitted_at": 1},
                    }
                ],
            }
        )
        return launch.ReviewAuthority(status, plan, source)

    def fresh_admission(self, intent=None):
        bound = intent or self.intent
        self.review_authority = self.authority(bound)
        quota = {
            "observed_at": datetime.now(UTC).isoformat(),
            "course_root": bound["course_root"],
            "course_root_absent": True,
            "parent_uid": provision.UID,
            "quota_free_bytes": bound["initial_requirements"]["required_bytes"],
            "quota_free_entries": bound["initial_requirements"]["required_entries"],
            "filesystem_free_bytes": bound["initial_requirements"]["required_bytes"],
            "filesystem_free_entries": bound["initial_requirements"]["required_entries"],
            "quota_evidence_sha256": "b" * 64,
            "filesystem": str(home_quota.PARENT),
            "allocation_unit_upper_bound": bound["allocation_unit_upper_bound"],
            "allocation_evidence_sha256": bound["allocation_evidence_sha256"],
            "reviewed_plan_sha256": bound["reviewed_plan_sha256"],
            "partition": launch.JOB_PROFILE["partition"],
            "account": launch.JOB_PROFILE["account"],
            "qos": launch.JOB_PROFILE["qos"],
            "cpus": launch.JOB_PROFILE["cpus"],
            "memory_mb": launch.JOB_PROFILE["memory_mb"],
            "seconds": launch.JOB_PROFILE["seconds"],
            "gpu_count": 0,
            "requeue": False,
        }
        return launch.make_review_admission(bound, quota, self.review_authority)

    def transfer(self, parent):
        destination = parent / "python-test-anchoring"
        intent = launch.make_intent(
            self.bundle.bundle,
            manifest_sha256=self.bundle.manifest_sha256,
            authority_actor="florinbrunner",
            session="62078662-bb97-46a3-b741-de7d9ae5ee1c",
            epoch=6,
            attempt_id="12345678-1234-4234-8234-123456789abc",
            reviewed_plan_sha256="a" * 64,
            course_root=destination,
        )
        with patch.object(provision, "COURSE", destination):
            admission = self.fresh_admission(intent)
        admission["parent_uid"] = os.getuid()
        return intent, admission

    def trampoline_fixture(self, name="trampoline-course"):
        course = self.root / name
        checkout = course / "checkouts/pilot"
        (checkout / "scripts/slurm").mkdir(parents=True, mode=0o700)
        (course / "logs").mkdir(mode=0o700)
        with patch.object(provision, "COURSE", course):
            intent = launch.make_intent(
                self.bundle.bundle,
                manifest_sha256=self.bundle.manifest_sha256,
                authority_actor="florinbrunner",
                session="62078662-bb97-46a3-b741-de7d9ae5ee1c",
                epoch=6,
                attempt_id="12345678-1234-4234-8234-123456789abc",
                reviewed_plan_sha256="a" * 64,
                course_root=course,
            )
        payload = base64.urlsafe_b64encode(launch.canonical(intent)).decode("ascii")
        environment = {
            "SLURM_JOB_ID": "123",
            "SLURM_JOB_NAME": intent["job_name"],
            "SLURM_CLUSTER_NAME": "ice-slurm",
        }
        path = checkout / "scripts/slurm/pace_trampoline.py"
        return course, checkout, intent, payload, environment, path

    @staticmethod
    def log_frames(path):
        raw = path.read_bytes()
        if not raw.startswith(trampoline.LOG_MAGIC):
            raise AssertionError("missing log magic")
        offset = len(trampoline.LOG_MAGIC)
        rows = []
        while offset < len(raw):
            header_size = struct.unpack_from(">I", raw, offset)[0]
            offset += 4
            header = json.loads(raw[offset : offset + header_size])
            offset += header_size
            output_size = struct.unpack_from(">Q", raw, offset)[0]
            offset += 8
            output = raw[offset : offset + output_size]
            offset += output_size
            rows.append((header, output))
        return rows

    def test_trampoline_retains_early_import_failure_without_echoing_exception(self):
        course, checkout, intent, payload, environment, path = self.trampoline_fixture()

        def fail_import(module_name):
            self.assertEqual(module_name, "scripts.slurm.pace_runtime")
            raise ImportError("fixture-secret-not-retained")

        with patch.object(trampoline, "__file__", str(path)):
            code = trampoline.run_trampoline(payload, environment=environment, runtime_loader=fail_import)
        self.assertEqual(code, 1)
        rows = self.log_frames(course / "logs/cpu-123.log")
        self.assertEqual([row[0]["event"] for row in rows], ["started", "failed_before_completion"])
        self.assertEqual(rows[-1][0]["error_type"], "ImportError")
        self.assertNotIn(b"fixture-secret-not-retained", (course / "logs/cpu-123.log").read_bytes())
        self.assertEqual(stat.S_IMODE((course / "logs/cpu-123.log").stat().st_mode), 0o600)

    def run_exported_trampoline(self, *, child_source=None, missing_runtime=False, name="exported"):
        course, checkout, intent, payload, environment, path = self.trampoline_fixture(name)
        shutil.copytree(self.bundle.bundle / "course/checkouts/pilot", checkout, dirs_exist_ok=True)
        if child_source is not None:
            child = checkout / "scripts/slurm/pace_launch.py"
            child.chmod(0o600)
            child.write_text(child_source)
            child.chmod(0o444)
        if missing_runtime:
            (checkout / "scripts/slurm/pace_runtime.py").unlink()
        with (
            patch.object(provision, "COURSE", course),
            patch.object(provision.metadata, "KNOWN_PYTHON", Path(sys.executable)),
        ):
            script = launch.render_cpu_batch(intent, course_root=course)
        result = subprocess.run(
            ["/bin/bash", "-c", script],
            env=environment | {"PATH": os.defpath, "PYTHONPATH": str(self.source)},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, b"")
        log = course / "logs/cpu-123.log"
        self.assertLessEqual(log.stat().st_size, trampoline.MAX_LOG_BYTES)
        self.assertFalse((course / "venvs").exists())
        return course, result, self.log_frames(log)

    def test_exported_isolated_script_records_missing_runtime_without_install(self):
        course, result, rows = self.run_exported_trampoline(missing_runtime=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(rows[-1][0]["event"], "failed_before_completion")
        self.assertEqual(rows[-1][0]["error_type"], "ModuleNotFoundError")

    @unittest.skipUnless(hasattr(os, "waitid"), "PACE/Linux waitid(WNOWAIT) required")
    def test_exported_isolated_script_child_writes_and_hashes_3mib_file(self):
        source = (
            "def run_job(payload):\n"
            "    import hashlib\n"
            "    from pathlib import Path\n"
            "    target = Path(__file__).resolve().parents[4] / 'ordinary-3MiB.bin'\n"
            "    target.write_bytes(b'x' * (3 * 1024 * 1024))\n"
            "    print(hashlib.sha256(target.read_bytes()).hexdigest())\n"
        )
        course, result, rows = self.run_exported_trampoline(child_source=source)
        self.assertEqual(result.returncode, 0)
        ordinary = course / "ordinary-3MiB.bin"
        self.assertEqual(ordinary.stat().st_size, 3 * 1024 * 1024)
        self.assertEqual(rows[-1][0]["status"], "ok")
        self.assertTrue(rows[-1][0]["direct_child_reaped"])
        self.assertTrue(rows[-1][0]["group_cleanup_signalled"])
        self.assertEqual(rows[-1][1].strip(), hashlib.sha256(ordinary.read_bytes()).hexdigest().encode())

    @unittest.skipUnless(hasattr(os, "waitid"), "PACE/Linux waitid(WNOWAIT) required")
    def test_exported_isolated_script_bounds_real_stdout_and_stderr(self):
        for fd in (1, 2):
            with self.subTest(fd=fd):
                source = (
                    "def run_job(payload):\n"
                    "    import os\n"
                    "    while True:\n"
                    f"        os.write({fd}, b'x' * 65536)\n"
                )
                course, result, rows = self.run_exported_trampoline(child_source=source, name=f"noisy-{fd}")
                self.assertEqual(result.returncode, 1)
                self.assertEqual(rows[-1][0]["status"], "output_limit")

    def test_trampoline_supervises_child_and_bounds_metadata_inclusive_log(self):
        course, checkout, intent, payload, environment, path = self.trampoline_fixture()
        observations = []

        class FakeRuntime:
            def run_command(self, argv, **kwargs):
                observations.append((argv, kwargs))
                return runtime.CommandResult("ok", 0, b"child-output", True, True, 456)

        with patch.object(trampoline, "__file__", str(path)):
            code = trampoline.run_trampoline(
                payload, environment=environment, runtime_loader=lambda _: FakeRuntime()
            )
        self.assertEqual(code, 0)
        argv, kwargs = observations[0]
        self.assertIn("scripts.slurm.pace_launch import run_job", argv[5])
        self.assertLess(kwargs["max_output_bytes"], trampoline.MAX_LOG_BYTES)
        self.assertEqual(
            {key: kwargs["env"][key] for key in environment},
            environment,
        )
        rows = self.log_frames(course / "logs/cpu-123.log")
        self.assertEqual(rows[-1][0]["status"], "ok")
        self.assertEqual(rows[-1][1], b"child-output")
        self.assertLessEqual((course / "logs/cpu-123.log").stat().st_size, trampoline.MAX_LOG_BYTES)

    def test_trampoline_rejects_excessive_child_output_within_metadata_inclusive_cap(self):
        course = self.root / "output-limit-course"
        checkout = course / "checkouts/pilot"
        (checkout / "scripts/slurm").mkdir(parents=True, mode=0o700)
        (course / "logs").mkdir(mode=0o700)
        with patch.object(provision, "COURSE", course):
            intent = launch.make_intent(
                self.bundle.bundle,
                manifest_sha256=self.bundle.manifest_sha256,
                authority_actor="florinbrunner",
                session="62078662-bb97-46a3-b741-de7d9ae5ee1c",
                epoch=6,
                attempt_id="87654321-4321-4321-8321-cba987654321",
                reviewed_plan_sha256="a" * 64,
                course_root=course,
            )
        payload = base64.urlsafe_b64encode(launch.canonical(intent)).decode("ascii")
        environment = {
            "SLURM_JOB_ID": "124",
            "SLURM_JOB_NAME": intent["job_name"],
            "SLURM_CLUSTER_NAME": "ice-slurm",
        }

        class NoisyRuntime:
            def run_command(self, argv, **kwargs):
                return runtime.CommandResult(
                    "output_limit", None, b"x" * kwargs["max_output_bytes"], True, True, 456
                )

        path = checkout / "scripts/slurm/pace_trampoline.py"
        with patch.object(trampoline, "__file__", str(path)):
            result = trampoline.run_trampoline(
                payload, environment=environment, runtime_loader=lambda _: NoisyRuntime()
            )
        log = course / "logs/cpu-124.log"
        self.assertEqual(result, 1)
        self.assertLessEqual(log.stat().st_size, trampoline.MAX_LOG_BYTES)
        rows = self.log_frames(log)
        self.assertEqual(rows[-1][0]["status"], "output_limit")

    def test_exact_export_transport_round_trip_creates_only_exclusive_course_tree(self):
        parent = self.root / "remote-parent"
        parent.mkdir(mode=0o700)
        intent, admission = self.transfer(parent)
        with (
            patch.object(provision, "COURSE", Path(intent["course_root"])),
            patch.object(provision, "UID", os.getuid()),
        ):
            payload = launch.pack_transport(
                self.bundle.bundle, manifest_sha256=self.bundle.manifest_sha256, intent=intent
            )
            destination, header = launch.receive_transport(
                payload,
                parent,
                intent=intent,
                expected_manifest_sha256=self.bundle.manifest_sha256,
                expected_plan_sha256=intent["reviewed_plan_sha256"],
                fresh_admission=admission,
                review_authority=self.review_authority,
            )
        self.assertEqual(header["inputs_sha256"], self.bundle.inputs.digest())
        self.assertEqual(set(p.name for p in destination.iterdir()), {"checkouts", "logs"})
        checkout = destination / "checkouts/pilot"
        self.assertEqual(
            {path.name for path in checkout.rglob("*") if path.is_file()},
            {Path(name).name for name in provision.FILES},
        )
        with patch.object(provision, "COURSE", destination), patch.object(provision, "CHECKOUT", checkout):
            (destination / "logs/cpu-123.log").write_bytes(b"")
            provision._verify_inputs(
                self.bundle.inputs, self.bundle.inputs.digest(), prepared_only=True, job_id="123"
            )
        imported = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-c",
                "import sys; sys.path.insert(0, sys.argv[1]); from scripts.slurm.pace_launch import run_job; from scripts.slurm.pace_trampoline import run_trampoline",
                str(checkout),
            ],
            env={"PATH": os.defpath, "HOME": "/nonexistent"},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(imported.returncode, 0, imported.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o700)

    def test_transport_refuses_changed_truncated_extra_and_existing_roots(self):
        parent = self.root / "transport-parent"
        parent.mkdir(mode=0o700)
        intent, admission = self.transfer(parent)
        with (
            patch.object(provision, "COURSE", Path(intent["course_root"])),
            patch.object(provision, "UID", os.getuid()),
        ):
            payload = launch.pack_transport(
                self.bundle.bundle, manifest_sha256=self.bundle.manifest_sha256, intent=intent
            )
        changed = bytearray(payload)
        changed[-1] ^= 1
        for bad in (
            payload[:-1],
            payload + b"extra",
            bytes(changed),
            payload[: len(launch.TRANSPORT_MAGIC)] + b"\x00\x00\x00\x01{}",
        ):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                with (
                    patch.object(provision, "COURSE", Path(intent["course_root"])),
                    patch.object(provision, "UID", os.getuid()),
                ):
                    launch.receive_transport(
                        bad,
                        parent,
                        intent=intent,
                        expected_manifest_sha256=self.bundle.manifest_sha256,
                        expected_plan_sha256=intent["reviewed_plan_sha256"],
                        fresh_admission=admission,
                        review_authority=self.review_authority,
                    )
            self.assertFalse((parent / "python-test-anchoring").exists())
        with (
            patch.object(provision, "COURSE", Path(intent["course_root"])),
            patch.object(provision, "UID", os.getuid()),
            self.assertRaisesRegex(ValueError, "reviewed digest"),
        ):
            launch.receive_transport(
                payload,
                parent,
                intent=intent,
                expected_manifest_sha256="0" * 64,
                expected_plan_sha256=intent["reviewed_plan_sha256"],
                fresh_admission=admission,
                review_authority=self.review_authority,
            )
        self.assertFalse((parent / "python-test-anchoring").exists())
        existing_parent = self.root / "existing-parent"
        existing_parent.mkdir(mode=0o700)
        intent, admission = self.transfer(existing_parent)
        existing = existing_parent / "python-test-anchoring"
        existing.mkdir(mode=0o700)
        marker = existing / "keep"
        marker.write_text("owned")
        with (
            patch.object(provision, "COURSE", Path(intent["course_root"])),
            patch.object(provision, "UID", os.getuid()),
            self.assertRaisesRegex(ValueError, "already exists"),
        ):
            launch.receive_transport(
                payload,
                existing_parent,
                intent=intent,
                expected_manifest_sha256=self.bundle.manifest_sha256,
                expected_plan_sha256=intent["reviewed_plan_sha256"],
                fresh_admission=admission,
                review_authority=self.review_authority,
            )
        self.assertEqual(marker.read_text(), "owned")

    def test_receiver_refuses_expired_authority_before_creating_root(self):
        parent = self.root / "expired-parent"
        parent.mkdir(mode=0o700)
        intent, admission = self.transfer(parent)
        self.review_authority = replace(
            self.review_authority,
            status_snapshot=launch.canonical(
                json.loads(self.review_authority.status_snapshot)
                | {"server_time": int(datetime.now(UTC).timestamp()) - 901}
            ),
        )
        with (
            patch.object(provision, "COURSE", Path(intent["course_root"])),
            patch.object(provision, "UID", os.getuid()),
        ):
            payload = launch.pack_transport(
                self.bundle.bundle, manifest_sha256=self.bundle.manifest_sha256, intent=intent
            )
            with self.assertRaisesRegex(ValueError, "authority"):
                launch.receive_transport(
                    payload,
                    parent,
                    intent=intent,
                    expected_manifest_sha256=self.bundle.manifest_sha256,
                    expected_plan_sha256=intent["reviewed_plan_sha256"],
                    fresh_admission=admission,
                    review_authority=self.review_authority,
                )
        self.assertFalse((parent / "python-test-anchoring").exists())

    def test_missing_or_changed_allocation_basis_refuses_intent(self):
        evidence = self.root / "missing-basis.json"
        evidence.write_bytes(b'{"fixture":"missing required filesystem basis"}\n')
        arguments = self.export_arguments | {
            "allocation_evidence": evidence,
            "allocation_evidence_sha256": hashlib.sha256(evidence.read_bytes()).hexdigest(),
        }
        malformed = export.export_prepared(self.source, self.root / "missing-basis-bundle", **arguments)
        with self.assertRaisesRegex(ValueError, "Allocation basis"):
            launch.make_intent(
                malformed.bundle,
                manifest_sha256=malformed.manifest_sha256,
                authority_actor="florinbrunner",
                session="62078662-bb97-46a3-b741-de7d9ae5ee1c",
                epoch=6,
                attempt_id="12345678-1234-4234-8234-123456789abc",
                reviewed_plan_sha256="a" * 64,
            )

    def test_cpu_script_binds_fixed_held_profile_and_exact_intent(self):
        launcher_source = (self.source / "scripts/slurm/pace_launch.py").read_text()
        self.assertIn("scripts/slurm/pace_launch.py", self.bundle.inputs.files)
        self.assertNotIn("from src.test_anchoring", launcher_source)
        script = launch.render_cpu_batch(self.intent)
        for line in (
            "#SBATCH --partition=coc-cpu",
            "#SBATCH --cpus-per-task=2",
            "#SBATCH --mem=8192M",
            "#SBATCH --time=00:30:00",
            "#SBATCH --no-requeue",
            "#SBATCH --hold",
            "#SBATCH --export=NIL",
            "#SBATCH --output=/dev/null",
            "#SBATCH --error=/dev/null",
        ):
            self.assertIn(line, script)
        self.assertNotIn("--gres", script)
        self.assertIn("pace_trampoline.py", script)
        self.assertNotIn("ulimit -f", script)
        self.assertIn(str(home_quota.COURSE), script)
        for other_root in (remote.COURSE, Path("/unrelated/course")):
            with self.subTest(root=other_root), self.assertRaises(ValueError):
                launch.render_cpu_batch(self.intent, course_root=other_root)
        with self.assertRaises(ValueError):
            launch.validate_intent(self.intent | {"filesystem": "/storage/ice1"})
        with self.assertRaises(ValueError):
            launch.render_cpu_batch(self.intent | {"job": {**launch.JOB_PROFILE, "gpu_count": 1}})

    def test_submit_intent_precedes_one_attempt_and_restart_is_lookup_only(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        scripts = []
        calls = []

        def lost(script):
            scripts.append(script)
            self.assertTrue((state / f"launch-intent-{self.intent['attempt_id']}.json").is_file())
            admission_path = state / f"launch-{self.intent['attempt_id']}" / "pre-submit-admission.json"
            self.assertTrue(admission_path.is_file())
            marker_path = state / f"launch-{self.intent['attempt_id']}" / "submission-started.json"
            self.assertTrue(marker_path.is_file())
            self.assertTrue(json.loads(marker_path.read_text())["admission_sha256"])
            calls.append("submit")
            raise TimeoutError("simulated lost response")

        with self.assertRaisesRegex(ValueError, "unresolved"):
            launch.submit_once(
                state,
                self.intent,
                fresh_admission=self.fresh_admission(),
                review_authority=self.review_authority,
                submit=lost,
                lookup=lambda *_: [],
            )
        self.assertEqual(calls, ["submit"])
        self.assertEqual(scripts, [launch.render_cpu_batch(self.intent)])
        recovered = launch.submit_once(
            state,
            self.intent,
            fresh_admission=None,
            submit=lambda script: self.fail("restart must not resubmit"),
            lookup=lambda name, principal, cluster: [self.candidate(self.intent)],
        )
        self.assertEqual(recovered["id"], "123")
        self.assertEqual(calls, ["submit"])

    def test_submit_refuses_stale_or_insufficient_fresh_admission_before_intent(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        stale = self.fresh_admission()
        stale["observed_at"] = (datetime.now(UTC) - timedelta(minutes=16)).isoformat()
        low_quota = self.fresh_admission() | {
            "quota_free_bytes": self.intent["initial_requirements"]["required_bytes"] - 1
        }
        existing_root = self.fresh_admission() | {"course_root_absent": False}
        for admission in (stale, low_quota, existing_root):
            with self.subTest(admission=admission), self.assertRaises(ValueError):
                launch.submit_once(
                    state,
                    self.intent,
                    fresh_admission=admission,
                    review_authority=self.review_authority,
                    submit=lambda _: self.fail("invalid admission must not submit"),
                    lookup=lambda *_: self.fail("invalid admission must not query or submit"),
                )
            attempt = state / f"launch-{self.intent['attempt_id']}"
            self.assertFalse((attempt / "submission-started.json").exists())
            self.assertFalse((attempt / "pre-submit-admission.json").exists())
            self.assertEqual(list(state.iterdir()), [])

    def test_expired_historical_admission_allows_lookup_but_no_new_submission(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        admission = self.fresh_admission()
        with self.assertRaisesRegex(ValueError, "unresolved"):
            launch.submit_once(
                state,
                self.intent,
                fresh_admission=admission,
                review_authority=self.review_authority,
                submit=lambda _: "123",
                lookup=lambda *_: [],
            )
        future = datetime.now(UTC) + timedelta(hours=2)

        class Later(datetime):
            @classmethod
            def now(cls, tz=None):
                return future

        with patch.object(launch, "datetime", Later):
            recovered = launch.submit_once(
                state,
                self.intent,
                fresh_admission=None,
                submit=lambda _: self.fail("historical attempt must never resubmit"),
                lookup=lambda *_: [self.candidate(self.intent)],
            )
            self.assertEqual(recovered["id"], "123")
            with self.assertRaises(ValueError):
                launch.validate_fresh_admission(self.intent, admission)

    def test_historical_recovery_does_not_recreate_disappeared_namespace(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        launch.submit_once(
            state,
            self.intent,
            fresh_admission=self.fresh_admission(),
            review_authority=self.review_authority,
            submit=lambda _: "123",
            lookup=lambda *_: [self.candidate(self.intent)],
        )
        attempt = state / f"launch-{self.intent['attempt_id']}"
        retained = state / "retained-attempt"
        original = launch.render_cpu_batch

        def move_attempt(intent):
            attempt.rename(retained)
            return original(intent)

        with patch.object(launch, "render_cpu_batch", side_effect=move_attempt):
            with self.assertRaises((OSError, ValueError)):
                launch.submit_once(
                    state,
                    self.intent,
                    fresh_admission=None,
                    submit=lambda _: self.fail("historical recovery cannot submit"),
                    lookup=lambda *_: self.fail("missing namespace must refuse before lookup"),
                )
        self.assertFalse(attempt.exists())
        self.assertTrue((retained / "job.json").is_file())

    def test_review_authority_requires_actual_snapshot_and_owner_plan(self):
        admission = self.fresh_admission()
        launch.validate_fresh_admission(self.intent, admission, review_authority=self.review_authority)
        for key, value in (("state", "leased"), ("epoch", 7), ("id", "T031")):
            snapshot = json.loads(self.review_authority.status_snapshot)
            snapshot["tasks"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                replace(self.review_authority, status_snapshot=launch.canonical(snapshot)).binding(
                    self.intent
                )
        for key, value in (("actor", "clinder2"), ("session", "other-session-identifier")):
            snapshot = json.loads(self.review_authority.status_snapshot)
            snapshot["tasks"][0]["lease"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                replace(self.review_authority, status_snapshot=launch.canonical(snapshot)).binding(
                    self.intent
                )
        for key, value in (("pr", 111), ("head", "0" * 40)):
            snapshot = json.loads(self.review_authority.status_snapshot)
            snapshot["tasks"][0]["submission"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                replace(self.review_authority, status_snapshot=launch.canonical(snapshot)).binding(
                    self.intent
                )
        for delta in (-901, 61):
            snapshot = json.loads(self.review_authority.status_snapshot)
            snapshot["server_time"] = int(datetime.now(UTC).timestamp()) + delta
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                replace(self.review_authority, status_snapshot=launch.canonical(snapshot)).binding(
                    self.intent
                )
        for authorized, source in (
            (False, self.review_authority.owner_decision_source),
            (True, "proposal only"),
        ):
            plan = json.loads(self.review_authority.reviewed_plan)
            plan["home_adoption_proposal"].update(authorized=authorized, owner_decision=source)
            raw = launch.canonical(plan)
            intent = self.intent | {"reviewed_plan_sha256": hashlib.sha256(raw).hexdigest()}
            with self.subTest(authorized=authorized, source=source), self.assertRaises(ValueError):
                replace(self.review_authority, reviewed_plan=raw, owner_decision_source=source).binding(
                    intent
                )
        with self.assertRaises(ValueError):
            launch.validate_fresh_admission(self.intent, admission)

    def test_authority_sources_reject_duplicate_fields_and_bind_retained_bytes(self):
        admission = self.fresh_admission()
        for field in ("status_snapshot", "reviewed_plan"):
            raw = getattr(self.review_authority, field)
            duplicate = b'{"task":"bad",' + raw[1:]
            if field == "status_snapshot":
                duplicate = b'{"server_time":0,' + raw[1:]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Duplicate"):
                replace(self.review_authority, **{field: duplicate}).binding(self.intent)
        changed = replace(self.review_authority, status_snapshot=self.review_authority.status_snapshot + b" ")
        with self.assertRaisesRegex(ValueError, "must match"):
            launch.validate_fresh_admission(self.intent, admission, review_authority=changed)
        with self.assertRaisesRegex(ValueError, "reviewed export"):
            launch.pack_transport(
                self.bundle.bundle,
                manifest_sha256=self.bundle.manifest_sha256,
                intent=self.intent | {"source_commit": "0" * 40},
            )

    def test_submit_expiry_after_marker_is_lookup_only_and_never_submits(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        admission = self.fresh_admission()
        clock = [datetime.now(UTC)]
        original = launch._write_once

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return clock[0]

        def write(path, value):
            original(path, value)
            if path.name == "submission-started.json":
                clock[0] += timedelta(seconds=901)

        with patch.object(launch, "datetime", Clock), patch.object(launch, "_write_once", side_effect=write):
            with self.assertRaises(ValueError):
                launch.submit_once(
                    state,
                    self.intent,
                    fresh_admission=admission,
                    review_authority=self.review_authority,
                    submit=lambda _: self.fail("expired authority must not submit"),
                    lookup=lambda *_: self.fail("refusal precedes lookup"),
                )
        recovered = launch.submit_once(
            state,
            self.intent,
            fresh_admission=None,
            submit=lambda _: self.fail("marker prevents any resubmission"),
            lookup=lambda *_: [self.candidate(self.intent)],
        )
        self.assertEqual(recovered["id"], "123")

    def test_receiver_rechecks_authority_after_frame_validation(self):
        parent = self.root / "delayed-parent"
        parent.mkdir(mode=0o700)
        intent, admission = self.transfer(parent)
        clock = [datetime.now(UTC)]
        original = launch.json.loads

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return clock[0]

        def parse(raw, *args, **kwargs):
            result = original(raw, *args, **kwargs)
            if type(result) is dict and "source" in result and "allocation_unit_upper_bound" in result:
                clock[0] += timedelta(seconds=901)
            return result

        with (
            patch.object(provision, "COURSE", Path(intent["course_root"])),
            patch.object(provision, "UID", os.getuid()),
        ):
            payload = launch.pack_transport(
                self.bundle.bundle, manifest_sha256=self.bundle.manifest_sha256, intent=intent
            )
            with (
                patch.object(launch, "datetime", Clock),
                patch.object(launch.json, "loads", side_effect=parse),
            ):
                with self.assertRaises(ValueError):
                    launch.receive_transport(
                        payload,
                        parent,
                        intent=intent,
                        expected_manifest_sha256=self.bundle.manifest_sha256,
                        expected_plan_sha256=intent["reviewed_plan_sha256"],
                        fresh_admission=admission,
                        review_authority=self.review_authority,
                    )
        self.assertFalse(Path(intent["course_root"]).exists())

    def test_release_requires_current_authority_and_rechecks_after_marker(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        admission = self.fresh_admission()
        receipt = launch.submit_once(
            state,
            self.intent,
            fresh_admission=admission,
            review_authority=self.review_authority,
            submit=lambda _: "123",
            lookup=lambda *_: [self.candidate(self.intent)],
        )
        job_text = (
            f"JobId=123 JobName={self.intent['job_name']} UserId=fbrunner3(3030262) "
            "JobState=PENDING Reason=JobHeldUser Partition=coc-cpu Account=coc QOS=coc-ice "
            "NumNodes=1 NumCPUs=2 Requeue=0 Restarts=0 TimeLimit=00:30:00 MinMemoryNode=8G "
            "ReqTRES=cpu=2,mem=8G,node=1,billing=2"
        )
        marker = state / f"launch-{self.intent['attempt_id']}" / "release-started.json"
        with self.assertRaises(ValueError):
            launch.release_once(
                state,
                self.intent,
                receipt,
                job_text=job_text,
                release=lambda _: self.fail("missing authority"),
            )
        self.assertFalse(marker.exists())
        clock = [datetime.now(UTC) + timedelta(hours=2)]
        snapshot = json.loads(self.review_authority.status_snapshot)
        snapshot.update(server_time=int(clock[0].timestamp()), ledger_head="e" * 40)
        refreshed = replace(self.review_authority, status_snapshot=launch.canonical(snapshot))
        original = launch._write_once

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return clock[0]

        def write(path, value):
            original(path, value)
            if path == marker:
                clock[0] += timedelta(seconds=901)

        with patch.object(launch, "datetime", Clock), patch.object(launch, "_write_once", side_effect=write):
            with self.assertRaises(ValueError):
                launch.release_once(
                    state,
                    self.intent,
                    receipt,
                    job_text=job_text,
                    review_authority=refreshed,
                    release=lambda _: self.fail("expired authority must not release"),
                )
        self.assertTrue(marker.exists())  # Historical quota did not require fictitious new root absence.
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            launch.release_once(
                state,
                self.intent,
                receipt,
                job_text=job_text,
                review_authority=self.review_authority,
                release=lambda _: self.fail("never repeat an uncertain release"),
            )

    def test_v1_admission_is_historical_lookup_only(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        admission = self.fresh_admission()
        with self.assertRaisesRegex(ValueError, "unresolved"):
            launch.submit_once(
                state,
                self.intent,
                fresh_admission=admission,
                review_authority=self.review_authority,
                submit=lambda _: "123",
                lookup=lambda *_: [],
            )
        legacy = {
            key: value
            for key, value in admission.items()
            if key not in {"review_authority", "filesystem_free_bytes", "filesystem_free_entries"}
        }
        legacy.update(
            version=1,
            authority_task="T030",
            authority_actor="florinbrunner",
            authority_session=self.intent["session"],
            authority_epoch=6,
            authority_expires_at=int(datetime.now(UTC).timestamp()) - 60,
            authority_ledger_sha256="c" * 64,
            observed_at=(datetime.now(UTC) - timedelta(hours=2)).isoformat(),
        )
        attempt = state / f"launch-{self.intent['attempt_id']}"
        path = attempt / "pre-submit-admission.json"
        record = json.loads(path.read_bytes()) | {"admission": legacy}
        path.chmod(0o600)
        path.write_bytes(launch.canonical(record))
        marker = attempt / "submission-started.json"
        record = json.loads(marker.read_bytes()) | {
            "admission_sha256": hashlib.sha256(path.read_bytes()).hexdigest()
        }
        marker.chmod(0o600)
        marker.write_bytes(launch.canonical(record))
        receipt = launch.submit_once(
            state,
            self.intent,
            fresh_admission=None,
            submit=lambda _: self.fail("historical attempt cannot submit"),
            lookup=lambda *_: [self.candidate(self.intent)],
        )
        self.assertEqual(receipt["id"], "123")
        with self.assertRaises(ValueError):
            launch.validate_fresh_admission(self.intent, legacy)
        with self.assertRaisesRegex(ValueError, "Historical"):
            launch.release_once(
                state,
                self.intent,
                receipt,
                job_text="",
                review_authority=self.review_authority,
                release=lambda _: self.fail("historical authority cannot release"),
            )
        fresh = self.root / "fresh-refusal"
        fresh.mkdir(mode=0o700)
        with self.assertRaises(ValueError):
            launch.submit_once(
                fresh,
                self.intent,
                fresh_admission=legacy,
                submit=lambda _: self.fail("no new effect from old lease"),
                lookup=lambda *_: [],
            )
        self.assertEqual(list(fresh.iterdir()), [])

    def test_attempt_parent_is_synced_after_creation_before_submit_callback(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        state_info = state.stat()
        attempt = state / f"launch-{self.intent['attempt_id']}"
        events: list[str] = []
        original_mkdir = os.mkdir
        original_fsync = os.fsync

        def mkdir(path, *args, **kwargs):
            result = original_mkdir(path, *args, **kwargs)
            if path == attempt.name:
                events.append("attempt-created")
            return result

        def fsync(fd):
            info = os.fstat(fd)
            if (info.st_dev, info.st_ino) == (state_info.st_dev, state_info.st_ino) and attempt.exists():
                events.append("state-synced-after-attempt")
            return original_fsync(fd)

        def submit(script):
            self.assertLess(events.index("attempt-created"), events.index("state-synced-after-attempt"))
            return "123"

        with (
            patch.object(launch.os, "mkdir", side_effect=mkdir),
            patch.object(launch.os, "fsync", side_effect=fsync),
        ):
            launch.submit_once(
                state,
                self.intent,
                fresh_admission=self.fresh_admission(),
                review_authority=self.review_authority,
                submit=submit,
                lookup=lambda *_: [self.candidate(self.intent)],
            )

    def test_interrupted_mkdir_retry_syncs_existing_intent_and_namespace_before_submit(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        attempt = state / f"launch-{self.intent['attempt_id']}"
        state_info = state.stat()
        original_fsync = os.fsync

        def fail_parent_sync(fd):
            info = os.fstat(fd)
            if attempt.exists() and (info.st_dev, info.st_ino) == (state_info.st_dev, state_info.st_ino):
                raise OSError("simulated interrupted parent sync")
            return original_fsync(fd)

        for _ in range(2):
            with patch.object(launch.os, "fsync", side_effect=fail_parent_sync), self.assertRaises(OSError):
                launch.submit_once(
                    state,
                    self.intent,
                    fresh_admission=self.fresh_admission(),
                    review_authority=self.review_authority,
                    submit=lambda _: self.fail("sync failure must prevent submission"),
                    lookup=lambda *_: self.fail("no external effect before durable intent"),
                )
        intent_path = state / f"launch-intent-{self.intent['attempt_id']}.json"
        expected = {path: (path.stat().st_dev, path.stat().st_ino) for path in (state, attempt, intent_path)}
        synced: set[Path] = set()

        def observe_sync(fd):
            info = os.fstat(fd)
            synced.update(path for path, inode in expected.items() if inode == (info.st_dev, info.st_ino))
            return original_fsync(fd)

        def submit(script):
            self.assertEqual(synced, set(expected))
            return "123"

        with patch.object(launch.os, "fsync", side_effect=observe_sync):
            launch.submit_once(
                state,
                self.intent,
                fresh_admission=self.fresh_admission(),
                review_authority=self.review_authority,
                submit=submit,
                lookup=lambda *_: [self.candidate(self.intent)],
            )

    def test_definitive_sbatch_id_mismatch_remains_rejected_after_restart(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        calls: list[str] = []

        def submit(script):
            calls.append("submit")
            return "123"

        def lookup(job_name: str, principal: str, cluster: str) -> list[dict[str, str]]:
            return [self.candidate(self.intent, "124")]

        with self.assertRaisesRegex(ValueError, "differs from unique job lookup"):
            launch.submit_once(
                state,
                self.intent,
                fresh_admission=self.fresh_admission(),
                review_authority=self.review_authority,
                submit=submit,
                lookup=lookup,
            )
        response_path = state / f"launch-{self.intent['attempt_id']}" / "sbatch-response.json"
        self.assertEqual(json.loads(response_path.read_text())["id"], "123")
        with self.assertRaisesRegex(ValueError, "differs from unique job lookup"):
            launch.submit_once(
                state,
                self.intent,
                fresh_admission=None,
                submit=lambda script: self.fail("restart must not resubmit"),
                lookup=lookup,
            )
        self.assertEqual(calls, ["submit"])

    def test_unresolved_or_multiple_submit_matches_never_resubmit(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        submissions = []

        def submit(script):
            submissions.append(script)
            return "123"

        for candidates in ([], [self.candidate(self.intent), self.candidate(self.intent, "124")]):
            with self.subTest(candidates=candidates), self.assertRaisesRegex(ValueError, "unresolved"):
                launch.submit_once(
                    state,
                    self.intent,
                    fresh_admission=self.fresh_admission(),
                    review_authority=self.review_authority,
                    submit=submit,
                    lookup=lambda *args, matches=candidates: matches,
                )
        self.assertEqual(len(submissions), 1)
        with self.assertRaisesRegex(ValueError, "unresolved"):
            launch.submit_once(
                state,
                self.intent,
                fresh_admission=self.fresh_admission(),
                review_authority=self.review_authority,
                submit=lambda script: self.fail("ambiguous attempt must remain lookup-only"),
                lookup=lambda *_: [],
            )

    def test_release_requires_exact_durable_held_job_and_never_repeats(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        receipt = launch.submit_once(
            state,
            self.intent,
            fresh_admission=self.fresh_admission(),
            review_authority=self.review_authority,
            submit=lambda script: "123",
            lookup=lambda *_: [self.candidate(self.intent)],
        )
        job_text = (
            f"JobId=123 JobName={self.intent['job_name']} UserId=fbrunner3(3030262) "
            "JobState=PENDING Reason=JobHeldUser Partition=coc-cpu Account=coc QOS=coc-ice "
            "NumNodes=1 NumCPUs=2 Requeue=0 Restarts=0 TimeLimit=00:30:00 MinMemoryNode=8G "
            "ReqTRES=cpu=2,mem=8G,node=1,billing=2"
        )
        released: list[str] = []
        launch.release_once(
            state,
            self.intent,
            receipt,
            job_text=job_text,
            release=released.append,
            review_authority=self.review_authority,
        )
        self.assertEqual(released, ["123"])
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            launch.release_once(
                state,
                self.intent,
                receipt,
                job_text=job_text,
                release=released.append,
                review_authority=self.review_authority,
            )
        self.assertEqual(released, ["123"])

        bad = job_text.replace("Reason=JobHeldUser", "Reason=Resources")
        other_state = self.root / "other-state"
        other_state.mkdir(mode=0o700)
        other_intent = self.intent | {
            "attempt_id": "12345678-9abd-4234-8234-123456789abd",
            "job_name": "team18-cpu-123456789abd",
        }
        other_receipt = launch.submit_once(
            other_state,
            other_intent,
            fresh_admission=self.fresh_admission(other_intent),
            review_authority=self.review_authority,
            submit=lambda script: "124",
            lookup=lambda *_: [
                {
                    "id": "124",
                    "name": "team18-cpu-123456789abd",
                    "principal": "fbrunner3",
                    "cluster": "ice-slurm",
                }
            ],
        )
        with self.assertRaisesRegex(ValueError, "Held CPU job"):
            launch.release_once(
                other_state,
                self.intent
                | {
                    "attempt_id": "12345678-9abd-4234-8234-123456789abd",
                    "job_name": "team18-cpu-123456789abd",
                },
                other_receipt,
                job_text=bad,
                review_authority=self.review_authority,
                release=lambda _: self.fail("invalid held job must not be released"),
            )

    def test_batch_entry_requires_job_pid_cgroup_quota_and_allocation_before_install(self):
        job_text = (
            f"JobId=123 JobName={self.intent['job_name']} UserId=fbrunner3(3030262) "
            "JobState=RUNNING Partition=coc-cpu Account=coc QOS=coc-ice NumNodes=1 NumCPUs=2 "
            "Requeue=0 Restarts=0 NodeList=ice-node TimeLimit=00:30:00 RunTime=00:01:00 "
            "MinMemoryNode=8G AllocTRES=cpu=2,mem=8G,node=1,billing=2"
        )
        pidinfo = (
            "Slurm JobId=123.batch ends at Sat Nov 7 22:00:00 2026\nJob remaining time is 1500 seconds\n"
        )
        quota = native_quota_text()
        outputs = iter(
            (
                runtime.CommandResult("ok", 0, job_text.encode(), True, True, 10),
                runtime.CommandResult("ok", 0, pidinfo.encode(), True, True, 11),
                runtime.CommandResult("ok", 0, quota.encode(), True, True, 12),
            )
        )
        environment = {
            "SLURM_JOB_ID": "123",
            "SLURM_JOB_NAME": self.intent["job_name"],
            "SLURM_CLUSTER_NAME": "ice-slurm",
        }
        payload = base64.urlsafe_b64encode(launch.canonical(self.intent)).decode("ascii")
        with (
            patch.object(provision, "_target"),
            patch.object(launch, "read_job_authority", return_value=self.candidate(self.intent)),
            patch.object(provision, "_verify_inputs"),
            patch.object(provision, "_command", side_effect=lambda *args, **kwargs: next(outputs)),
            patch.object(home_quota, "observe", return_value=quota),
            patch.object(
                launch.Path,
                "read_text",
                return_value="0::/system.slice/slurmstepd.scope/job_123/step_batch\n",
            ),
            patch.object(launch.socket, "gethostname", return_value="ice-node.example"),
            patch.object(runtime, "course_allocation", side_effect=self.preparation_usage),
            patch.object(provision, "run_prepared", return_value=Path("/inert/attempt")) as installer,
            patch.dict(os.environ, environment, clear=True),
        ):
            result = launch.run_job(payload)
        self.assertEqual(result, Path("/inert/attempt"))
        installer.assert_called_once()

        for field in ("pidinfo", "cgroup", "job", "quota"):
            outputs = iter(
                (
                    runtime.CommandResult("ok", 0, job_text.encode(), True, True, 10),
                    runtime.CommandResult(
                        "ok",
                        0,
                        (
                            pidinfo if field != "pidinfo" else pidinfo.replace("123.batch", "124.batch")
                        ).encode(),
                        True,
                        True,
                        11,
                    ),
                    runtime.CommandResult(
                        "ok",
                        0,
                        (quota if field != "quota" else quota.replace("7479056", "31457280")).encode(),
                        True,
                        True,
                        12,
                    ),
                )
            )
            cgroup = (
                "0::/system.slice/slurmstepd.scope/job_124/step_batch\n"
                if field == "cgroup"
                else "0::/system.slice/slurmstepd.scope/job_123/step_batch\n"
            )
            if field == "job":
                wrong = job_text.replace("Requeue=0", "Requeue=1")
                outputs = iter(
                    (
                        runtime.CommandResult("ok", 0, wrong.encode(), True, True, 10),
                        runtime.CommandResult("ok", 0, pidinfo.encode(), True, True, 11),
                        runtime.CommandResult("ok", 0, quota.encode(), True, True, 12),
                    )
                )
            with (
                patch.object(provision, "_target"),
                patch.object(launch, "read_job_authority", return_value=self.candidate(self.intent)),
                patch.object(provision, "_verify_inputs"),
                patch.object(
                    provision, "_command", side_effect=lambda *args, results=outputs, **kwargs: next(results)
                ),
                patch.object(launch.Path, "read_text", return_value=cgroup),
                patch.object(
                    home_quota,
                    "observe",
                    return_value=quota if field != "quota" else quota.replace("7479056", "31457280"),
                ),
                patch.object(launch.socket, "gethostname", return_value="ice-node.example"),
                patch.object(
                    runtime,
                    "course_allocation",
                    side_effect=self.preparation_usage,
                ),
                patch.object(provision, "run_prepared") as installer,
                patch.dict(os.environ, environment, clear=True),
                self.assertRaises(ValueError),
            ):
                launch.run_job(payload)
            installer.assert_not_called()

    def test_batch_entry_stops_on_supervision_failure_before_installer(self):
        payload = base64.urlsafe_b64encode(launch.canonical(self.intent)).decode("ascii")
        with (
            patch.object(provision, "_target"),
            patch.object(launch, "read_job_authority", return_value=self.candidate(self.intent)),
            patch.object(provision, "_verify_inputs"),
            patch.object(
                provision, "_command", side_effect=ValueError("supervisor cleanup incomplete")
            ) as command,
            patch.object(provision, "run_prepared") as installer,
            patch.dict(
                os.environ,
                {
                    "SLURM_JOB_ID": "123",
                    "SLURM_JOB_NAME": self.intent["job_name"],
                    "SLURM_CLUSTER_NAME": "ice-slurm",
                },
                clear=True,
            ),
            self.assertRaisesRegex(ValueError, "supervisor cleanup incomplete"),
        ):
            launch.run_job(payload)
        command.assert_called_once()
        installer.assert_not_called()

    @staticmethod
    def preparation_usage(path, **kwargs):
        return (
            runtime.AllocationSnapshot(100, 10, 4096, False)
            if path == provision.COURSE
            else runtime.AllocationSnapshot(30, 3, 4096, False)
        )

    def test_membership_job_restarts_quota_and_allocation_fail_closed_before_installer(self):
        observation = patch.object(runtime, "course_allocation", side_effect=self.preparation_usage)
        observation.start()
        self.addCleanup(observation.stop)
        job_text = (
            f"JobId=123 JobName={self.intent['job_name']} UserId=fbrunner3(3030262) "
            "JobState=RUNNING Partition=coc-cpu Account=coc QOS=coc-ice NumNodes=1 NumCPUs=2 "
            "Requeue=0 Restarts=0 NodeList=ice-node TimeLimit=00:30:00 RunTime=00:01:00 "
            "MinMemoryNode=8G AllocTRES=cpu=2,mem=8G,node=1,billing=2"
        )
        pidinfo = (
            "Slurm JobId=123.batch ends at Sat Nov 7 22:00:00 2026\nJob remaining time is 1500 seconds\n"
        )
        cgroup = "0::/system.slice/slurmstepd.scope/job_123/step_batch\n"
        quota = native_quota_text()
        allocation = runtime.AllocationSnapshot(100, 10, 4096, False)
        receipt = self.candidate(self.intent)
        environ = {
            "SLURM_JOB_ID": "123",
            "SLURM_JOB_NAME": self.intent["job_name"],
            "SLURM_CLUSTER_NAME": "ice-slurm",
        }
        admission = launch.verify_cpu_job(
            self.intent,
            receipt,
            job_text=job_text,
            pidinfo_text=pidinfo,
            cgroup_text=cgroup,
            node="ice-node.example",
            quota_text=quota,
            allocation=allocation,
            environ=environ,
        )
        self.assertEqual(admission.remaining_seconds, 1500)
        for changes in (
            {"pidinfo_text": pidinfo.replace("123.batch", "124.batch")},
            {"cgroup_text": cgroup.replace("job_123", "job_124")},
            {"job_text": job_text.replace("Restarts=0", "Restarts=1")},
            {"allocation": runtime.AllocationSnapshot(100, 10, 65536, False)},
            {"quota_text": quota.replace("7479056", "31457280")},
        ):
            args = {
                "job_text": job_text,
                "pidinfo_text": pidinfo,
                "cgroup_text": cgroup,
                "node": "ice-node.example",
                "quota_text": quota,
                "allocation": allocation,
                "environ": environ,
            } | changes
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                launch.verify_cpu_job(self.intent, receipt, **args)

        with patch.object(launch.provision, "run_prepared") as install_call:
            with self.assertRaises(ValueError):
                launch.run_prepared(
                    self.bundle.bundle,
                    self.intent,
                    receipt,
                    manifest_sha256=self.bundle.manifest_sha256,
                    job_text=job_text,
                    pidinfo_text=pidinfo,
                    cgroup_text=cgroup.replace("job_123", "job_124"),
                    node="ice-node.example",
                    quota_text=quota,
                    allocation=allocation,
                    environ=environ,
                )
            install_call.assert_not_called()

    def test_binding_refuses_changed_evidence_extra_content_and_file_directory_swap(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            fixture = PreparedExportTests()
            source = fixture.source(root)
            arguments = fixture.arguments(root)
            for change in ("evidence", "extra", "directory", "manifest", "file"):
                result = export.export_prepared(source, root / change, **arguments)
                checkout = result.bundle / "course/checkouts/pilot"
                if change == "evidence":
                    path = result.bundle / "allocation-evidence"
                    path.chmod(0o600)
                    path.write_text("changed")
                elif change == "extra":
                    (checkout / "unexplained").mkdir()
                elif change == "directory":
                    path = checkout / "requirements/dev.txt"
                    path.unlink()
                    path.mkdir(mode=0o700)
                else:
                    path = (
                        result.bundle / "manifest.json"
                        if change == "manifest"
                        else checkout / "requirements/dev.txt"
                    )
                    path.chmod(0o600)
                    path.write_text("changed")
                with self.subTest(change=change), self.assertRaises(ValueError):
                    export.load_binding(result.bundle, manifest_sha256=result.manifest_sha256)


class InstallationLayoutTests(unittest.TestCase):
    def fixture(self, extra=None, *, name="fixture", bad_record=False):
        info = f"{name}-1.0.dist-info"
        members = {
            f"{name}/data.txt": b"inert",
            f"{info}/WHEEL": b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\n",
            f"{info}/entry_points.txt": f"[console_scripts]\n{name}-tool = {name}.main:main\n".encode(),
        }
        members.update(extra or {})
        record = io.StringIO()
        writer = csv.writer(record)
        for item in [*members, f"{info}/RECORD"]:
            writer.writerow([item, "", ""])
        if bad_record:
            writer.writerow(["../../escape", "", ""])
        members[f"{info}/RECORD"] = record.getvalue().encode()
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            for path, data in members.items():
                archive.writestr(path, data)
        raw = output.getvalue()
        footer = raw[-22:]
        fields = struct.unpack("<4s4H2LH", footer)
        central = raw[fields[6] : fields[6] + fields[5]]
        filename = f"{name}-1.0-py3-none-any.whl"
        wheel = wheels.Wheel(
            name,
            "1.0",
            filename,
            "https://files.pythonhosted.org/packages/aa/bb/" + "c" * 60 + "/" + filename,
            hashlib.sha256(raw).hexdigest(),
            len(raw),
            len(members),
            sum(map(len, members.values())),
            max(map(len, members.values())),
            fields[6],
            fields[5],
            hashlib.sha256(central).hexdigest(),
            hashlib.sha256(footer).hexdigest(),
        )
        return raw, wheel

    def target(self, root):
        target = root / "venv"
        (target / "lib/python3.11/site-packages").mkdir(parents=True)
        (target / "bin").mkdir()
        (target / "bin/python3.11").write_bytes(b"inert interpreter")
        return target

    def estimate(self, root, target, fixtures, unit=4096):
        staged = []
        for raw, wheel in fixtures:
            path = root / wheel.filename
            path.write_bytes(raw)
            staged.append((path, wheel))
        return layout.estimate_installation(
            staged, target, allocation_unit=unit, deadline=time.monotonic() + 5
        )

    def test_layout_admits_wheel_schemes_and_nested_metadata_with_conservative_rounding(self):
        fixture = self.fixture(
            {
                "fixture-1.0.data/data/share/f.txt": b"inert",
                "fixture-1.0.data/headers/header.h": b"inert",
                "fixture-1.0.data/scripts/extra-tool": b"#!/usr/bin/python\n",
                "fixture/_vendor/inner.dist-info/METADATA": b"Name: inner\n",
            }
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            target = self.target(root)
            small = self.estimate(root, target, [fixture])
            large = self.estimate(root, target, [fixture], 65536)
            self.assertGreater(large.additional_bytes, small.additional_bytes)
            self.assertEqual(small.wheel_count, 1)
            self.assertGreater(small.additional_entries, small.member_count)
            self.assertFalse((target / "share").exists())

    def test_layout_refuses_clobber_collisions_bad_record_and_nonempty_target(self):
        cases = [
            self.fixture({"fixture-1.0.data/data/bin/python3.11": b"bad"}),
            self.fixture({"fixture-1.0.data/unknown/file": b"bad"}),
            self.fixture(bad_record=True),
        ]
        for fixture in cases:
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                target = self.target(root)
                with self.assertRaises(ValueError):
                    self.estimate(root, target, [fixture])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            target = self.target(root)
            fixtures = [
                self.fixture({"shared/data": b"a"}),
                self.fixture({"shared/data": b"b"}, name="other"),
            ]
            with self.assertRaises(ValueError):
                self.estimate(root, target, fixtures)
            (target / "lib/python3.11/site-packages/extra").write_bytes(b"existing")
            with self.assertRaises(ValueError):
                self.estimate(root, target, [self.fixture()])


class TargetedFollowupTests(unittest.TestCase):
    def test_retained_followup_preserves_original_bytes_sources_and_unknown_gates(self):
        import scripts.slurm as package

        archive = Path(__file__).resolve().parents[2] / "records/compute/2026-11-08-admission-followup"
        report = json.loads((archive / "report.json").read_bytes())
        observation = json.loads((archive / "observation.json").read_bytes())
        provenance = observation["provenance"]
        self.assertEqual(
            hashlib.sha256((archive / "report.json").read_bytes()).hexdigest(), provenance["report_sha256"]
        )
        self.assertEqual(len((archive / "report.json").read_bytes()), provenance["report_bytes"])
        checksums = {}
        for line in (archive / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split("  ")
            checksums[name] = digest
            self.assertEqual(hashlib.sha256((archive / name).read_bytes()).hexdigest(), digest)
        self.assertEqual(set(checksums), {p.name for p in archive.iterdir()} - {"SHA256SUMS"})
        for name, digest in report["helper_sha256"].items():
            snapshot = (archive / (name + ".txt")).read_bytes()
            self.assertEqual(hashlib.sha256(snapshot).hexdigest(), digest)
            self.assertEqual(provenance["helper_snapshots"][name]["sha256"], digest)
            self.assertEqual(provenance["helper_snapshots"][name]["bytes"], len(snapshot))
        for field, name in (
            ("payload_sha256", "pace_followup.py"),
            ("validator_sha256", "pace_followup_validation.py"),
            ("transport_sha256", "pace_preflight.py"),
        ):
            self.assertEqual(report[field], report["helper_sha256"][name])
        # Exact reviewed engineering helpers only. Their collection entry points
        # are not invoked, and no generated research Python is imported.
        producer = ModuleType("original_followup")
        exec(
            compile((archive / "pace_followup.py.txt").read_bytes(), "archived-followup", "exec"),
            producer.__dict__,
        )
        validator = ModuleType("original_followup_validation")
        with patch.object(package, "pace_followup", producer):
            exec(
                compile(
                    (archive / "pace_followup_validation.py.txt").read_bytes(),
                    "archived-followup-validation",
                    "exec",
                ),
                validator.__dict__,
            )
        validator.validate_metadata(report["metadata"])
        metadata = report["metadata"]
        self.assertEqual(
            {name: metadata[name]["status"] for name in ("quota", "parent_mount", "cgroup_config")},
            observation["observations"]["statuses"],
        )
        self.assertEqual(metadata["parent_mount"]["mount"]["filesystem_type"], "lustre")
        self.assertEqual(
            metadata["cgroup_config"]["fields"], observation["observations"]["cgroup_config_fields"]
        )
        self.assertTrue(
            all(metadata[key] is False and observation["gates"][key] is False for key in producer.FLAGS)
        )

    def quota_row(self, content="", status="unavailable", code=None):
        return {
            "argv": followup.QUOTA,
            "timeout_seconds": 45,
            "started_utc": "2026-11-08T06:00:00+00:00",
            "finished_utc": "2026-11-08T06:00:01+00:00",
            "status": status,
            "exit": code,
            "stdout": content,
            "stdout_sha256": followup.digest(content.encode()),
            "observed_bytes": len(content.encode()),
            "observed_sha256": followup.digest(content.encode()),
        }

    def metadata(self):
        with patch.object(followup, "open_parent", side_effect=FileNotFoundError(2, "private message")):
            mount = followup.mount_observation()
        with patch.object(followup.os, "open", side_effect=PermissionError(13, "private message")):
            cgroup = followup.cgroup_observation()
        return {
            "schema_version": 3,
            "mode": followup.MODE,
            "observed_utc": "2026-11-08T06:00:00+00:00",
            "identity": {"hostname": "login-fixture", "uid": followup.EXPECTED_UID, "principal": "fbrunner3"},
            "quota": self.quota_row(),
            "parent_mount": mount,
            "cgroup_config": cgroup,
            **dict.fromkeys(followup.FLAGS, False),
        }

    def test_failures_are_valid_evidence_without_exception_text_or_authority(self):
        data = self.metadata()
        followup_validation.validate_metadata(data)
        self.assertEqual(data["parent_mount"]["failure"]["errno"], 2)
        self.assertEqual(data["cgroup_config"]["failure"]["errno"], 13)
        self.assertNotIn("private message", json.dumps(data))
        self.assertTrue(all(data[key] is False for key in followup.FLAGS))

    def test_quota_exact_command_status_counts_hash_and_sgr(self):
        row = self.quota_row("\x1b[31mquota warning\x1b[0m\n", "timeout", 0)
        followup_validation.validate_quota(row)
        for key, value in (
            ("argv", ["/bin/sh"]),
            ("timeout_seconds", 12),
            ("observed_bytes", 0),
            ("observed_sha256", "0" * 64),
            ("status", "unavailable"),
            ("status", "invalid"),
            ("status", "output_limit"),
        ):
            changed = {**row, key: value}
            with self.subTest(key=key, value=value), self.assertRaises(followup_validation.CollectionError):
                followup_validation.validate_quota(changed)
        for content in ("\x1b[2J", "\x1b]bad\x07", "\x00", "\x7f"):
            with self.subTest(content=content), self.assertRaises(followup_validation.CollectionError):
                followup_validation.validate_quota(self.quota_row(content, "ok", 0))
        with (
            patch.object(followup, "trusted_executable", return_value=False),
            patch.object(followup.subprocess, "Popen") as start,
        ):
            followup_validation.validate_quota(followup.quota())
            start.assert_not_called()

    @unittest.skipUnless(sys.platform == "linux" and hasattr(os, "waitid"), "Linux waitid required")
    def test_actual_quota_child_success_timeout_and_output_limit(self):
        cases = (
            ("print('inert quota')", "ok", 1, followup.OUTPUT_LIMIT),
            ("import time;time.sleep(10)", "timeout", 0.05, followup.OUTPUT_LIMIT),
            ("import os;os.write(1,b'x'*65536)", "output_limit", 1, 128),
            ("import os;os.write(1,b'\\xff')", "invalid", 1, followup.OUTPUT_LIMIT),
        )
        for source, expected, seconds, limit in cases:
            with (
                self.subTest(expected=expected),
                patch.object(followup, "QUOTA", [sys.executable, "-I", "-S", "-B", "-c", source]),
                patch.object(followup, "trusted_executable", return_value=True),
                patch.object(followup, "QUOTA_SECONDS", seconds),
                patch.object(followup, "OUTPUT_LIMIT", limit),
            ):
                result = followup.quota()
                self.assertEqual(result["status"], expected)
                self.assertLessEqual(result["observed_bytes"], limit)
                result["timeout_seconds"] = 45
                followup_validation.validate_quota(result)

    def test_standalone_python37_syntax_and_older_runtime_helpers(self):
        source = Path(followup.__file__).read_text()
        ast.parse(source, feature_version=(3, 7))
        self.assertNotIn("datetime.UTC", source)
        self.assertNotIn("strict=True", source.replace("resolve(strict=True)", ""))
        if Path("/usr/bin/python3").exists():
            result = subprocess.run(
                [
                    "/usr/bin/python3",
                    "-I",
                    "-S",
                    "-B",
                    "-c",
                    "import runpy; m=runpy.run_path(" + repr(str(Path(followup.__file__).resolve())) + "); "
                    "assert m['timestamp']().endswith('+00:00'); "
                    "assert m['mount_id']('mnt_id:\\t7\\n') == '7'",
                ],
                capture_output=True,
                timeout=5,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_hard_deadline_interrupts_observations_and_frame_emission(self):
        for stage in ("quota", "mount_observation", "cgroup_observation"):
            with (
                self.subTest(stage=stage),
                patch.object(followup.signal, "signal"),
                patch.object(followup.signal, "alarm"),
                patch.object(followup, "quota", return_value={}) as quota_call,
                patch.object(followup, "mount_observation", return_value={}) as mount_call,
                patch.object(followup, "cgroup_observation", return_value={}) as cgroup_call,
            ):
                calls = {
                    "quota": quota_call,
                    "mount_observation": mount_call,
                    "cgroup_observation": cgroup_call,
                }
                calls[stage].side_effect = followup.DeadlineExpired()
                captured = io.StringIO()
                with (
                    redirect_stdout(captured),
                    patch.object(followup.os, "_exit", side_effect=SystemExit(70)),
                    self.assertRaises(SystemExit),
                ):
                    followup.main()
                self.assertNotIn(followup.END, captured.getvalue())
                if stage == "quota":
                    mount_call.assert_not_called()
                if stage != "cgroup_observation":
                    cgroup_call.assert_not_called()
        with (
            patch.object(followup, "collect", return_value={}),
            patch.object(followup.signal, "signal"),
            patch.object(followup.signal, "alarm") as alarm,
        ):

            def blocked_print(*args, **kwargs):
                self.assertEqual(alarm.call_args.args, (followup.HARD_SECONDS,))
                raise followup.DeadlineExpired()

            with (
                patch("builtins.print", side_effect=blocked_print),
                patch.object(followup.os, "_exit", side_effect=SystemExit(70)),
                self.assertRaises(SystemExit),
            ):
                followup.main()
            self.assertEqual(alarm.call_args.args, (0,))

    def mount_fixture(self, root, raw, *, fdinfo=b"mnt_id:\t7\n"):
        info = os.stat(root)
        selected = f"7 1 {os.major(info.st_dev)}:{os.minor(info.st_dev)} / /fixture rw - tmpfs tmpfs rw\n"

        def opened(path, mode):
            return io.BytesIO(
                fdinfo if str(path).startswith("/proc/self/fdinfo/") else raw or selected.encode()
            )

        with (
            patch.object(followup, "PARENT", root),
            patch.object(followup, "EXPECTED_UID", os.getuid()),
            patch("builtins.open", side_effect=opened),
        ):
            result = followup.mount_observation()
            # The mocked proc record represents Linux dev_t, even on a Mac host.
            if sys.platform != "linux":
                major, minor = os.major(info.st_dev), os.minor(info.st_dev)
                device = (
                    (major & 0xFFF) << 8 | (major & ~0xFFF) << 32 | (minor & 0xFF) | (minor & ~0xFF) << 12
                )
                for key in ("identity_before", "identity_after"):
                    if result[key] is not None:
                        result[key]["device"] = device
            followup_validation.validate_mount(result)
        return result

    def test_actual_alarm_stops_before_later_observations(self):
        previous = signal.getsignal(signal.SIGALRM)
        captured = io.StringIO()
        try:
            with (
                patch.object(followup, "HARD_SECONDS", 1),
                patch.object(followup, "quota", side_effect=lambda: time.sleep(5)),
                patch.object(followup, "mount_observation") as later,
                redirect_stdout(captured),
            ):
                started = time.monotonic()
                with (
                    patch.object(followup.os, "_exit", side_effect=SystemExit(70)),
                    self.assertRaises(SystemExit),
                ):
                    followup.main()
                self.assertLess(time.monotonic() - started, 3)
                later.assert_not_called()
                self.assertNotIn(followup.END, captured.getvalue())
        finally:
            signal.signal(signal.SIGALRM, previous)

    def test_actual_saturated_stdout_exits_without_shutdown_flush(self):
        read_fd, write_fd = os.pipe()
        process = None
        try:
            os.set_blocking(write_fd, False)
            while True:
                try:
                    os.write(write_fd, b"x" * 4096)
                except BlockingIOError:
                    break
            os.set_blocking(write_fd, True)
            for collector, expected in (("lambda:{}", 70), ("lambda:int('invalid')", 71)):
                source = (
                    "import runpy; m=runpy.run_path(" + repr(str(Path(followup.__file__).resolve())) + "); "
                    "g=m['main'].__globals__; g['HARD_SECONDS']=1; g['collect']="
                    + collector
                    + "; m['main']()"
                )
                started = time.monotonic()
                process = subprocess.Popen(
                    [sys.executable, "-I", "-S", "-B", "-c", source],
                    stdin=subprocess.DEVNULL,
                    stdout=write_fd,
                    stderr=write_fd,
                )
                self.assertEqual(process.wait(timeout=3), expected)
                self.assertLess(time.monotonic() - started, 3)
            os.set_blocking(read_fd, False)
            self.assertNotIn(followup.END.encode(), os.read(read_fd, 1048576))
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=2)
            os.close(read_fd)
            os.close(write_fd)

    def test_mount_stream_count_line_byte_bounds_and_invalid_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            result = self.mount_fixture(root, b"")
            self.assertEqual(result["status"], "ok")
            for raw, expected in (
                (b"broken\n", "invalid"),
                (result["selected_line"].encode() * 2, "invalid"),
            ):
                self.assertEqual(self.mount_fixture(root, raw)["status"], expected)
            self.assertEqual(
                self.mount_fixture(root, b"", fdinfo=b"mnt_id: 7\nmnt_id: 7\n")["status"], "invalid"
            )
            with patch.object(followup, "MOUNT_LINES", 2):
                limited = self.mount_fixture(root, result["selected_line"].encode() * 3)
                self.assertEqual((limited["status"], limited["observed_lines"]), ("output_limit", 2))
            with patch.object(followup, "MOUNT_LIMIT", 8):
                limited = self.mount_fixture(root, b"x" * 9)
                self.assertEqual((limited["status"], limited["observed_bytes"]), ("output_limit", 8))
            with patch.object(followup, "LINE_LIMIT", 8):
                self.assertEqual(self.mount_fixture(root, b"x" * 9)["status"], "output_limit")
            with patch.object(followup, "PARENT", root), patch.object(followup, "EXPECTED_UID", os.getuid()):
                for changes in (
                    {"observed_bytes": 0, "observed_lines": 0, "observed_sha256": followup.digest(b"")},
                    {"mount_id": "8"},
                    {"identity_after": None},
                    {"selected_line": "broken\n"},
                ):
                    with (
                        self.subTest(changes=changes),
                        self.assertRaises(followup_validation.CollectionError),
                    ):
                        followup_validation.validate_mount({**result, **changes})

    @unittest.skipUnless(sys.platform == "linux", "Linux proc mount identity required")
    def test_actual_linux_mount_identity_and_symlink_parent_refusal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            with patch.object(followup, "PARENT", root), patch.object(followup, "EXPECTED_UID", os.getuid()):
                result = followup.mount_observation()
                self.assertEqual(result["status"], "ok", result["failure"])
                followup_validation.validate_mount(result)
                self.assertEqual(result["mount"]["major_minor"], followup.linux_device(os.stat(root).st_dev))
            link = root / "link"
            link.symlink_to(root, target_is_directory=True)
            with patch.object(followup, "PARENT", link):
                result = followup.mount_observation()
                self.assertEqual(result["status"], "error")
                followup_validation.validate_mount(result)

    def test_observed_link_targets_preserve_semantics_or_refuse(self):
        self.assertEqual(
            followup.link_destination(Path("/etc/slurm"), "actual.conf"), Path("/etc/slurm/actual.conf")
        )
        self.assertEqual(
            followup.link_destination(Path("/etc/slurm"), "/run/slurm/conf"), Path("/run/slurm/conf")
        )
        for target in ("inside/../conf", "../conf", "./conf", "", "bad\x00", "a" * 1025):
            with self.subTest(target=target), self.assertRaises(ValueError):
                followup.link_destination(Path("/etc/slurm"), target)

    @unittest.skipUnless(sys.platform == "linux" and os.getuid() == 0, "Trusted Linux root fixture required")
    def test_actual_trusted_cgroup_link_chain_projection_and_diagnostics(self):
        # Container /tmp is a private root-owned mode-0755 tmpfs; no host mounts.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            config, target = root / "cgroup.conf", root / "actual.conf"
            raw = b"CgroupPlugin=cgroup/v2\nCgroupJobIdPaths=yes\nSensitiveSetting=not-retained\n"
            target.write_bytes(raw)
            target.chmod(0o600)
            config.symlink_to("actual.conf")

            def observe():
                with patch.object(followup, "CGROUP", config):
                    row = followup.cgroup_observation()
                    followup_validation.validate_cgroup(row)
                    return row

            result = observe()
            self.assertEqual(result["status"], "ok", result["failure"])
            self.assertNotIn("SensitiveSetting", json.dumps(result))
            self.assertEqual(result["observed_sha256"], followup.digest(raw))
            self.assertEqual(result["fields"]["CgroupJobIdPaths"], "yes")
            for target_name in ("missing", "/", "inside/../actual.conf", "cgroup.conf"):
                config.unlink()
                config.symlink_to(target_name)
                failed = observe()
                self.assertNotEqual(failed["status"], "ok")
                self.assertIsNotNone(failed["failure"])
                if target_name == "missing":
                    self.assertEqual(failed["failure"]["metadata"], None)
                    self.assertEqual(failed["failure"]["errno"], 2)
            config.unlink()
            config.symlink_to("actual.conf")
            target.chmod(0o666)
            self.assertEqual(observe()["failure"]["stage"], "trust_component")
            target.chmod(0o600)
            original_stat = followup.os.stat
            counts: dict[str, int] = {}

            def vanished(path, *args, **kwargs):
                counts[path] = counts.get(path, 0) + 1
                if path == "tmp" and counts[path] == 3:
                    raise FileNotFoundError(2, "private witness")
                return original_stat(path, *args, **kwargs)

            with patch.object(followup.os, "stat", side_effect=vanished):
                failed = observe()
            self.assertEqual(failed["failure"]["stage"], "verify_components")
            self.assertEqual(failed["failure"]["component"], "/tmp")
            self.assertEqual(failed["failure"]["metadata"], failed["components"][0]["before"])

    def test_framing_and_corruptions_refuse_without_saving_authentication(self):
        data = self.metadata()
        raw = (
            "credential banner\n" + followup.BEGIN + "\n" + json.dumps(data) + "\n" + followup.END + "\n"
        ).encode()
        capture = local.MetadataCapture(followup.MODE)
        for offset in range(0, len(raw), 17):
            capture.feed(raw[offset : offset + 17])
        self.assertEqual(capture.result(), data)
        self.assertNotIn(b"credential", capture.payload)
        for section, key, value in (
            (None, "launch_authorized", True),
            (None, "schema_version", 2),
            ("identity", "principal", "other"),
            ("quota", "observed_sha256", "bad"),
            ("parent_mount", "path", "/other"),
            ("parent_mount", "extra", None),
            ("cgroup_config", "basis", "other"),
            ("cgroup_config", "fields", {}),
            ("cgroup_config", "status", []),
        ):
            altered = copy.deepcopy(data)
            (altered if section is None else altered[section])[key] = value
            with (
                self.subTest(section=section, key=key),
                self.assertRaises(followup_validation.CollectionError),
            ):
                followup_validation.validate_metadata(altered)
        duplicate = local.MetadataCapture(followup.MODE)
        duplicate.feed(
            (followup.BEGIN + '\n{"schema_version":3,"schema_version":3}\n' + followup.END + "\n").encode()
        )
        with self.assertRaises(local.CollectionError):
            duplicate.result()

    def test_transport_dependency_hashes_and_exclusive_report(self):
        hashes = local.helper_hashes()
        self.assertEqual(
            set(hashes),
            {
                "pace_preflight.py",
                "__init__.py",
                "pace_metadata.py",
                "pace_admission.py",
                "pace_admission_validation.py",
                "pace_followup.py",
                "pace_followup_validation.py",
                "pace_storage.py",
                "pace_storage_validation.py",
            },
        )
        for name, digest in hashes.items():
            self.assertEqual(digest, followup.digest((Path(local.__file__).parent / name).read_bytes()))
        data = self.metadata()
        with tempfile.TemporaryDirectory() as temporary:
            report = Path(temporary).resolve() / "followup.json"
            with (
                patch.object(local.sys.stdin, "isatty", return_value=True),
                patch.object(local.subprocess, "Popen") as process,
                patch.object(local, "read_session", return_value=data),
                patch.object(
                    local.sys,
                    "stdout",
                    new=SimpleNamespace(
                        buffer=io.BytesIO(), write=lambda value: len(value), flush=lambda: None
                    ),
                ),
            ):
                local.collect_report(report, mode=followup.MODE)
                saved = json.loads(report.read_text())
                self.assertEqual(saved["helper_sha256"], hashes)
                self.assertEqual(saved["metadata"], data)
                with self.assertRaises(FileExistsError):
                    local.collect_report(report, mode=followup.MODE)
                self.assertEqual(process.call_count, 1)


class StorageInventoryTests(unittest.TestCase):
    def metadata(self):
        def missing_tool(path):
            return {"path": path, "resolved": None, "identity": None, "trusted": False}

        with (
            patch.object(storage_remote, "open_chain", side_effect=FileNotFoundError(2, "private")),
            patch.object(storage_remote, "trusted_tool", side_effect=missing_tool),
            patch.object(storage_remote.platform, "system", return_value="Linux"),
            patch.object(storage_remote.os, "getuid", return_value=storage_remote.UID),
            patch.object(storage_remote.pwd, "getpwuid", return_value=SimpleNamespace(pw_name="fbrunner3")),
            patch.object(storage_remote.subprocess, "Popen") as start,
        ):
            result = storage_remote.collect()
            start.assert_not_called()
        return result

    def command_row(self, output, status="ok", code=0, argv=None, seconds=10):
        return {
            "argv": [storage_remote.SQUEUE, *storage_remote.JOB_ARGS] if argv is None else argv,
            "timeout_seconds": seconds,
            "status": status,
            "exit": code,
            "stdout": output,
            "stdout_sha256": hashlib.sha256(output.encode()).hexdigest(),
            "retained_bytes": len(output.encode()),
            "started_utc": "2026-11-08T23:59:00+00:00",
            "finished_utc": "2026-11-08T23:59:01+00:00",
        }

    @contextmanager
    def fixture_walk(self, root):
        """Exercise regular-file/directory mechanics on Mac without claiming O_PATH proof."""
        original_open = os.open
        marker = 0x40000000

        def safe_open(path, flags, *args, **kwargs):
            if flags & marker:
                info = os.stat(path, dir_fd=kwargs.get("dir_fd"), follow_symlinks=False)
                if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
                    raise AssertionError("Host fixture cannot simulate O_PATH for links or special files")
                flags &= ~marker
            return original_open(path, flags, *args, **kwargs)

        def chain(path):
            self.assertEqual(path, root)
            fd = original_open(root, os.O_RDONLY | os.O_DIRECTORY)
            return [(fd, "", storage_remote.identity(os.fstat(fd)))]

        with ExitStack() as stack:
            stack.enter_context(patch.object(storage_remote, "ROOT", root))
            stack.enter_context(patch.object(storage_remote, "UID", os.getuid()))
            stack.enter_context(patch.object(storage_remote, "open_chain", side_effect=chain))
            stack.enter_context(patch.object(storage_remote, "mount_id", return_value=11))
            stack.enter_context(patch.object(storage_remote.os, "O_PATH", marker, create=True))
            stack.enter_context(patch.object(storage_remote.os, "open", side_effect=safe_open))
            yield

    def test_unknowns_are_valid_bounded_evidence_without_authority(self):
        metadata = self.metadata()
        storage_validation.validate_metadata(metadata)
        self.assertEqual(metadata["storage"]["status"], "unavailable")
        self.assertIsNone(metadata["storage"]["complete_allocated_bytes"])
        self.assertIsNone(metadata["own_jobs"]["possible_active_consumers"])
        self.assertNotIn("private", json.dumps(metadata))
        self.assertTrue(all(metadata[key] is False for key in storage_remote.FLAGS))

    def test_strict_storage_schema_and_transport_refuse_unbound_interpretations(self):
        data = self.metadata()
        changes = [
            (("schema_version",), True),
            (("launch_authorized",), True),
            (("limits", "entries"), 200001),
            (("identity", "uid"), 12),
            (("storage", "root"), "/storage/other"),
            (("storage", "snapshot_atomic"), True),
            (("storage", "complete_allocated_bytes"), 0),
            (("storage", "status"), "complete"),
            (("storage", "entries_considered"), storage_remote.LIMITS["entries"] + 1),
            (("storage", "issues", "error"), True),
            (("home", "candidate_path"), "/home/unrelated"),
            (("native_quota", "project_quota"), "none"),
            (("native_quota", "all_applicable_limits_known"), True),
            (("native_quota", "root_gid"), 5),
            (("own_jobs", "scope_complete"), True),
            (("own_jobs", "possible_active_consumers"), False),
            (("own_jobs", "command", "argv"), [storage_remote.SQUEUE, "--all"]),
            (("own_jobs", "command", "retained_bytes"), 1),
            (("own_jobs", "command", "stdout_sha256"), "0" * 64),
        ]
        for path, value in changes:
            altered = copy.deepcopy(data)
            node = altered
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(storage_validation.CollectionError):
                storage_validation.validate_metadata(altered)
        capture = local.MetadataCapture(storage_remote.MODE)
        capture.feed(
            (
                "authentication not retained\n"
                + storage_remote.BEGIN
                + "\n"
                + json.dumps(data)
                + "\n"
                + storage_remote.END
                + "\n"
            ).encode()
        )
        self.assertEqual(capture.result(), data)
        duplicate = local.MetadataCapture(storage_remote.MODE)
        duplicate.feed(
            (
                storage_remote.BEGIN
                + '\n{"schema_version":4,"schema_version":4}\n'
                + storage_remote.END
                + "\n"
            ).encode()
        )
        with self.assertRaises(local.CollectionError):
            duplicate.result()

    def test_hardlinks_count_once_globally_and_groups_do_not_claim_reclaimable_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "a").mkdir()
            (root / "b").mkdir()
            original = root / "a/data"
            original.write_bytes(b"inert fixture" * 100)
            os.link(original, root / "b/data")
            (root / "tid-lab/cache").mkdir(parents=True)
            (root / "tid-lab/cache/item").write_bytes(b"x" * 64)
            with self.fixture_walk(root):
                result = storage_remote.storage()
                storage_validation.storage(result)
            groups = {g["name"]: g for g in result["groups"]}
            self.assertEqual(result["status"], "complete")
            self.assertEqual(result["entries_seen"], 8)
            self.assertEqual(result["unique_inodes_seen"], 7)
            self.assertGreater(result["issues"]["shared_inode"], 0)
            expected = sum(
                p.lstat().st_blocks * 512
                for p in (
                    root,
                    root / "a",
                    root / "b",
                    original,
                    root / "tid-lab",
                    root / "tid-lab/cache",
                    root / "tid-lab/cache/item",
                )
            )
            self.assertEqual(result["observed_allocated_bytes"], expected)
            self.assertFalse(result["group_totals_additive"])
            self.assertEqual([g["name"] for g in result["tid_lab_groups"]], ["cache"])
            self.assertEqual(
                groups["a"]["observed_logical_bytes"], (root / "a").stat().st_size + original.stat().st_size
            )
            self.assertNotIn("item", json.dumps(result))

    def test_real_pre_epoch_mtime_is_valid_metadata_but_unsigned_fields_remain_strict(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            item = root / "old-metadata"
            item.write_bytes(b"inert")
            os.utime(item, ns=(-1_000_000_000, -1_000_000_000))
            self.assertEqual(item.stat().st_mtime_ns, -1_000_000_000)
            with self.fixture_walk(root):
                result = storage_remote.storage()
                storage_validation.storage(result)
            self.assertEqual(result["status"], "complete")
            observed = result["groups"][0]["identity"]
            self.assertEqual(observed["mtime_ns"], -1_000_000_000)
            # Native time_t seconds can exceed the signed64 nanosecond range.
            storage_validation.identity({**observed, "mtime_ns": 2**64})
            actual_identity = storage_remote.identity

            def unsupported_child(info):
                if info.st_ino == item.stat().st_ino:
                    raise ValueError("Unsupported metadata timestamp")
                return actual_identity(info)

            with (
                self.fixture_walk(root),
                patch.object(storage_remote, "identity", side_effect=unsupported_child),
            ):
                incomplete = storage_remote.storage()
                storage_validation.storage(incomplete)
            self.assertEqual(incomplete["status"], "partial")
            self.assertGreater(incomplete["issues"]["error"], 0)
            self.assertIsNone(incomplete["complete_allocated_bytes"])
            unsupported: Any = SimpleNamespace(st_mtime_ns=storage_remote.TIMESTAMP_LIMIT, st_ctime_ns=0)
            with self.assertRaisesRegex(ValueError, "timestamp"):
                storage_remote.identity(unsupported)
            for key, value in (
                ("mtime_ns", -storage_remote.TIMESTAMP_LIMIT - 1),
                ("ctime_ns", storage_remote.TIMESTAMP_LIMIT),
                ("mtime_ns", True),
                ("size", -1),
                ("blocks", -1),
                ("uid", -1),
            ):
                with (
                    self.subTest(key=key, value=value),
                    self.assertRaises(storage_validation.CollectionError),
                ):
                    storage_validation.identity({**observed, key: value})

    def test_hardlinks_between_tid_second_level_groups_are_explicitly_shared(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "tid-lab/a").mkdir(parents=True)
            (root / "tid-lab/b").mkdir()
            original = root / "tid-lab/a/data"
            original.write_bytes(b"inert")
            os.link(original, root / "tid-lab/b/data")
            with self.fixture_walk(root):
                result = storage_remote.storage()
                storage_validation.storage(result)
            self.assertEqual(result["status"], "complete")
            self.assertEqual(len(result["tid_lab_groups"]), 2)
            self.assertGreater(result["issues"]["shared_inode"], 0)
            self.assertTrue(all(g["issues"]["shared_inode"] > 0 for g in result["tid_lab_groups"]))
            self.assertFalse(result["group_totals_additive"])

    def test_changed_hardlink_identity_invalidates_all_scopes_and_keeps_first_observed_sizes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            original = root / "data"
            original.write_bytes(b"inert")
            info = storage_remote.identity(original.stat())
            info["nlink"] = 2
            with patch.object(storage_remote, "mount_id", return_value=11):
                inventory = storage_remote.Inventory(-1, storage_remote.identity(root.stat()))
            first = inventory.group("a", info, False, [inventory.total])
            second = inventory.group("b", info, False, [inventory.total])
            inventory.account(info, [inventory.total, first])
            grown = {**info, "size": info["size"] + 100, "blocks": info["blocks"] + 8}
            inventory.account(grown, [inventory.total, second])
            inventory.finish()
            for scope in (inventory.total, first, second):
                self.assertGreater(scope["issues"]["race"], 0)
                self.assertIsNone(scope["complete_allocated_bytes"])
                self.assertEqual(scope["observed_allocated_bytes"], info["blocks"] * 512)
                self.assertEqual(scope["observed_logical_bytes"], info["size"])
                storage_validation.counters(scope)

    def test_entry_depth_time_and_group_caps_leave_complete_totals_unknown(self):
        for cap in ("entries", "depth", "groups", "traversal_seconds"):
            with self.subTest(cap=cap), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                (root / "a/nested").mkdir(parents=True)
                (root / "b").write_bytes(b"inert")
                with (
                    self.fixture_walk(root),
                    patch.dict(storage_remote.LIMITS, {cap: 0 if cap == "traversal_seconds" else 1}),
                ):
                    result = storage_remote.storage()
                    storage_validation.storage(result)
                self.assertEqual(result["status"], "partial")
                self.assertIsNone(result["complete_allocated_bytes"])
                expected = {
                    "entries": "entry_limit",
                    "depth": "depth_limit",
                    "groups": "group_limit",
                    "traversal_seconds": "time_limit",
                }[cap]
                self.assertGreater(result["issues"][expected], 0)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "only").write_bytes(b"inert")
            with self.fixture_walk(root), patch.dict(storage_remote.LIMITS, {"entries": 1}):
                result = storage_remote.storage()
                storage_validation.storage(result)
            self.assertEqual((result["entries_considered"], result["entries_seen"]), (1, 2))
            self.assertEqual(result["status"], "partial")
            self.assertGreater(result["issues"]["entry_limit"], 0)

    def test_invalid_names_consume_entry_budget_and_do_not_leak_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            for name in ("bad\nname", "bad\tname", "plain"):
                (root / name).write_bytes(b"inert")
            with self.fixture_walk(root), patch.dict(storage_remote.LIMITS, {"entries": 2}):
                result = storage_remote.storage()
            self.assertEqual(result["entries_considered"], 2)
            self.assertIsNone(result["complete_logical_bytes"])
            self.assertNotIn("bad", json.dumps(result))

    def test_mount_mismatch_foreign_ownership_and_identity_race_refuse_descent(self):
        for fault in ("mount", "foreign_owner", "race"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                child = root / "group"
                child.mkdir()
                (child / "private-deeper-name").write_bytes(b"inert")
                inode = child.stat().st_ino
                old_identity = storage_remote.identity

                def changed_identity(info, old_identity=old_identity, fault=fault, inode=inode):
                    result = old_identity(info)
                    if fault == "foreign_owner" and result["inode"] == inode:
                        result["uid"] = 424242
                    return result

                with (
                    self.fixture_walk(root),
                    patch.object(storage_remote, "identity", side_effect=changed_identity),
                ):
                    with ExitStack() as changes:
                        if fault == "mount":
                            changes.enter_context(
                                patch.object(storage_remote, "mount_id", side_effect=[11, 12])
                            )
                        if fault == "race":
                            changes.enter_context(
                                patch.object(storage_remote, "chain_unchanged", return_value=False)
                            )
                        result = storage_remote.storage()
                        storage_validation.storage(result)
                self.assertGreater(result["issues"][fault], 0)
                self.assertIsNone(result["complete_allocated_bytes"])
                self.assertNotIn("private-deeper-name", json.dumps(result))

    @unittest.skipUnless(
        sys.platform == "linux" and hasattr(os, "O_PATH"), "Actual Linux O_PATH/proc required"
    )
    def test_linux_metadata_descriptors_never_follow_symlinks_or_open_fifo_for_io(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "outside").symlink_to("/does-not-exist/secret")
            os.mkfifo(root / "fifo")
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with patch.object(storage_remote, "UID", os.getuid()):
                    inventory = storage_remote.Inventory(fd, storage_remote.identity(os.fstat(fd)))
                    inventory.account(storage_remote.identity(os.fstat(fd)), [inventory.total])
                    inventory.walk(fd, 0, [inventory.total])
                    inventory.finish()
                self.assertEqual(inventory.total["issues"]["symlink"], 1)
                self.assertEqual(inventory.total["issues"]["special"], 1)
                self.assertIsNone(inventory.total["complete_allocated_bytes"])
            finally:
                os.close(fd)

    def test_own_jobs_filter_and_activity_are_exact_and_fail_closed(self):
        for output, expected in (
            ("123|3030262|RUNNING\n", True),
            ("123|3030262|COMPLETED\n", False),
            ("", False),
            ("123|999|RUNNING\n", None),
            ("unexpected federation banner\n", None),
        ):
            with (
                self.subTest(output=output),
                patch.object(storage_remote, "command", return_value=self.command_row(output)),
            ):
                result = storage_remote.own_jobs()
            storage_validation.jobs(result)
            self.assertIs(result["possible_active_consumers"], expected)
            self.assertFalse(result["scope_complete"])
            if expected is None:
                self.assertEqual(result["command"]["stdout"], "")
                self.assertEqual(result["rows"], [])
        with patch.object(
            storage_remote, "command", return_value=self.command_row("123|3030262|RUNNING\n", "timeout", -9)
        ):
            result = storage_remote.own_jobs()
        storage_validation.jobs(result)
        self.assertIsNone(result["possible_active_consumers"])
        self.assertEqual(result["command"]["stdout"], "")

    def test_home_refuses_symlink_ancestor_without_listing_and_flags_candidate_link(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "link").symlink_to(root)
            with (
                patch.object(storage_remote, "UID", os.getuid()),
                patch.object(storage_remote.os, "scandir") as scan,
            ):
                with self.assertRaises((OSError, ValueError)):
                    storage_remote.open_chain(root / "link")
                scan.assert_not_called()
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                chain = [(fd, "", storage_remote.identity(os.fstat(fd)))]
                with (
                    patch.object(storage_remote, "open_chain", return_value=chain),
                    patch.object(storage_remote, "HOME_CANDIDATE", root / "link"),
                    patch.object(storage_remote, "close_chain"),
                ):
                    result = storage_remote.home_metadata()
                self.assertTrue(result["candidate_exists"])
                self.assertTrue(stat.S_ISLNK(result["candidate"]["mode"]))
            finally:
                os.close(fd)

    def test_storage_hard_deadline_covers_frame_emission_and_avoids_shutdown_flush(self):
        read_fd, write_fd = os.pipe()
        process = None
        try:
            os.set_blocking(write_fd, False)
            while True:
                try:
                    os.write(write_fd, b"x" * 4096)
                except BlockingIOError:
                    break
            os.set_blocking(write_fd, True)
            for collector, expected in (("lambda:{}", 70), ("lambda:int('invalid')", 71)):
                source = (
                    "import runpy; m=runpy.run_path("
                    + repr(str(Path(storage_remote.__file__).resolve()))
                    + "); g=m['main'].__globals__; g['LIMITS']['hard_seconds']=1; g['collect']="
                    + collector
                    + "; m['main']()"
                )
                started = time.monotonic()
                process = subprocess.Popen(
                    [sys.executable, "-I", "-S", "-B", "-c", source],
                    stdin=subprocess.DEVNULL,
                    stdout=write_fd,
                    stderr=write_fd,
                )
                self.assertEqual(process.wait(timeout=3), expected)
                self.assertLess(time.monotonic() - started, 3)
            os.set_blocking(read_fd, False)
            self.assertNotIn(storage_remote.END.encode(), os.read(read_fd, 1048576))
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=2)
            os.close(read_fd)
            os.close(write_fd)

    def test_storage_payload_keeps_python37_syntax_and_older_runtime_import_only(self):
        source = Path(storage_remote.__file__).read_text()
        ast.parse(source, feature_version=(3, 7))
        older = Path("/usr/bin/python3")
        if older.exists():
            result = subprocess.run(
                [
                    str(older),
                    "-I",
                    "-S",
                    "-B",
                    "-c",
                    "import runpy; m=runpy.run_path("
                    + repr(str(Path(storage_remote.__file__).resolve()))
                    + "); assert m['MODE']=='storage-inventory-v4'",
                ],
                capture_output=True,
                timeout=10,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_native_quota_binds_candidates_root_group_and_unit_bearing_output(self):
        info = {key: 0 for key in storage_remote.IDENTITY}
        info.update(device=1, inode=2, uid=0, gid=0, mode=0o100755, nlink=1)
        root_info = {**info, "uid": storage_remote.UID, "gid": 2626, "mode": 0o40700}
        root = {"root_before": root_info, "root_after": root_info}
        calls = []

        def tool(path):
            return {
                "path": path,
                "resolved": path,
                "identity": info,
                "trusted": path == storage_remote.LFS_CANDIDATES[0],
            }

        def run(argv, seconds):
            calls.append((argv, seconds))
            return self.command_row(
                "Filesystem kbytes quota limit grace files quota limit grace\n", argv=argv, seconds=seconds
            )

        with (
            patch.object(storage_remote, "trusted_tool", side_effect=tool),
            patch.object(storage_remote, "command", side_effect=run),
        ):
            result = storage_remote.native_quota(root)
        storage_validation.quota(result, root)
        selected = storage_remote.LFS_CANDIDATES[0]
        self.assertEqual(
            calls,
            [
                ([selected, "--version"], 5),
                ([selected, "quota", "-u", "3030262", "/storage/ice1"], 15),
                ([selected, "quota", "-g", "2626", "/storage/ice1"], 15),
            ],
        )
        self.assertIn("kbytes", result["user"]["stdout"])
        self.assertFalse(result["all_applicable_limits_known"])
        for section, key, value in (
            (None, "root_gid", 3),
            (None, "selected", "/tmp/lfs"),
            ("user", "argv", [selected, "quota", "-u", "-a", "/storage/ice1"]),
            ("user", "stdout", "\x1b[2J"),
            ("root_group", "retained_bytes", 0),
        ):
            changed = copy.deepcopy(result)
            target = changed if section is None else changed[section]
            target[key] = value
            with (
                self.subTest(section=section, key=key),
                self.assertRaises(storage_validation.CollectionError),
            ):
                storage_validation.quota(changed, root)

    @unittest.skipUnless(sys.platform == "linux" and hasattr(os, "waitid"), "Actual Linux waitid required")
    def test_actual_storage_command_timeout_output_limit_and_invalid_bytes(self):
        for source, expected, seconds in (
            ("print('Filesystem kbytes')", "ok", 2),
            ("import time;time.sleep(10)", "timeout", 1),
            ("import os;os.write(1,b'x'*65536)", "output_limit", 2),
            ("import os;os.write(1,b'\\xff')", "invalid", 2),
        ):
            argv = [sys.executable, "-I", "-S", "-B", "-c", source]
            with (
                self.subTest(expected=expected),
                patch.object(storage_remote, "trusted_tool", return_value={"trusted": True}),
            ):
                row = storage_remote.command(argv, seconds)
            self.assertEqual(row["status"], expected)
            self.assertLessEqual(row["retained_bytes"], storage_remote.LIMITS["command_output_bytes"])
            self.assertEqual(hashlib.sha256(row["stdout"].encode()).hexdigest(), row["stdout_sha256"])


class DirectoryReviewTests(unittest.TestCase):
    def metadata(self):
        with (
            patch.object(storage_remote, "open_chain", side_effect=FileNotFoundError(2, "private")),
            patch.object(storage_remote, "trusted_tool", return_value={"trusted": False}),
            patch.object(directory_remote.platform, "system", return_value="Linux"),
            patch.object(directory_remote.os, "getuid", return_value=storage_remote.UID),
            patch.object(directory_remote.pwd, "getpwuid", return_value=SimpleNamespace(pw_name="fbrunner3")),
            patch.object(storage_remote.subprocess, "Popen") as start,
        ):
            result = directory_remote.collect()
            start.assert_not_called()
        return result

    @contextmanager
    def fixture_walk(self, root):
        original_open = os.open

        def chain(path):
            self.assertEqual(path, root)
            parent = original_open(root.parent, os.O_RDONLY | os.O_DIRECTORY)
            fd = original_open(root, os.O_RDONLY | os.O_DIRECTORY)
            return [
                (parent, "", storage_remote.identity(os.fstat(parent))),
                (fd, root.name, storage_remote.identity(os.fstat(fd))),
            ]

        with (
            StorageInventoryTests().fixture_walk(root),
            patch.object(directory_remote, "ROOTS", (root,)),
            patch.object(storage_remote, "open_chain", side_effect=chain),
        ):
            yield

    def review(self, root, budget=None):
        if budget is None:
            budget = {"entries": 0, "deadline": time.monotonic() + 20}
        return directory_remote.directory(root, budget)

    def job_text(self, job_id="123", uid="3030262", path=None):
        path = str(directory_remote.ROOTS[0] / "run.py") if path is None else path
        return (
            f"JobId={job_id} JobName=inert\n"
            f"   UserId=fbrunner3({uid}) GroupId=inert(2626)\n"
            f"   Command={path}\n   WorkDir={path}\n   StdErr={path}\n   StdOut={path}\n"
            "   UnselectedPrivateField=never-retained\n"
        )

    def test_unknown_four_root_report_framing_and_strict_schema(self):
        data = self.metadata()
        directory_validation.validate_metadata(data)
        self.assertEqual([row["root"] for row in data["directories"]], list(map(str, directory_remote.ROOTS)))
        capture = local.MetadataCapture(directory_remote.MODE)
        raw = (
            "private banner\n"
            + directory_remote.BEGIN
            + "\n"
            + json.dumps(data)
            + "\n"
            + directory_remote.END
            + "\n"
        ).encode()
        for offset in range(0, len(raw), 23):
            capture.feed(raw[offset : offset + 23])
        self.assertEqual(capture.result(), data)
        self.assertNotIn(b"private", capture.payload)
        for path, value in (
            (("schema_version",), True),
            (("launch_authorized",), True),
            (("limits", "path_bytes"), 4096),
            (("directories", 0, "root"), str(storage_remote.ROOT / "tid-lab")),
            (("directories", 0, "complete_allocated_bytes"), 0),
            (("directories", 0, "snapshot_atomic"), True),
            (("directories", 0, "git_cleanliness"), "clean"),
            (("own_jobs", "scope_complete"), True),
            (("own_jobs", "path_basis"), "resolved"),
        ):
            altered = copy.deepcopy(data)
            node = altered
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(directory_validation.CollectionError):
                directory_validation.validate_metadata(altered)
        duplicate = local.MetadataCapture(directory_remote.MODE)
        duplicate.feed(
            (
                directory_remote.BEGIN
                + '\n{"schema_version":5,"schema_version":5}\n'
                + directory_remote.END
                + "\n"
            ).encode()
        )
        with self.assertRaises(local.CollectionError):
            duplicate.result()
        with patch.object(storage_remote, "open_chain") as opened, self.assertRaises(ValueError):
            self.review(storage_remote.ROOT / "tid-lab")
        opened.assert_not_called()

    def test_filename_metadata_groups_ranked_examples_and_no_contents(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / ".git").write_text("gitdir: /outside/private\n")
            for index in range(20):
                group = root / f"trial-{index:02}"
                group.mkdir()
                (group / "progress.csv").write_bytes(b"private-file-body" * (index + 1))
                (group / "params.pkl").write_bytes(b"not-a-pickle")
                (group / "checkpoint.bin").write_bytes(b"inert")
                (group / "worker.log").write_bytes(b"inert")
            with self.fixture_walk(root):
                row = self.review(root)
                directory_validation.directory(row, str(root))
            self.assertEqual(row["status"], "complete")
            self.assertEqual(row["git_entry_type"], "regular")
            self.assertEqual(row["git_cleanliness"], "unknown")
            self.assertEqual(len(row["groups"]), 16)
            self.assertEqual(row["groups_omitted"], 5)
            self.assertEqual(row["entries_considered"], 101)
            self.assertEqual(row["types"], {"directory": 21, "regular": 81, "symlink": 0, "other": 0})
            self.assertEqual(len(row["largest_regular_files"]), 8)
            self.assertTrue(all(len(rows) == 2 for rows in row["examples"].values()))
            self.assertTrue(
                all(item["path"].endswith("params.pkl") for item in row["examples"]["trial_metadata"])
            )
            for private in ("private-file-body", "not-a-pickle", "/outside/private"):
                self.assertNotIn(private, json.dumps(row))

    def test_caps_charge_invalid_errors_and_leave_totals_unknown(self):
        for cap, value, issue in (
            ("entries_total", 1, "entry_limit"),
            ("depth", 1, "depth_limit"),
            ("groups_per_root", 1, "group_limit"),
            ("path_bytes", 1, "invalid_name"),
        ):
            with self.subTest(cap=cap), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                (root / "aa/nested").mkdir(parents=True)
                (root / "bb").write_bytes(b"inert")
                with self.fixture_walk(root), patch.dict(directory_remote.LIMITS, {cap: value}):
                    row = self.review(root)
                    directory_validation.directory(row, str(root))
                self.assertEqual(row["status"], "partial")
                self.assertIsNone(row["complete_allocated_bytes"])
                self.assertGreater(row["issues"][issue], 0)
        with tempfile.TemporaryDirectory(prefix="valid-bad-root-") as temporary:
            root = Path(temporary).resolve()
            (root / "bad\nname").write_bytes(b"inert")
            (root / "bad\tname").write_bytes(b"inert")
            with self.fixture_walk(root):
                row = self.review(root)
                expired = self.review(root, {"entries": 0, "deadline": 0})
                exhausted = self.review(root, {"entries": 40000, "deadline": time.monotonic() + 20})
            self.assertEqual(row["entries_considered"], 2)
            self.assertEqual(row["issues"]["invalid_name"], 2)
            for invalid_name in ("bad\nname", "bad\tname"):
                self.assertNotIn(json.dumps(invalid_name)[1:-1], json.dumps(row))
            self.assertGreater(expired["issues"]["time_limit"], 0)
            self.assertGreater(exhausted["issues"]["entry_limit"], 0)

    def test_mounts_including_regular_bind_mounts_and_races_are_incomplete(self):
        for fault in ("root_mount", "regular_mount", "race", "error"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                (root / "file").write_bytes(b"inert")
                with self.fixture_walk(root), ExitStack() as stack:
                    if fault.endswith("mount"):
                        stack.enter_context(
                            patch.object(
                                storage_remote,
                                "mount_id",
                                side_effect=[11, 12] if fault == "root_mount" else [11, 11, 12],
                            )
                        )
                    elif fault == "race":
                        stack.enter_context(
                            patch.object(storage_remote, "chain_unchanged", return_value=False)
                        )
                    else:
                        stack.enter_context(
                            patch.object(directory_remote.Review, "visit", side_effect=OSError("private"))
                        )
                    row = self.review(root)
                self.assertIsNone(row["complete_allocated_bytes"])
                self.assertGreater(row["issues"]["mount" if fault.endswith("mount") else fault], 0)
                if fault.endswith("mount"):
                    self.assertFalse(row["largest_regular_files"])

    def test_own_job_linkage_strict_uid_ids_paths_and_selected_fields_only(self):
        output = "123|3030262|RUNNING\n"

        def run(argv, seconds):
            return StorageInventoryTests().command_row(
                output if argv[0] == storage_remote.SQUEUE else self.job_text(), argv=argv, seconds=seconds
            )

        with patch.object(storage_remote, "command", side_effect=run) as command:
            row = directory_remote.job_links()
        directory_validation.jobs(row)
        self.assertEqual(
            command.call_args_list[1].args, ([directory_remote.SCONTROL, "show", "job", "123"], 3)
        )
        self.assertEqual(row["links"][0]["fields"]["WorkDir"]["classification"], "inside")
        self.assertNotIn("never-retained", json.dumps(row))
        for text in (
            self.job_text(uid="9"),
            self.job_text(job_id="456"),
            self.job_text() + "   WorkDir=/forged\n",
            self.job_text().replace("JobName=inert", "JobName=inert UserId=fbrunner3(3030262)"),
        ):
            self.assertIsNone(directory_remote.parse_job(text, "123"))
        for path in (
            "/path with spaces/file",
            "/path/../escape",
            "/path;cmd",
            "/path\nWorkDir=/fake",
            "/" + "x" * 400,
            "python /path",
        ):
            self.assertEqual(directory_remote.selected_path(path)["classification"], "unknown")
        outside = directory_remote.parse_job(self.job_text(path=str(storage_remote.ROOT / "tid-lab")), "123")
        assert outside is not None
        self.assertEqual(outside["WorkDir"]["classification"], "outside")
        for bad in ("123|9|RUNNING\n", "123;touch|3030262|RUNNING\n"):
            with patch.object(
                storage_remote, "command", return_value=StorageInventoryTests().command_row(bad)
            ) as command:
                row = directory_remote.job_links()
            self.assertFalse(row["links"])
            self.assertEqual(command.call_count, 1)

    def test_query_budget_and_duplicates_and_unsupported_ids_remain_unknown(self):
        output = "".join(f"{job}|3030262|RUNNING\n" for job in ["1_[2-8]", "1", "1", *map(str, range(2, 12))])

        def run(argv, seconds):
            return StorageInventoryTests().command_row(
                output if argv[0] == storage_remote.SQUEUE else self.job_text(job_id=argv[-1]),
                argv=argv,
                seconds=seconds,
            )

        with patch.object(storage_remote, "command", side_effect=run) as command:
            row = directory_remote.job_links()
        directory_validation.jobs(row)
        self.assertEqual(command.call_count, 9)
        self.assertEqual([item["status"] for item in row["links"][:3]], ["unqueried", "ok", "unqueried"])
        self.assertTrue(all(item["status"] == "unqueried" for item in row["links"][-3:]))
        for status in ("timeout", "output_limit", "invalid", "unavailable"):
            with (
                patch.object(storage_remote, "own_jobs", return_value=row["queue"]),
                patch.object(
                    storage_remote, "command", return_value={"status": status, "stdout": self.job_text()}
                ),
            ):
                failed = directory_remote.job_links()
            self.assertTrue(all(item["fields"] is None for item in failed["links"]))

    def test_composition_exact_sources_python37_and_exclusive_report(self):
        source, components = local.payload_source(directory_remote.MODE)
        ast.parse(source, feature_version=(3, 7))
        ast.parse(Path(directory_remote.__file__).read_text(), feature_version=(3, 7))
        self.assertLess(max(len(part.encode()) for part in local.command(source)), 120000)
        for name, digest in components.items():
            self.assertEqual(
                digest, hashlib.sha256((Path(local.__file__).parent / name).read_bytes()).hexdigest()
            )
        # Load only the two engineering modules; replacing main avoids collection.
        inert = source.replace("{'__name__':'__main__'}", "{'__name__':'inert_fixture'}")
        process = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", inert], capture_output=True, timeout=10
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        corrupted = inert.replace(components["pace_storage.py"], "0" * 64)
        refused = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", corrupted], capture_output=True, timeout=10
        )
        self.assertNotEqual(refused.returncode, 0)
        data = self.metadata()
        with tempfile.TemporaryDirectory() as temporary:
            report = Path(temporary).resolve() / "review.json"
            with (
                patch.object(local.sys.stdin, "isatty", return_value=True),
                patch.object(local.subprocess, "Popen") as start,
                patch.object(local, "read_session", return_value=data),
                patch.object(
                    local.sys,
                    "stdout",
                    new=SimpleNamespace(
                        buffer=io.BytesIO(), write=lambda value: len(value), flush=lambda: None
                    ),
                ),
            ):
                local.collect_report(report, mode=directory_remote.MODE)
                saved = json.loads(report.read_text())
                self.assertEqual(saved["payload_components_sha256"], components)
                self.assertEqual(saved["payload_sha256"], hashlib.sha256(source.encode()).hexdigest())
                self.assertEqual(saved["helper_sha256"], local.helper_hashes(directory_remote.MODE))
                self.assertEqual(len(saved["helper_sha256"]), 11)
                with self.assertRaises(FileExistsError):
                    local.collect_report(report, mode=directory_remote.MODE)
                self.assertEqual(start.call_count, 1)

    @unittest.skipUnless(hasattr(signal, "SIGALRM"), "Hard alarm required")
    def test_hard_deadline_includes_blocked_directory_report_emission(self):
        source, _ = local.payload_source(directory_remote.MODE)
        source = source.replace(
            "exec(compile(e,'pace_directory_review.py','exec'),{'__name__':'__main__'})",
            "n={'__name__':'inert_fixture'}\n"
            "exec(compile(e,'pace_directory_review.py','exec'),n)\n"
            "n['collect']=lambda:{'padding':'x'*120000}\n"
            "n['LIMITS']['hard_seconds']=1\n"
            "n['main']()",
        )
        read_fd, write_fd = os.pipe()
        process = None
        try:
            process = subprocess.Popen(
                [sys.executable, "-I", "-S", "-B", "-c", source], stdout=write_fd, stderr=subprocess.DEVNULL
            )
            os.close(write_fd)
            write_fd = -1
            self.assertEqual(process.wait(timeout=5), 70)
            self.assertNotIn(directory_remote.END.encode(), os.read(read_fd, 131072))
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=2)
            os.close(read_fd)
            if write_fd != -1:
                os.close(write_fd)


class SourceSnapshotTests(unittest.TestCase):
    def test_local_shared_ancestor_is_rejected(self):
        from scripts.slurm import pace_source_compare as compare

        # Positive fixtures use private home directories on macOS and Linux;
        # shared /tmp must not cause unrelated negative tests to pass early.
        with tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
            root = Path(temporary).resolve()
            shared = root / "shared"
            shared.mkdir()
            shared.chmod(0o777)
            item = shared / "recipe.py"
            item.write_bytes(b"inert")
            with self.assertRaisesRegex(ValueError, "Untrusted local ancestor"):
                compare.read_local(item, 256, root=root)

    def metadata(self):
        from scripts.slurm import pace_source_snapshot as source

        with (
            patch.object(storage_remote, "open_chain", side_effect=FileNotFoundError(2, "private")),
            patch.object(source.platform, "system", return_value="Linux"),
            patch.object(source.os, "getuid", return_value=storage_remote.UID),
            patch.object(source.pwd, "getpwuid", return_value=SimpleNamespace(pw_name="fbrunner3")),
        ):
            return source.collect()

    def test_private_display_suppresses_split_malformed_and_post_frame_content(self):
        from scripts.slurm import pace_source_snapshot as source

        raw = (
            b"Password: \n"
            + source.BEGIN.encode()
            + b"\nmalformed private bytes\n"
            + source.END.encode()
            + b"\nprivate tail"
        )
        for size in range(1, len(source.BEGIN) + 3):
            display = io.BytesIO()
            hidden = local.PrivateFrameDisplay(display, source.BEGIN)
            for offset in range(0, len(raw), size):
                hidden.feed(raw[offset : offset + size])
            self.assertEqual(display.getvalue(), b"Password: \n")
        display = io.BytesIO()
        hidden = local.PrivateFrameDisplay(display, source.BEGIN)
        hidden.feed(b"Enter password: ")
        self.assertEqual(display.getvalue(), b"Enter password: ")

    def test_scope_preserves_recipes_and_actual_trial_overrides_without_checkpoint_bodies(self):
        from scripts.slurm import pace_source_snapshot as source

        with tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
            root = Path(temporary) / "soccer-twos-starter-main"
            root.mkdir()
            trial_path = (
                Path("FLORIN_AGENT") / "ray_results" / "PACE_BALANCED_BUCKET" / "PPO_Soccer_fixture_trial"
            )
            trial = root / trial_path
            trial.mkdir(parents=True)
            selected = {
                "remote_only.py": b"raise RuntimeError('never execute')\n",
                "FLORIN_AGENT/policy.py": b"inert module",
                "requirements.txt": b"soccer-twos",
                str(trial_path / "params.json"): b'{"seed": 91}',
            }
            for name, content in selected.items():
                (root / name).write_bytes(content)
            (trial / "params.pkl").write_bytes(b"never deserialize")
            (trial / "checkpoint_001").mkdir()
            (trial / "checkpoint_001/source.py").write_bytes(b"not recipe source")
            (root / ".git").mkdir()
            (root / ".git/private.py").write_bytes(b"not selected")
            with DirectoryReviewTests().fixture_walk(root):
                result = source.directory(root, source.budget())
            self.assertEqual(result["status"], "complete")
            self.assertEqual(
                {r["path"]: base64.b64decode(r["content_base64"]) for r in result["files"]}, selected
            )
            self.assertEqual([r["kind"] for r in result["files"]].count("trial"), 1)
            self.assertFalse(source.source_file("../escape.py"))
            self.assertFalse(source.source_file("scripts/.venv/private.py"))
            self.assertFalse(source.trial_file("ray_results_deprecated", "one/checkpoint_001/params.json"))

    def test_selected_unsafe_files_and_caps_leave_partial_without_content(self):
        from scripts.slurm import pace_source_snapshot as source

        for condition in ("symlink", "hardlink", "file_size", "byte_budget", "file_count", "race", "mount"):
            with self.subTest(condition=condition), tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
                root = Path(temporary) / "soccer-twos-starter-main"
                root.mkdir()
                item = root / "recipe.py"
                item.write_bytes(b"inert")
                if condition == "symlink":
                    item.unlink()
                    item.symlink_to(root.parent / "outside.py")
                elif condition == "hardlink":
                    os.link(item, root / "duplicate.bin")
                with DirectoryReviewTests().fixture_walk(root), ExitStack() as stack:
                    if condition == "file_size":
                        stack.enter_context(patch.dict(source.LIMITS, {"file_bytes": 1}))
                    elif condition == "byte_budget":
                        stack.enter_context(patch.dict(source.LIMITS, {"source_bytes": 1}))
                    elif condition == "file_count":
                        stack.enter_context(patch.dict(source.LIMITS, {"source_files": 0}))
                    elif condition == "mount":
                        stack.enter_context(
                            patch.object(storage_remote, "mount_id", side_effect=[11, 11, 11, 12])
                        )
                    elif condition == "race":
                        original = os.read

                        def changed(fd, size, original=original, item=item):
                            result = original(fd, size)
                            item.write_bytes(b"different")
                            return result

                        stack.enter_context(patch.object(source.os, "read", side_effect=changed))
                    result = source.directory(root, source.budget())
                self.assertEqual(result["status"], "partial")
                self.assertEqual(result["files"], [])
                self.assertGreater(sum(result["issues"].values()), 0)

    def test_validator_rejects_changed_scope_limits_authority_and_private_body(self):
        from scripts.slurm import pace_source_snapshot as source
        from scripts.slurm import pace_source_snapshot_validation as validation

        metadata = self.metadata()
        validation.validate_metadata(metadata)
        for key, value in (
            ("cleanup_authorized", True),
            ("recreation_verified", True),
            ("uid", True),
            ("extra", "private"),
        ):
            modified = copy.deepcopy(metadata)
            modified[key] = value
            with self.assertRaises(validation.CollectionError):
                validation.validate_metadata(modified)
        modified = copy.deepcopy(metadata)
        modified["limits"]["file_bytes"] += 1
        with self.assertRaises(validation.CollectionError):
            validation.validate_metadata(modified)
        for body in ("not Base64", base64.b64encode(b"changed").decode()):
            with self.assertRaises(validation.CollectionError):
                validation.content(
                    {"content_base64": body, "bytes": 3, "sha256": hashlib.sha256(b"old").hexdigest()}
                )
        capture = local.MetadataCapture(source.MODE)
        duplicate = source.BEGIN + '\n{"schema_version":1,"schema_version":1}\n' + source.END + "\n"
        capture.feed(duplicate.encode())
        with self.assertRaises(local.CollectionError):
            capture.result()

    def test_source_mode_has_isolated_larger_bounds_and_bound_provenance(self):
        from scripts.slurm import pace_source_snapshot as source

        metadata = self.metadata()
        capture = local.MetadataCapture(source.MODE)
        capture.feed((source.BEGIN + "\n" + json.dumps(metadata) + "\n" + source.END + "\n").encode())
        self.assertEqual(capture.result(), metadata)
        self.assertEqual(capture.report_limit, 8388608)
        self.assertEqual(local.MetadataCapture(directory_remote.MODE).report_limit, 131072)
        payload, components = local.payload_source(source.MODE)
        ast.parse(payload, feature_version=(3, 7))
        ast.parse(Path(source.__file__).read_text(), feature_version=(3, 7))
        self.assertEqual(
            components["pace_source_snapshot.py"],
            hashlib.sha256(Path(source.__file__).read_bytes()).hexdigest(),
        )
        self.assertIn("pace_source_compare.py", local.helper_hashes(source.MODE))

    def test_comparison_preserves_remote_only_and_changed_bytes_without_extraction(self):
        from scripts.slurm import pace_source_compare as compare
        from scripts.slurm import pace_source_snapshot as source
        from scripts.slurm import pace_source_snapshot_validation as validation

        with tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
            directory = Path(temporary).resolve()
            root = directory / "soccer-twos-starter-main"
            root.mkdir()
            (root / "same.py").write_bytes(b"same")
            (root / "different.py").write_bytes(b"old")
            (root / "remote_only.py").write_bytes(b"unique")
            with DirectoryReviewTests().fixture_walk(root), patch.object(source, "ROOTS", (root,)):
                metadata = self.metadata()
                metadata["directories"] = [source.directory(root, source.budget())]
                metadata["uid"] = os.getuid()
                validation.validate_metadata(metadata)
                candidate = directory / "candidate"
                candidate.mkdir()
                (candidate / "same.py").write_bytes(b"same")
                (candidate / "different.py").write_bytes(b"new")
                with patch.dict(compare.CANDIDATES, {root.name: (candidate,)}):
                    result = compare.compare(metadata, "0" * 64)
            statuses = {r["path"]: r["candidates"][0]["status"] for r in result["files"]}
            self.assertEqual(
                statuses, {"same.py": "match", "different.py": "different", "remote_only.py": "missing"}
            )
            self.assertFalse((candidate / "remote_only.py").exists())
            self.assertNotIn("content_base64", json.dumps(result))
            self.assertFalse(result["recreation_verified"])
            self.assertFalse(result["cleanup_authorized"])
            self.assertEqual(
                base64.b64decode(
                    next(r for r in metadata["directories"][0]["files"] if r["path"] == "remote_only.py")[
                        "content_base64"
                    ]
                ),
                b"unique",
            )

    def test_local_candidate_symlink_and_private_report_permissions_refused(self):
        from scripts.slurm import pace_source_compare as compare

        with tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
            root = Path(temporary).resolve()
            original = root / "original"
            original.write_bytes(b"inert")
            linked = root / "linked"
            linked.symlink_to(original)
            with self.assertRaises(ValueError):
                compare.read_local(linked, 256)
            original.chmod(0o644)
            with self.assertRaises(ValueError):
                compare.read_local(original, 256, private=True)
            original.chmod(0o600)
            self.assertEqual(compare.read_local(original, 256, private=True), b"inert")

    def test_large_private_transport_and_exclusive_report_round_trip(self):
        from scripts.slurm import pace_source_compare as compare
        from scripts.slurm import pace_source_snapshot as source
        from scripts.slurm import pace_source_snapshot_validation as validation

        with tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
            folder = Path(temporary).resolve()
            root = folder / "soccer-twos-starter-main"
            root.mkdir()
            (root / "large.py").write_bytes(b"# inert source bytes\n" * 8000)
            with DirectoryReviewTests().fixture_walk(root), patch.object(source, "ROOTS", (root,)):
                data = self.metadata()
                data["directories"] = [source.directory(root, source.budget())]
                data["uid"] = os.getuid()
                validation.validate_metadata(data)
                frame_path = folder / "frame"
                frame_path.write_bytes(
                    (
                        "Password: \n"
                        + source.BEGIN
                        + "\n"
                        + json.dumps(data)
                        + "\n"
                        + source.END
                        + "\nprivate tail"
                    ).encode()
                )
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        "-c",
                        "import pathlib,sys;sys.stdout.buffer.write(pathlib.Path(sys.argv[1]).read_bytes())",
                        str(frame_path),
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                )
                displayed = io.BytesIO()
                self.assertEqual(local.read_session(process, displayed, seconds=10, mode=source.MODE), data)
                self.assertEqual(displayed.getvalue(), b"Password: \n")
                report = folder / "private.json"
                with (
                    patch.object(local.sys.stdin, "isatty", return_value=True),
                    patch.object(local.subprocess, "Popen") as start,
                    patch.object(local, "read_session", return_value=data),
                    patch.object(
                        local.sys,
                        "stdout",
                        new=SimpleNamespace(
                            buffer=io.BytesIO(), write=lambda value: len(value), flush=lambda: None
                        ),
                    ),
                ):
                    local.collect_report(report, mode=source.MODE)
                    self.assertEqual(stat.S_IMODE(report.stat().st_mode), 0o600)
                    recovered, digest = compare.load_report(report)
                    self.assertEqual(recovered, data)
                    self.assertEqual(digest, hashlib.sha256(report.read_bytes()).hexdigest())
                    self.assertIn("never commit the raw report", json.loads(report.read_text())["retention"])
                    with self.assertRaises(FileExistsError):
                        local.collect_report(report, mode=source.MODE)
                    self.assertEqual(start.call_count, 1)
                tampered = json.loads(report.read_text())
                tampered["helper_sha256"]["pace_source_snapshot.py"] = "0" * 64
                report.write_text(json.dumps(tampered))
                with self.assertRaises(validation.CollectionError):
                    compare.load_report(report)
                for change in ("scope", "duplicate", "authority", "status"):
                    modified = copy.deepcopy(data)
                    if change == "scope":
                        modified["directories"][0]["files"][0]["path"] = "../outside.py"
                    elif change == "duplicate":
                        modified["directories"][0]["files"].append(modified["directories"][0]["files"][0])
                    elif change == "authority":
                        modified["cleanup_authorized"] = True
                    else:
                        modified["directories"][0]["status"] = "partial"
                    with self.subTest(change=change), self.assertRaises(validation.CollectionError):
                        validation.validate_metadata(modified)

    def test_depth_entry_and_deadline_limits_never_claim_complete(self):
        from scripts.slurm import pace_source_snapshot as source

        for limit in ("depth", "entries", "time"):
            with self.subTest(limit=limit), tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
                root = Path(temporary) / "soccer-twos-starter-main"
                (root / "scripts/deeper").mkdir(parents=True)
                (root / "scripts/deeper/recipe.py").write_bytes(b"inert")
                with DirectoryReviewTests().fixture_walk(root), ExitStack() as stack:
                    shared = source.budget()
                    if limit == "depth":
                        stack.enter_context(patch.dict(source.LIMITS, {"depth": 1}))
                    elif limit == "entries":
                        stack.enter_context(patch.dict(source.LIMITS, {"entries": 0}))
                    else:
                        shared["deadline"] = 0
                    result = source.directory(root, shared)
                self.assertEqual(result["status"], "partial")
                self.assertGreater(result["issues"][limit], 0)
                self.assertEqual(result["files"], [])

    @unittest.skipUnless(hasattr(signal, "SIGALRM"), "Hard alarm required")
    def test_source_hard_deadline_does_not_unwind_into_blocked_cleanup(self):
        program = """
import pathlib, sys, tempfile, time
from unittest.mock import patch
from tests.inference.test_pace_preflight import DirectoryReviewTests
from scripts.slurm import pace_source_snapshot as source
from scripts.slurm import pace_storage as base
with tempfile.TemporaryDirectory(dir=pathlib.Path.home()) as temporary:
    root = pathlib.Path(temporary) / 'soccer-twos-starter-main'
    root.mkdir()
    def blocked_cleanup(chain):
        pathlib.Path(sys.argv[1]).write_text('cleanup entered')
        time.sleep(30)
        return True
    with DirectoryReviewTests().fixture_walk(root), \
         patch.dict(source.LIMITS, {'hard_seconds': 1}), \
         patch.object(source.Snapshot, 'walk', side_effect=lambda *a: time.sleep(30)), \
         patch.object(base, 'chain_unchanged', side_effect=blocked_cleanup), \
         patch.object(source, 'collect', side_effect=lambda: source.directory(root, source.budget())):
        source.main()
"""
        with tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
            marker = Path(temporary) / "cleanup-marker"
            started = time.monotonic()
            result = subprocess.run(
                [sys.executable, "-c", program, str(marker)], capture_output=True, timeout=4
            )
            self.assertEqual(result.returncode, 70, result.stderr)
            self.assertLess(time.monotonic() - started, 4)
            self.assertFalse(marker.exists())
            self.assertEqual(result.stdout, b"")

    def test_source_validator_rejects_double_counted_excluded_and_retained_entries(self):
        from scripts.slurm import pace_source_snapshot as source
        from scripts.slurm import pace_source_snapshot_validation as validation

        with tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
            root = Path(temporary) / "soccer-twos-starter-main"
            root.mkdir()
            (root / "recipe.py").write_bytes(b"inert")
            with DirectoryReviewTests().fixture_walk(root), patch.object(source, "ROOTS", (root,)):
                data = self.metadata()
                data["directories"] = [source.directory(root, source.budget())]
                data["uid"] = os.getuid()
                validation.validate_metadata(data)
                row = data["directories"][0]
                self.assertEqual(row["entries"], 1)
                row["excluded_entries"] = 1
                with self.assertRaises(validation.CollectionError):
                    validation.validate_metadata(data)
                row["entries"] = 2
                row["status"] = "partial"
                row["issues"]["error"] = 1
                validation.validate_metadata(data)

    @unittest.skipUnless(sys.platform in {"darwin", "linux"}, "Supported descriptor mount API required")
    def test_actual_local_descriptor_mount_identity_and_failed_observation(self):
        from scripts.slurm import pace_source_compare as compare

        with tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
            root = Path(temporary).resolve()
            item = root / "recipe.py"
            item.write_bytes(b"inert")
            directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            descriptor = os.open(item, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                self.assertEqual(compare.descriptor_mount(directory), compare.descriptor_mount(descriptor))
                self.assertEqual(compare.read_local(item, 256, root=root), b"inert")
                if sys.platform == "darwin":
                    self.assertEqual(compare.ctypes.sizeof(compare.DarwinStatFS), 2168)
                    with patch.object(compare.ctypes, "CDLL", side_effect=OSError("unavailable")):
                        with self.assertRaises(ValueError):
                            compare.descriptor_mount(descriptor)
                else:
                    self.assertEqual(
                        compare.descriptor_mount(descriptor), ("linux", storage_remote.mount_id(descriptor))
                    )
            finally:
                os.close(descriptor)
                os.close(directory)
        with patch.object(compare.sys, "platform", "unsupported"):
            with self.assertRaises(ValueError):
                compare.descriptor_mount(-1)

    def test_local_same_device_mount_aliases_are_rejected_before_read(self):
        from scripts.slurm import pace_source_compare as compare

        for alias in ("root", "directory", "file"):
            with self.subTest(alias=alias), tempfile.TemporaryDirectory(dir=Path.home()) as temporary:
                parent = Path(temporary).resolve()
                root = parent / "candidate"
                nested = root / "scripts"
                nested.mkdir(parents=True)
                item = nested / "recipe.py"
                item.write_bytes(b"inert")
                selected = {"root": root, "directory": nested, "file": item}[alias]
                alias_inode = selected.stat().st_ino
                device = selected.stat().st_dev
                self.assertEqual(item.stat().st_dev, root.stat().st_dev)

                def mount(fd, alias_inode=alias_inode, device=device):
                    observed = os.fstat(fd)
                    return (
                        "inert-fixture",
                        "alias"
                        if (observed.st_ino, observed.st_dev) == (alias_inode, device)
                        else "expected",
                    )

                with (
                    patch.object(compare, "descriptor_mount", side_effect=mount),
                    patch.object(compare.os, "read") as read,
                ):
                    with self.assertRaises(ValueError):
                        compare.read_local(item, 256, root=root)
                    read.assert_not_called()


class SoccerCleanupTests(unittest.TestCase):
    @contextmanager
    def fixture(self, *, native=False):
        from scripts.slurm import pace_soccer_cleanup as cleanup

        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary, ExitStack() as stack:
            parent = Path(temporary).resolve()
            roots = tuple(parent / p.name for p in cleanup.ROOTS)
            for root in roots:
                root.mkdir(mode=0o700)
                (root / "scripts").mkdir(mode=0o700)
                (root / "scripts/run.py").write_text("# inert source fixture\n")
                (root / "output.bin").write_bytes(b"inert output")
            adjacent = parent / "tid-lab"
            adjacent.mkdir()
            (adjacent / "keep").write_bytes(b"adjacent asset")
            stack.enter_context(patch.object(cleanup, "ROOTS", roots))
            stack.enter_context(patch.object(storage_remote, "UID", os.getuid()))
            if not native:
                stack.enter_context(patch.object(storage_remote, "mount_id", return_value=1))
                stack.enter_context(patch.object(os, "O_PATH", os.O_RDONLY, create=True))
            stack.enter_context(patch.object(cleanup, "queue_clear", return_value={"status": "ok"}))
            stack.enter_context(patch.object(cleanup, "consumers_clear", return_value={"scope": "fixture"}))
            quota = {name: {"status": "ok"} for name in ("version", "user", "root_group")}
            stack.enter_context(patch.object(storage_remote, "native_quota", return_value=quota))
            plan = {
                "mode": "cleanup",
                "operation": "03eeecdc-7b59-458a-ba86-71d058a505d5",
                "recovery_sha256": cleanup.RECOVERY_SHA256,
                "snapshot_sha256": cleanup.SNAPSHOT_SHA256,
                "roots": [
                    {
                        "root": str(root),
                        "identity": storage_remote.identity(root.stat()),
                        "sources": {}
                        if root.name == "ray_results_deprecated"
                        else {
                            "scripts/run.py": {
                                "bytes": len(b"# inert source fixture\n"),
                                "sha256": hashlib.sha256(b"# inert source fixture\n").hexdigest(),
                            }
                        },
                    }
                    for root in roots
                ],
            }
            yield cleanup, plan, roots, adjacent

    def run_fixture(self, cleanup, plan):
        events: list[dict[str, Any]] = []
        cleanup.Cleanup(plan, events.append).run()
        return events

    def test_exact_root_deletion_leaves_adjacent_tree(self):
        with self.fixture() as (cleanup, plan, roots, adjacent):
            events = self.run_fixture(cleanup, plan)
            self.assertEqual(events[-1]["status"], "removed")
            self.assertTrue(all(not p.exists() for p in roots))
            self.assertEqual((adjacent / "keep").read_bytes(), b"adjacent asset")
            self.assertIn("roots_absent", [e["event"] for e in events])

    def test_diagnostic_main_completes_admission_without_entering_mutation(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        with self.fixture() as (cleanup, plan, roots, adjacent):
            plan["mode"] = "diagnose"
            output = io.StringIO()
            with (
                patch.object(cleanup.platform, "system", return_value="Linux"),
                patch.object(cleanup.pwd, "getpwuid", return_value=SimpleNamespace(pw_name="fbrunner3")),
                patch.object(cleanup.signal, "signal"),
                patch.object(cleanup.signal, "alarm"),
                patch.object(cleanup.Cleanup, "run", side_effect=AssertionError("mutation run")) as run,
                patch.object(cleanup.Cleanup, "remove", side_effect=AssertionError("remove")) as remove,
                patch.object(cleanup.os, "unlink", side_effect=AssertionError("unlink")) as unlink,
                patch.object(cleanup.os, "rmdir", side_effect=AssertionError("rmdir")) as rmdir,
                redirect_stdout(output),
            ):
                cleanup.main(plan)
            events = [
                json.loads(line.removeprefix(cleanup.PREFIX)) for line in output.getvalue().splitlines()
            ]
            self.assertEqual([e["event"] for e in events], ["quota_before", "consumers", "admitted", "final"])
            validator = runner.Events(plan)
            for event in events:
                validator.accept(event)
            self.assertIsNotNone(validator.final)
            self.assertEqual(events[-1]["status"], "admitted_read_only")
            self.assertEqual(events[-1]["mutations"], 0)
            self.assertIs(events[-1]["mutation_attempted"], False)
            for forbidden in (run, remove, unlink, rmdir):
                forbidden.assert_not_called()
            self.assertTrue(all((root / "output.bin").read_bytes() == b"inert output" for root in roots))
            self.assertEqual((adjacent / "keep").read_bytes(), b"adjacent asset")

    def test_diagnostic_proc_denials_report_only_bounded_probe_context(self):
        from scripts.slurm import pace_soccer_cleanup as cleanup

        actual_consumers = cleanup.consumers_clear
        for probe, stage, classified in (
            ("proc_scan", "before_snapshot", False),
            ("status_read", "before_snapshot", False),
            ("stat_read", "before_snapshot", True),
            ("cmdline_read", "consumers", True),
            ("cwd_stat", "consumers", True),
            ("root_stat", "consumers", True),
            ("exe_stat", "consumers", True),
            ("fd_scan", "consumers", True),
            ("fd_stat", "consumers", True),
            ("maps_read", "consumers", True),
            ("status_read", "after_snapshot", False),
        ):
            with self.subTest(probe=probe, stage=stage), self.fixture() as (_, plan, roots, adjacent):
                plan["mode"] = "diagnose"
                snapshots = 0

                def deny(label, probe=probe):
                    if label == probe:
                        raise PermissionError(
                            13, "private exception and authentication text", "/private/target"
                        )

                def fd_stat(**kwargs):
                    deny("fd_stat")
                    return SimpleNamespace(st_dev=2, st_ino=88)

                @contextmanager
                def scan(path):
                    if str(path) == "/proc":
                        deny("proc_scan")
                        yield [SimpleNamespace(name="123")]
                    else:
                        self.assertEqual(str(path), "/proc/123/fd")
                        deny("fd_scan")
                        yield [SimpleNamespace(stat=fd_stat)]

                def contents(path, maximum, stage=stage):
                    nonlocal snapshots
                    if path.name == "status":
                        snapshots += 1
                        if stage != "after_snapshot" or snapshots == 2:
                            deny("status_read")
                        return b"Uid:\t" + b"\t".join([str(os.getuid()).encode()] * 4) + b"\n"
                    deny(path.name + "_read")
                    if path.name == "stat":
                        return b"123 (inert) S " + b"0 " * 18 + b"100"
                    return b""

                def path_stat(path, **kwargs):
                    deny(path.name + "_stat")
                    return SimpleNamespace(st_dev=2, st_ino=88)

                def consumers(inodes, check):
                    with (
                        patch.object(cleanup.os, "scandir", side_effect=scan),
                        patch.object(cleanup, "read_proc", side_effect=contents),
                        patch.object(Path, "stat", path_stat),
                    ):
                        return actual_consumers(inodes, check)

                events: list[dict[str, Any]] = []
                with (
                    patch.object(cleanup, "consumers_clear", side_effect=consumers),
                    patch.object(cleanup.os, "unlink", side_effect=AssertionError("unlink")) as unlink,
                    patch.object(cleanup.os, "rmdir", side_effect=AssertionError("rmdir")) as rmdir,
                ):
                    cleanup.Cleanup(plan, events.append).diagnose()
                self.assertEqual([e["event"] for e in events], ["quota_before", "final"])
                self.assertEqual(events[-1]["status"], "refused")
                self.assertEqual(events[-1]["reason"], "proc_permission_denied")
                self.assertEqual(
                    events[-1]["proc_denial"],
                    {
                        "probe": probe,
                        "snapshot_stage": stage,
                        "pid": 0 if probe == "proc_scan" else 123,
                        "errno": 13,
                        "uid_classified": classified,
                    },
                )
                self.assertLess(len(json.dumps(events[-1])), 400)
                self.assertNotIn("private", json.dumps(events))
                self.assertEqual(events[-1]["mutations"], 0)
                self.assertIs(events[-1]["mutation_attempted"], False)
                unlink.assert_not_called()
                rmdir.assert_not_called()
                self.assertTrue(all((root / "output.bin").exists() for root in roots))

    def test_diagnostic_other_admission_errors_still_refuse_without_exception_content(self):
        with self.fixture() as (cleanup, plan, roots, adjacent):
            plan["mode"] = "diagnose"
            for error in (OSError(5, "private error text"), ValueError("private value text")):
                events: list[dict[str, Any]] = []
                with patch.object(cleanup, "consumers_clear", side_effect=error):
                    cleanup.Cleanup(plan, events.append).diagnose()
                self.assertEqual(events[-1]["status"], "refused")
                self.assertEqual(events[-1]["reason"], type(error).__name__)
                self.assertNotIn("private", json.dumps(events))
                self.assertTrue(all(root.exists() for root in roots))

    @unittest.skipUnless(sys.platform == "linux", "Actual Linux O_PATH and proc mount identities required")
    def test_actual_linux_descriptor_deletion_fixture(self):
        with self.fixture(native=True) as (cleanup, plan, roots, adjacent):
            events = self.run_fixture(cleanup, plan)
            self.assertEqual(events[-1]["status"], "removed")
            self.assertTrue(all(not root.exists() for root in roots))
            self.assertTrue((adjacent / "keep").is_file())

    def test_changed_new_missing_source_or_root_refuses_all_mutation(self):
        for change in ("changed", "new", "missing", "root"):
            with self.subTest(change=change), self.fixture() as (cleanup, plan, roots, adjacent):
                if change == "changed":
                    (roots[-1] / "scripts/run.py").write_text("changed source\n")
                elif change == "new":
                    (roots[-1] / "scripts/new.py").write_text("new source\n")
                elif change == "missing":
                    (roots[-1] / "scripts/run.py").unlink()
                else:
                    plan["roots"][-1]["identity"]["inode"] += 1
                events = self.run_fixture(cleanup, plan)
                self.assertEqual(events[-1]["status"], "refused")
                self.assertTrue(all(root.exists() for root in roots))
                self.assertTrue((adjacent / "keep").exists())

    def test_symlink_mount_owner_and_incomplete_admission_fail_closed(self):
        for failure in ("symlink", "mount", "owner", "consumer", "queue", "quota"):
            with (
                self.subTest(failure=failure),
                self.fixture() as (cleanup, plan, roots, adjacent),
                ExitStack() as stack,
            ):
                if failure == "symlink":
                    (roots[-1] / "alias").symlink_to(adjacent, target_is_directory=True)
                    plan["roots"][-1]["identity"] = storage_remote.identity(roots[-1].stat())
                elif failure == "mount":
                    stack.enter_context(patch.object(storage_remote, "mount_id", side_effect=[1, 2]))
                elif failure == "owner":
                    (roots[-1] / "output.bin").chmod(0o666)
                elif failure == "consumer":
                    stack.enter_context(
                        patch.object(cleanup, "consumers_clear", side_effect=cleanup.Refused("consumer"))
                    )
                elif failure == "queue":
                    stack.enter_context(
                        patch.object(cleanup, "queue_clear", side_effect=cleanup.Refused("queue"))
                    )
                else:
                    stack.enter_context(
                        patch.object(
                            storage_remote,
                            "native_quota",
                            return_value={
                                name: {"status": "timeout"} for name in ("version", "user", "root_group")
                            },
                        )
                    )
                events = self.run_fixture(cleanup, plan)
                self.assertEqual(events[-1]["status"], "refused")
                self.assertTrue(all(root.exists() for root in roots))
                self.assertEqual((adjacent / "keep").read_bytes(), b"adjacent asset")

    def test_first_unlink_error_is_partial_even_without_confirmed_count(self):
        with self.fixture() as (cleanup, plan, roots, adjacent):
            with patch.object(cleanup.os, "unlink", side_effect=OSError("inert I/O failure")):
                events = self.run_fixture(cleanup, plan)
            self.assertEqual(events[-1]["status"], "partial")
            self.assertEqual(events[-1]["mutations"], 0)
            self.assertTrue(events[-1]["mutation_attempted"])
            self.assertTrue(all(root.exists() for root in roots))

    def test_partial_deletion_stops_without_touching_later_roots(self):
        with self.fixture() as (cleanup, plan, roots, adjacent):
            unlink = os.unlink
            calls = 0

            def failing(name, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("inert unlink failure")
                unlink(name, **kwargs)

            with patch.object(cleanup.os, "unlink", side_effect=failing):
                events = self.run_fixture(cleanup, plan)
            self.assertEqual(events[-1]["status"], "partial")
            self.assertGreaterEqual(events[-1]["mutations"], 1)
            self.assertLess(events[-1]["mutations"], 4)
            self.assertEqual((roots[1] / "output.bin").read_bytes(), b"inert output")
            self.assertTrue((adjacent / "keep").exists())

    def test_directory_replacement_during_recursion_preserves_moved_tree(self):
        from scripts.slurm.pace_soccer_cleanup import Cleanup

        with self.fixture() as (cleanup, plan, roots, adjacent):
            events: list[dict[str, Any]] = []

            class Replaced(Cleanup):
                changed = False

                def remove(self, fd, prefix, tree, mount):
                    if prefix == "scripts/" and not self.changed:
                        self.changed = True
                        (roots[0] / "scripts").rename(adjacent / "moved")
                        (roots[0] / "scripts").mkdir()
                        (roots[0] / "scripts/keep").write_bytes(b"replacement")
                    return super().remove(fd, prefix, tree, mount)

            Replaced(plan, events.append).run()
            self.assertIn(events[-1]["status"], {"refused", "partial"})
            self.assertEqual(events[-1]["reason"], "active_directory_replaced")
            self.assertTrue((adjacent / "moved/run.py").exists())
            self.assertEqual((roots[0] / "scripts/keep").read_bytes(), b"replacement")
            self.assertTrue((roots[1] / "scripts/run.py").exists())

    def test_proc_consumers_cmdline_fds_maps_and_unknown_are_vetoes(self):
        from scripts.slurm import pace_soccer_cleanup as cleanup

        @contextmanager
        def descriptors(path):
            yield [SimpleNamespace(stat=lambda **kwargs: SimpleNamespace(st_dev=1, st_ino=77))]

        @contextmanager
        def empty(path):
            yield []

        for kind in ("command", "cwd", "fd", "maps", "unknown", "race"):
            with self.subTest(kind=kind), ExitStack() as stack:
                process_sets = (
                    [{123: b"same"}, {123: b"different"}] if kind == "race" else [{123: b"same"}] * 2
                )
                stack.enter_context(patch.object(cleanup, "own_processes", side_effect=process_sets))
                stack.enter_context(
                    patch.object(cleanup.os, "scandir", side_effect=descriptors if kind == "fd" else empty)
                )
                if kind == "unknown":
                    stack.enter_context(
                        patch.object(Path, "stat", side_effect=PermissionError("inert proc denial"))
                    )
                else:
                    info = SimpleNamespace(
                        st_dev=1 if kind == "cwd" else 2, st_ino=77 if kind == "cwd" else 88
                    )
                    stack.enter_context(patch.object(Path, "stat", return_value=info))

                def contents(path, maximum, kind=kind):
                    if path.name == "cmdline":
                        return str(cleanup.ROOTS[0]).encode() if kind == "command" else b"python\x00"
                    return b"100-200 r--p 0 00:01 77 /mapped\n" if kind == "maps" else b""

                stack.enter_context(patch.object(cleanup, "read_proc", side_effect=contents))
                with self.assertRaises((cleanup.Refused, PermissionError)):
                    cleanup.consumers_clear({(1, 77)}, lambda: None)

    @contextmanager
    def attested_proc_fixture(self, *, denied="cwd_stat", conflict=None, error=None, race=False):
        from scripts.slurm import pace_soccer_cleanup as cleanup

        def probe(label, pid):
            if label == denied and pid == 123:
                raise error if error is not None else PermissionError(13, "private detail", "/private")

        def information(label, pid):
            probe(label, pid)
            matched = conflict == label and pid == 124
            return SimpleNamespace(st_dev=1 if matched else 2, st_ino=77 if matched else 88)

        @contextmanager
        def descriptors(path):
            pid = int(path.parts[2])
            probe("fd_scan", pid)
            yield [SimpleNamespace(stat=lambda **kwargs: information("fd_stat", pid))]

        def path_stat(path, **kwargs):
            return information(path.name + "_stat", int(path.parts[2]))

        def contents(path, maximum):
            pid = int(path.parts[2])
            probe(path.name + "_read", pid)
            if path.name == "cmdline":
                return str(cleanup.ROOTS[0]).encode() if conflict == "cmdline_read" and pid == 124 else b""
            return b"100-200 r--p 0 00:01 77 /mapped\n" if conflict == "maps_read" and pid == 124 else b""

        before = {123: b"first", 124: b"second"}
        after = {123: b"reused", 124: b"second"} if race else before
        with (
            patch.object(cleanup, "own_processes", side_effect=[before, after]),
            patch.object(cleanup.os, "scandir", side_effect=descriptors),
            patch.object(cleanup, "read_proc", side_effect=contents),
            patch.object(Path, "stat", path_stat),
        ):
            yield cleanup

    def test_owner_attestation_records_permission_denials_without_claiming_complete(self):
        from scripts.slurm import pace_soccer_cleanup as cleanup
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        for probe in sorted(cleanup.CONSUMER_PROBES):
            with self.subTest(probe=probe), self.attested_proc_fixture(denied=probe):
                observation = cleanup.consumers_clear({(1, 77)}, lambda: None, owner_attested_idle=True)
            expected = {
                "probe": probe,
                "snapshot_stage": "consumers",
                "pid": 123,
                "errno": 13,
                "uid_classified": True,
            }
            self.assertEqual(observation["status"], "incomplete")
            self.assertEqual(observation["policy"], "owner_attested_idle")
            self.assertEqual(observation["permission_denials"], [expected])
            self.assertEqual(observation["own_processes"], 2)
            self.assertNotIn("private", json.dumps(observation))
            runner.Events.accept_denials(observation["permission_denials"])
            with self.subTest(strict_probe=probe), self.attested_proc_fixture(denied=probe):
                with self.assertRaisesRegex(cleanup.ProcDenied, "proc_permission_denied"):
                    cleanup.consumers_clear({(1, 77)}, lambda: None)

    def test_attested_permission_gap_never_hides_later_observed_consumer(self):
        for conflict in ("cmdline_read", "cwd_stat", "root_stat", "exe_stat", "fd_stat", "maps_read"):
            with self.subTest(conflict=conflict), self.attested_proc_fixture(conflict=conflict) as cleanup:
                denials: list[dict[str, Any]] = []
                with self.assertRaisesRegex(cleanup.Refused, "login_.*consumer"):
                    cleanup.consumers_clear(
                        {(1, 77)}, lambda: None, owner_attested_idle=True, permission_denials=denials
                    )
                self.assertEqual(len(denials), 1)

    def test_attestation_preserves_nonpermission_identity_and_bound_vetoes(self):
        from scripts.slurm import pace_soccer_cleanup as cleanup

        for error in (OSError(5, "I/O error"), FileNotFoundError(2, "process vanished")):
            with self.subTest(error=type(error)), self.attested_proc_fixture(error=error):
                with self.assertRaises(type(error)):
                    cleanup.consumers_clear({(1, 77)}, lambda: None, owner_attested_idle=True)
        with self.attested_proc_fixture(race=True):
            with self.assertRaisesRegex(cleanup.Refused, "proc_set_changed"):
                cleanup.consumers_clear({(1, 77)}, lambda: None, owner_attested_idle=True)
        for probe, classified in (("status_read", False), ("stat_read", True)):
            denied = cleanup.ProcDenied(probe, "before_snapshot", 123, classified, PermissionError(13, "x"))
            with patch.object(cleanup, "own_processes", side_effect=denied):
                with self.assertRaises(cleanup.ProcDenied):
                    cleanup.consumers_clear({(1, 77)}, lambda: None, owner_attested_idle=True)
        with self.attested_proc_fixture(), patch.dict(cleanup.LIMITS, permission_denials=0):
            with self.assertRaisesRegex(cleanup.Refused, "proc_denial_limit"):
                cleanup.consumers_clear({(1, 77)}, lambda: None, owner_attested_idle=True)

    def test_attested_cleanup_records_incomplete_observation_and_preserves_removal_boundary(self):
        from scripts.slurm import pace_soccer_cleanup as cleanup
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        actual_consumers = cleanup.consumers_clear
        for failure in (None, "consumer", "unlink"):
            with self.subTest(failure=failure), self.fixture() as (_, plan, roots, adjacent):
                plan.update(mode=cleanup.ATTESTED_MODE, owner_attested_idle=True)

                def consumers(inodes, check, failure=failure, **kwargs):
                    with self.attested_proc_fixture(
                        conflict="cmdline_read" if failure == "consumer" else None
                    ):
                        return actual_consumers(inodes, check, **kwargs)

                output = io.StringIO()
                with ExitStack() as stack:
                    stack.enter_context(patch.object(cleanup, "consumers_clear", side_effect=consumers))
                    stack.enter_context(patch.object(cleanup.platform, "system", return_value="Linux"))
                    stack.enter_context(
                        patch.object(
                            cleanup.pwd, "getpwuid", return_value=SimpleNamespace(pw_name="fbrunner3")
                        )
                    )
                    stack.enter_context(patch.object(cleanup.signal, "signal"))
                    stack.enter_context(patch.object(cleanup.signal, "alarm"))
                    if failure == "unlink":
                        stack.enter_context(
                            patch.object(cleanup.os, "unlink", side_effect=OSError(5, "inert failure"))
                        )
                    stack.enter_context(redirect_stdout(output))
                    cleanup.main(plan)
                events = [
                    json.loads(line.removeprefix(cleanup.PREFIX)) for line in output.getvalue().splitlines()
                ]
                validator = runner.Events(plan)
                for event in events:
                    self.assertIs(event["owner_attested_idle"], True)
                    validator.accept(event)
                final = events[-1]
                self.assertEqual(
                    final["status"], {None: "removed", "consumer": "refused", "unlink": "partial"}[failure]
                )
                if failure:
                    self.assertEqual(len(final["incomplete_consumer_permission_denials"]), 1)
                    self.assertEqual(final["mutations"], 0)
                    self.assertIs(final["mutation_attempted"], failure == "unlink")
                    self.assertTrue(all(root.exists() for root in roots))
                else:
                    self.assertTrue(all(not root.exists() for root in roots))
                if failure != "consumer":
                    observation = next(
                        event["observation"] for event in events if event["event"] == "consumers"
                    )
                    self.assertEqual(observation["status"], "incomplete")
                self.assertEqual((adjacent / "keep").read_bytes(), b"adjacent asset")

    @unittest.skipUnless(sys.platform == "linux", "Actual Linux proc descriptors required")
    def test_actual_linux_process_holding_descriptor_is_detected(self):
        from scripts.slurm import pace_soccer_cleanup as cleanup

        with tempfile.TemporaryFile() as stream:
            child = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(10)"], pass_fds=(stream.fileno(),)
            )
            try:
                info = os.fstat(stream.fileno())
                with patch.object(cleanup, "own_processes", return_value={child.pid: b"fixture"}):
                    with self.assertRaisesRegex(cleanup.Refused, "login_fd_consumer"):
                        cleanup.consumers_clear({(info.st_dev, info.st_ino)}, lambda: None)
            finally:
                child.terminate()
                child.wait(timeout=2)

    def test_runner_receipt_survives_truncated_session_and_refuses_overwrite(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        with self.fixture() as (cleanup, plan, roots, adjacent):
            path = adjacent / "receipt.jsonl"
            receipt = runner.Receipt(path)
            receipt.record({"kind": "dispatch", "status": "unknown_until_completion"})
            event = {
                "mode": "cleanup",
                "operation": plan["operation"],
                "sequence": 1,
                "event": "quota_before",
                "quota": {},
            }
            command = [
                sys.executable,
                "-c",
                "import sys; print(" + repr(cleanup.PREFIX + json.dumps(event)) + ");sys.exit(1)",
            ]
            process = subprocess.Popen(command, stdout=subprocess.PIPE)
            try:
                with self.assertRaisesRegex(ValueError, "outcome unknown"):
                    runner.read_session(process, receipt, plan, io.BytesIO())
            finally:
                assert process.stdout is not None
                process.stdout.close()
                receipt.close()
            retained = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual([e["kind"] for e in retained], ["dispatch", "remote_event"])
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                runner.Receipt(path)

    def test_event_binding_and_premature_or_duplicate_completion_refused(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        with self.fixture() as (cleanup, plan, roots, adjacent):
            for event in (
                {"event": "final", "status": "removed", "mutations": 1},
                {"event": "quota_before", "operation": "different"},
                {"event": "quota_before", "sequence": 2},
            ):
                with self.assertRaises(ValueError):
                    runner.Events(plan).accept(
                        {"mode": "cleanup", "operation": plan["operation"], "sequence": 1, **event}
                    )
            events = runner.Events(plan)
            final = {
                "mode": "cleanup",
                "operation": plan["operation"],
                "sequence": 1,
                "event": "final",
                "status": "refused",
                "mutations": 0,
            }
            events.accept(final)
            with self.assertRaises(ValueError):
                events.accept(final)

    def test_diagnostic_events_reject_mutation_and_premature_or_unbound_admission(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        with self.fixture() as (cleanup, plan, roots, adjacent):
            plan["mode"] = "diagnose"

            def accept(validator, event):
                validator.accept(
                    {
                        "operation": plan["operation"],
                        "mode": "diagnose",
                        "sequence": validator.sequence + 1,
                        **event,
                    }
                )

            final = {
                "event": "final",
                "status": "admitted_read_only",
                "mutations": 0,
                "mutation_attempted": False,
                "phase": "admission",
            }
            for event in (
                final,
                {"event": "admitted"},
                {"event": "consumers"},
                {"event": "quota_before", "mode": "cleanup"},
                {"event": "quota_before", "mutations": 1},
                {"event": "quota_before", "mutation_attempted": True},
            ):
                with self.subTest(event=event), self.assertRaises(ValueError):
                    accept(runner.Events(plan), event)
            for name in (
                "mutation_started",
                "root_started",
                "root_removed",
                "progress",
                "roots_absent",
                "quota_after",
            ):
                validator = runner.Events(plan)
                for name_before in ("quota_before", "consumers", "admitted"):
                    accept(validator, {"event": name_before})
                with self.subTest(event=name), self.assertRaises(ValueError):
                    accept(validator, {"event": name, "root": str(roots[0]), "mutations": 0})
            for change in (
                {"mutations": 1},
                {"mutations": False},
                {"mutation_attempted": True},
                {"mutation_attempted": None},
                {"status": "removed"},
                {"status": "partial"},
                {"phase": "mutation"},
            ):
                validator = runner.Events(plan)
                for name in ("quota_before", "consumers", "admitted"):
                    accept(validator, {"event": name})
                with self.subTest(change=change), self.assertRaises(ValueError):
                    accept(validator, {**final, **change})
            validator = runner.Events(plan)
            accept(validator, {**final, "status": "refused"})
            self.assertIsNotNone(validator.final)

    def test_runner_records_unknown_on_failed_dispatch_without_retry(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        with self.fixture() as (cleanup, plan, roots, adjacent):
            receipt = adjacent / "failed.jsonl"
            with (
                patch.object(runner.sys.stdin, "isatty", return_value=True),
                patch.object(runner, "prepare", return_value=plan),
                patch.object(runner, "payload", return_value="inert fixture"),
                patch.object(
                    runner.transport, "command", return_value=[sys.executable, "-c", "raise SystemExit(1)"]
                ) as command,
                patch.object(runner.sys, "stdout", SimpleNamespace(buffer=io.BytesIO())),
            ):
                with self.assertRaisesRegex(ValueError, "outcome unknown"):
                    runner.execute(receipt, runner.code_digest())
            rows = [json.loads(line) for line in receipt.read_text().splitlines()]
            self.assertEqual([row["kind"] for row in rows], ["prepared", "dispatch", "outcome"])
            self.assertEqual(rows[-1]["status"], "unknown")
            self.assertFalse(rows[-1]["automatic_retry"])
            self.assertTrue(all(datetime.fromisoformat(row["recorded_utc"]).tzinfo for row in rows))
            command.assert_called_once()

    def test_diagnostic_cli_requires_exclusive_mode_and_manual_gates(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        common = ["--quiet-window", "--reviewed-code-sha256", "fixture-digest", "--receipt", "/fixture.jsonl"]
        for arguments in (
            ["--execute", "--diagnose", *common],
            ["--diagnose"],
            ["--diagnose", *common[1:]],
            ["--diagnose", "--print-code-sha256", *common],
            ["--diagnose", "--owner-attested-idle", *common],
            ["--owner-attested-idle", *common],
            ["--print-code-sha256", "--owner-attested-idle"],
        ):
            with (
                self.subTest(arguments=arguments),
                patch.object(sys, "argv", ["runner", *arguments]),
                patch.object(sys, "stderr", io.StringIO()),
                patch.object(runner, "execute") as execute,
                self.assertRaises(SystemExit),
            ):
                runner.main()
            execute.assert_not_called()
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["runner", "--diagnose", *common]),
            patch.object(runner, "execute", return_value="admitted_read_only") as execute,
            redirect_stdout(output),
        ):
            runner.main()
        execute.assert_called_once_with(Path("/fixture.jsonl"), "fixture-digest", mode="diagnose")
        self.assertEqual(output.getvalue(), "Diagnostic outcome: admitted_read_only\n")
        with (
            patch.object(sys, "argv", ["runner", "--execute", "--owner-attested-idle", *common]),
            patch.object(runner, "execute", return_value="refused") as execute,
            redirect_stdout(io.StringIO()),
        ):
            runner.main()
        execute.assert_called_once_with(
            Path("/fixture.jsonl"), "fixture-digest", mode="cleanup-owner-attested"
        )
        for terminal, digest in ((False, runner.code_digest()), (True, "wrong-digest")):
            with (
                self.subTest(terminal=terminal),
                patch.object(runner.sys.stdin, "isatty", return_value=terminal),
                patch.object(runner, "prepare") as prepare,
                patch.object(runner.subprocess, "Popen") as popen,
                self.assertRaisesRegex(ValueError, "Manual terminal and exact reviewed"),
            ):
                runner.execute(Path("/fixture.jsonl"), digest, mode="diagnose")
            prepare.assert_not_called()
            popen.assert_not_called()

    def test_attested_plan_and_event_binding_cannot_upgrade_unknown_evidence(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        with self.fixture() as (cleanup, plan, roots, adjacent):
            attested = {**plan, "mode": cleanup.ATTESTED_MODE, "owner_attested_idle": True}
            for changed in (
                {**attested, "owner_attested_idle": False},
                {**attested, "owner_attested_idle": 1},
                {k: v for k, v in attested.items() if k != "owner_attested_idle"},
                {**plan, "owner_attested_idle": True},
                {**attested, "mode": "diagnose"},
            ):
                with self.subTest(changed=changed["mode"]), self.assertRaises(ValueError):
                    cleanup.validate_plan(changed)
                with (
                    patch.object(runner.sys.stdin, "isatty", return_value=True),
                    patch.object(runner, "prepare", return_value=changed),
                    patch.object(runner.subprocess, "Popen") as popen,
                    self.assertRaises(ValueError),
                ):
                    runner.execute(adjacent / "unused.jsonl", runner.code_digest(), mode=changed["mode"])
                popen.assert_not_called()
                self.assertFalse((adjacent / "unused.jsonl").exists())

            def event(validator, **values):
                return {
                    "operation": attested["operation"],
                    "mode": attested["mode"],
                    "owner_attested_idle": True,
                    "sequence": validator.sequence + 1,
                    **values,
                }

            for value in (False, 1, None, "true"):
                validator = runner.Events(attested)
                with self.subTest(attestation=value), self.assertRaises(ValueError):
                    validator.accept(event(validator, event="quota_before", owner_attested_idle=value))
            validator = runner.Events(attested)
            missing = event(validator, event="quota_before")
            del missing["owner_attested_idle"]
            with self.assertRaises(ValueError):
                validator.accept(missing)
            with self.assertRaises(ValueError):
                runner.Events(plan).accept({**missing, "mode": "cleanup", "owner_attested_idle": True})

            denial = {
                "probe": "cwd_stat",
                "snapshot_stage": "consumers",
                "pid": 123,
                "errno": 13,
                "uid_classified": True,
            }
            observation = {
                "own_processes": 1,
                "fds": 0,
                "scope": "execution_login_host_only",
                "status": "incomplete",
                "policy": "owner_attested_idle",
                "permission_denials": [denial],
            }
            for change in (
                {"status": "complete"},
                {"policy": "clear"},
                {"permission_denials": [{**denial, "uid_classified": False}]},
                {"permission_denials": [{**denial, "probe": "status_read"}]},
                {"permission_denials": [{**denial, "snapshot_stage": "before_snapshot"}]},
                {"permission_denials": [denial] * (cleanup.LIMITS["permission_denials"] + 1)},
            ):
                validator = runner.Events(attested)
                validator.accept(event(validator, event="quota_before"))
                with self.subTest(change=change), self.assertRaises(ValueError):
                    validator.accept(
                        event(validator, event="consumers", observation={**observation, **change})
                    )
            validator = runner.Events(attested)
            validator.accept(event(validator, event="quota_before"))
            validator.accept(event(validator, event="consumers", observation=observation))
            validator.accept(event(validator, event="admitted"))
            validator.accept(event(validator, event="mutation_started"))

    def test_attested_payload_and_exclusive_receipt_bind_explicit_owner_attestation(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        with self.fixture() as (cleanup, plan, roots, adjacent):
            plan.update(mode=cleanup.ATTESTED_MODE, owner_attested_idle=True)
            source = runner.payload(plan, runner.code_hashes())
            final_call: Any = ast.parse(source).body[-1]
            encoded_plan = final_call.value.args[0].args[0].args[0].value
            self.assertEqual(json.loads(base64.b64decode(encoded_plan)), plan)
            receipt = adjacent / "attested.jsonl"
            with (
                patch.object(runner.sys.stdin, "isatty", return_value=True),
                patch.object(runner, "prepare", return_value=plan),
                patch.object(runner, "payload", return_value="inert fixture"),
                patch.object(
                    runner.subprocess, "Popen", side_effect=OSError("inert dispatch failure")
                ) as popen,
            ):
                with self.assertRaises(OSError):
                    runner.execute(receipt, runner.code_digest(), mode=cleanup.ATTESTED_MODE)
                popen.assert_called_once()
                popen.reset_mock()
                with self.assertRaises(FileExistsError):
                    runner.execute(receipt, runner.code_digest(), mode=cleanup.ATTESTED_MODE)
                popen.assert_not_called()
            rows = [json.loads(line) for line in receipt.read_text().splitlines()]
            self.assertEqual([row["kind"] for row in rows], ["prepared", "dispatch", "outcome"])
            self.assertTrue(
                all(
                    row["mode"] == cleanup.ATTESTED_MODE and row["owner_attested_idle"] is True
                    for row in rows
                )
            )
            self.assertEqual(rows[-1]["status"], "unknown")

    def test_diagnostic_receipt_and_payload_bind_mode_with_fresh_receipt(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        with self.fixture() as (cleanup, plan, roots, adjacent):
            plan["mode"] = "diagnose"
            source = runner.payload(plan, runner.code_hashes())
            payload_tree = ast.parse(source)
            final_call: Any = payload_tree.body[-1]
            encoded_plan = final_call.value.args[0].args[0].args[0].value
            self.assertEqual(json.loads(base64.b64decode(encoded_plan)), plan)
            receipt = adjacent / "diagnostic.jsonl"
            with (
                patch.object(runner.sys.stdin, "isatty", return_value=True),
                patch.object(runner, "prepare", return_value=plan) as prepare,
                patch.object(runner, "payload", return_value="inert fixture"),
                patch.object(
                    runner.subprocess, "Popen", side_effect=OSError("inert dispatch failure")
                ) as popen,
            ):
                with self.assertRaises(OSError):
                    runner.execute(receipt, runner.code_digest(), mode="diagnose")
                prepare.assert_called_once_with("diagnose")
                popen.assert_called_once()
                popen.reset_mock()
                with self.assertRaises(FileExistsError):
                    runner.execute(receipt, runner.code_digest(), mode="diagnose")
                popen.assert_not_called()
            rows = [json.loads(line) for line in receipt.read_text().splitlines()]
            self.assertEqual([row["kind"] for row in rows], ["prepared", "dispatch", "outcome"])
            self.assertTrue(all(row["mode"] == "diagnose" for row in rows))
            self.assertEqual(rows[0]["operation"], plan["operation"])
            self.assertEqual(rows[-1]["status"], "unknown")

    def test_receipt_short_writes_are_completed_and_zero_write_fails(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        class ShortStream(io.BytesIO):
            def write(self, raw):
                return super().write(raw[:7])

            def fileno(self):
                return 0

        receipt: Any = object.__new__(runner.Receipt)
        stream = ShortStream()
        receipt.stream = stream
        with patch.object(runner.os, "fsync"):
            receipt.record({"kind": "fixture", "status": "unknown"})
        self.assertEqual(json.loads(stream.getvalue())["status"], "unknown")
        with patch.object(stream, "write", return_value=0):
            with self.assertRaisesRegex(OSError, "Incomplete cleanup receipt"):
                receipt.record({"kind": "fixture"})

    def test_after_quota_failure_does_not_claim_capacity_or_undo_deletion(self):
        with self.fixture() as (cleanup, plan, roots, adjacent):
            good = {name: {"status": "ok"} for name in ("version", "user", "root_group")}
            failed = {name: {"status": "timeout"} for name in ("version", "user", "root_group")}
            with patch.object(storage_remote, "native_quota", side_effect=[good, failed]):
                events = self.run_fixture(cleanup, plan)
            self.assertEqual(events[-1]["status"], "removed")
            self.assertEqual(events[-2], {"event": "quota_after", "quota": failed})
            self.assertTrue(all(not root.exists() for root in roots))

    def test_payload_binds_captured_component_hashes(self):
        from scripts.slurm import pace_soccer_cleanup_runner as runner

        with self.fixture() as (cleanup, plan, roots, adjacent):
            hashes = runner.code_hashes()
            source = runner.payload(plan, hashes)
            compile(source, "inert-cleanup-payload", "exec")
            self.assertLess(len(runner.transport.command(source)[-1].encode()), 120000)
            hashes["pace_soccer_cleanup.py"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "changed since reviewed"):
                runner.payload(plan, hashes)


class HomeAssessmentTests(unittest.TestCase):
    @contextmanager
    def fixture(
        self,
        *,
        quota_status="ok",
        quota_output="Disk quotas for user fbrunner3 (uid 3030262):\nFilesystem blocks quota limit grace files quota limit grace\n/home/hice1 12 1024 2048 3 100 200\n",
        tools_available=True,
    ):
        """Only inert local directories and kernel-metadata byte fixtures are observed."""
        with tempfile.TemporaryDirectory() as temporary:
            parent = Path(temporary)
            fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
            real_identity = storage_remote.identity

            def identity(info):
                result = real_identity(info)
                result["uid"] = storage_remote.UID
                return result

            info = identity(os.fstat(fd))
            chain = [(fd, "", info)]
            line = f"42 1 {followup.linux_device(info['device'])} / /home/hice1 rw,nosuid - nfs4 server:/home rw,vers=4.1\n"
            fdtext = b"pos:\t0\nflags:\t02300000\nmnt_id:\t42\n"
            commands = []

            def proc_open(path, mode):
                self.assertEqual(mode, "rb")
                if path == "/proc/self/mountinfo":
                    return io.BytesIO(line.encode())
                self.assertEqual(path, f"/proc/self/fdinfo/{fd}")
                return io.BytesIO(fdtext)

            def trusted(path):
                self.assertIn(path, home_remote.QUOTA_CANDIDATES)
                executable = {**info, "uid": 0, "mode": stat.S_IFREG | 0o755}
                return {
                    "path": path,
                    "resolved": path if tools_available else None,
                    "identity": executable if tools_available else None,
                    "trusted": tools_available,
                }

            def command(argv, seconds):
                # The collector must retain its parent descriptor across both observations.
                self.assertEqual(os.fstat(fd).st_ino, info["inode"])
                commands.append(argv)
                text = "quota-tools 4.09\n" if "--version" in argv else quota_output
                status = "ok" if "--version" in argv else quota_status
                if not argv:
                    text, status = "", "unavailable"
                now = storage_remote.timestamp()
                return {
                    "argv": argv,
                    "timeout_seconds": seconds,
                    "status": status,
                    "exit": None if not argv else (0 if status == "ok" else -9),
                    "stdout": text,
                    "stdout_sha256": storage_remote.digest(text.encode()),
                    "retained_bytes": len(text.encode()),
                    "started_utc": now,
                    "finished_utc": now,
                }

            try:
                with (
                    patch.object(
                        storage_remote,
                        "open_chain",
                        side_effect=lambda path: (
                            chain if path == home_remote.PARENT else self.fail("Unexpected home path")
                        ),
                    ),
                    patch.object(storage_remote, "identity", side_effect=identity),
                    patch.object(storage_remote, "close_chain"),
                    patch.object(storage_remote, "trusted_tool", side_effect=trusted),
                    patch.object(storage_remote, "command", side_effect=command),
                    patch.object(home_remote, "open", side_effect=proc_open, create=True),
                    patch.object(home_remote.platform, "system", return_value="Linux"),
                    patch.object(home_remote.os, "getuid", return_value=storage_remote.UID),
                    patch.object(
                        home_remote.pwd, "getpwuid", return_value=SimpleNamespace(pw_name="fbrunner3")
                    ),
                    patch.object(home_remote.platform, "node", return_value="login-fixture"),
                ):
                    yield parent, fd, commands
            finally:
                os.close(fd)

    def metadata(self):
        with self.fixture():
            result = home_remote.collect()
        home_validation.validate_metadata(result)
        return result

    def test_fixed_read_only_collector_preserves_exact_mount_and_raw_capacity(self):
        with self.fixture() as (parent, fd, commands):
            # Compare one capacity snapshot: unrelated disk activity can change a later read.
            raw = os.fstatvfs(fd)
            # These functions would expose content, enumerate children or mutate the fixture.
            with (
                patch.object(home_remote.os, "fstatvfs", return_value=raw) as capacity,
                patch.object(home_remote.os, "scandir", side_effect=AssertionError("No walks")),
                patch.object(Path, "read_bytes", side_effect=AssertionError("No content reads")),
                patch.object(home_remote.os, "mkdir", side_effect=AssertionError("No writes")),
                patch.object(home_remote.os, "unlink", side_effect=AssertionError("No writes")),
            ):
                result = home_remote.collect()
            capacity.assert_called_once_with(fd)
            self.assertEqual(list(parent.iterdir()), [])
        home_validation.validate_metadata(result)
        self.assertEqual(result["home"]["status"], "ok")
        self.assertEqual(result["home"]["statvfs"]["available_bytes"], raw.f_bavail * raw.f_frsize)
        self.assertEqual(result["home"]["statvfs"]["available_inodes"], raw.f_favail)
        self.assertEqual(result["home"]["mount_before"]["record"]["filesystem_type"], "nfs4")
        self.assertEqual(
            commands,
            [
                ["/usr/bin/quota", "--version"],
                ["/usr/bin/quota", "-u", "-v", "-w", "-f", "--", "/home/hice1"],
            ],
        )
        self.assertTrue(all(result[key] is False for key in home_remote.FLAGS))
        for key in (
            "access_acl",
            "default_acl",
            "permission_suitability",
            "allocation_charging",
            "installed_peak",
        ):
            self.assertEqual(result[key], "unknown")
        self.assertEqual(result["quota"]["units"], "unknown")
        self.assertEqual(result["quota"]["stderr_capture"], "discarded")
        self.assertIsNone(result["verified_user_headroom_bytes"])

    def test_unsupported_quota_missing_tools_timeouts_and_output_bound_stay_unknown(self):
        for status, output, available in (
            ("ok", "unrecognized native output\n", True),
            ("nonzero", "", True),
            ("timeout", "partial\n", True),
            ("output_limit", "x" * storage_remote.LIMITS["command_output_bytes"], True),
            ("ok", "", False),
        ):
            with (
                self.subTest(status=status, available=available),
                self.fixture(quota_status=status, quota_output=output, tools_available=available),
            ):
                result = home_remote.collect()
            home_validation.validate_metadata(result)
            self.assertEqual(result["quota"]["user_limits"], "unknown")
            self.assertIs(result["quota"]["all_applicable_limits_known"], False)
            if not available:
                self.assertEqual(result["quota"]["native_user"]["argv"], [])
        altered = self.metadata()
        altered["quota"]["native_user"]["stdout"] = "x" * (storage_remote.LIMITS["command_output_bytes"] + 1)
        with self.assertRaises(home_validation.CollectionError):
            home_validation.validate_metadata(altered)

    def test_parent_candidate_and_mount_changes_during_quota_are_races(self):
        for condition in ("parent", "candidate", "mount", "tool"):
            with self.subTest(condition=condition), self.fixture() as (parent, _fd, _commands):
                original = storage_remote.command
                calls = [0]
                original_mount = home_remote.mount_for_fd

                def mount(fd, original_mount=original_mount, condition=condition, calls=calls):
                    result = original_mount(fd)
                    if condition == "mount" and calls[0]:
                        result["selected_line"] = result["selected_line"].replace("rw,nosuid", "ro,nosuid")
                        result["mount_options"] = "ro,nosuid"
                        result["observed_sha256"] = storage_remote.digest(result["selected_line"].encode())
                    return result

                def command(
                    argv, seconds, original=original, condition=condition, calls=calls, parent=parent
                ):
                    result = original(argv, seconds)
                    if "--version" not in argv:
                        calls[0] += 1
                        if condition == "parent":
                            parent.chmod(0o710)
                        if condition == "candidate":
                            (parent / home_remote.CANDIDATE.name).mkdir()
                    return result

                real_trusted = storage_remote.trusted_tool

                def tool(path, real_trusted=real_trusted, condition=condition, calls=calls):
                    row = real_trusted(path)
                    if condition == "tool" and calls[0]:
                        row["identity"]["inode"] += 1
                    return row

                with (
                    patch.object(storage_remote, "command", side_effect=command),
                    patch.object(home_remote, "mount_for_fd", side_effect=mount),
                    patch.object(storage_remote, "trusted_tool", side_effect=tool),
                ):
                    result = home_remote.collect()
            home_validation.validate_metadata(result)
            self.assertEqual(result["home"]["status"], "race")
            self.assertEqual(result["home"]["failure"]["stage"], "recheck")
            self.assertIs(result["capacity_verified"], False)

    def test_ambiguous_mount_and_fdinfo_bounds_do_not_select_a_quota_filesystem(self):
        for condition in ("duplicate", "missing", "fdinfo", "line_limit"):
            with self.subTest(condition=condition), self.fixture() as (_parent, fd, commands):
                original = vars(home_remote)["open"]

                def proc_open(path, mode, original=original, condition=condition):
                    raw = original(path, mode).read()
                    if path == "/proc/self/mountinfo":
                        raw = raw * 2 if condition == "duplicate" else raw
                        raw = raw.replace(b"42 1", b"43 1") if condition == "missing" else raw
                        raw = (
                            b"x" * home_remote.LIMITS["mount_line_bytes"]
                            if condition == "line_limit"
                            else raw
                        )
                    elif condition == "fdinfo":
                        raw = b"x" * (home_remote.LIMITS["fdinfo_bytes"] + 1)
                    return io.BytesIO(raw)

                with patch.object(home_remote, "open", side_effect=proc_open, create=True):
                    result = home_remote.collect()
            home_validation.validate_metadata(result)
            self.assertEqual(result["home"]["status"], "unavailable")
            self.assertIsNone(result["quota"]["filesystem"])
            self.assertEqual(commands, [[], []])
            self.assertEqual(
                result["home"]["mount_before"]["status"],
                "output_limit" if condition == "line_limit" else "invalid",
            )

    def test_unavailable_parent_does_not_run_commands_or_expose_exception_text(self):
        with self.fixture() as (_parent, _fd, commands):
            with patch.object(
                storage_remote, "open_chain", side_effect=OSError(13, "private credential text")
            ):
                result = home_remote.collect()
        home_validation.validate_metadata(result)
        self.assertEqual(result["home"]["failure"], {"stage": "open_parent", "errno": 13})
        self.assertEqual(commands, [[], []])
        self.assertNotIn("private", json.dumps(result))

    def test_strict_validator_rejects_forged_flags_paths_commands_mount_units_and_hashes(self):
        data = self.metadata()
        changes = [
            (("schema_version",), True),
            (("extra",), "unexpected"),
            (("home_root_approved",), True),
            (("capacity_verified",), 1),
            (("statvfs_is_user_quota",), True),
            (("access_acl",), "supported"),
            (("permission_suitability",), "suitable"),
            (("verified_user_headroom_bytes",), 10**12),
            (("home", "parent_path"), "/home/another-user"),
            (("home", "candidate_path"), "/home/hice1/fbrunner3/other"),
            (("home", "status"), []),
            (("home", "candidate_exists"), True),
            (("home", "statvfs", "available_bytes"), 123),
            (("home", "mount_before", "record", "filesystem_type"), "lustre"),
            (("home", "mount_before", "mount_options"), "different"),
            (("home", "mount_before", "fdinfo_before", "mount_id"), "43"),
            (("home", "mount_before", "fdinfo_before", "sha256"), "0" * 64),
            (("home", "mount_before", "observed_sha256"), "0" * 64),
            (("quota", "filesystem"), "/storage/ice1"),
            (("quota", "units"), "bytes"),
            (("quota", "all_applicable_limits_known"), True),
            (("quota", "native_user", "argv"), ["/usr/bin/quota", "-a"]),
            (("quota", "native_user", "stdout_sha256"), "0" * 64),
        ]
        for keys, value in changes:
            changed = copy.deepcopy(data)
            target = changed
            for key in keys[:-1]:
                target = target[key]
            target[keys[-1]] = value
            with self.subTest(keys=keys), self.assertRaises(home_validation.CollectionError):
                home_validation.validate_metadata(changed)

    def test_private_framing_payload_hashes_and_exclusive_evidence_report(self):
        data = self.metadata()
        raw = (
            "Password: never persist\n"
            + home_remote.BEGIN
            + "\n"
            + json.dumps(data)
            + "\n"
            + home_remote.END
            + "\nprivate tail\n"
        ).encode()
        capture = local.MetadataCapture(home_remote.MODE)
        display = io.BytesIO()
        private = local.PrivateFrameDisplay(display, home_remote.BEGIN)
        for index in range(0, len(raw), 7):
            capture.feed(raw[index : index + 7])
            private.feed(raw[index : index + 7])
        self.assertEqual(capture.result(), data)
        self.assertNotIn(b"Password", capture.payload)
        self.assertNotIn(b"Disk quotas", display.getvalue())
        self.assertNotIn(b"private tail", display.getvalue())
        for malformed in (
            home_remote.BEGIN + '\n{"mode":1,"mode":2}\n' + home_remote.END + "\n",
            home_remote.BEGIN + "\n{}\n",
            home_remote.END + "\n",
            home_remote.BEGIN + "\n" + home_remote.BEGIN + "\n",
        ):
            with self.subTest(malformed=malformed), self.assertRaises(local.CollectionError):
                bad = local.MetadataCapture(home_remote.MODE)
                bad.feed(malformed.encode())
                bad.result()
        source, components = local.payload_source(home_remote.MODE)
        ast.parse(source, feature_version=(3, 7))
        ast.parse(Path(home_remote.__file__).read_text(), feature_version=(3, 7))
        self.assertEqual(set(components), {"pace_storage.py", "pace_followup.py", "pace_home.py"})
        self.assertLess(max(len(part.encode()) for part in local.command(source)), 120000)
        inert = source.replace("types.ModuleType('__main__')", "types.ModuleType('inert_fixture')")
        for command_source, expected in (
            (inert, 0),
            (inert.replace(components["pace_home.py"], "0" * 64), 1),
        ):
            result = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", command_source], capture_output=True, timeout=10
            )
            self.assertEqual(result.returncode, expected, result.stderr)
        with tempfile.TemporaryDirectory() as temporary:
            report = Path(temporary).resolve() / "home.json"
            with (
                patch.object(local.sys.stdin, "isatty", return_value=True),
                patch.object(local.subprocess, "Popen") as start,
                patch.object(local, "read_session", return_value=data),
                redirect_stdout(io.StringIO()),
            ):
                # collect_report needs the real terminal interface, but this remains an inert transport.
                with patch.object(
                    local.sys,
                    "stdout",
                    new=SimpleNamespace(
                        buffer=io.BytesIO(), write=lambda value: len(value), flush=lambda: None
                    ),
                ):
                    local.collect_report(report, mode=home_remote.MODE)
                    saved = json.loads(report.read_text())
                    home_validation.validate_report(saved)
                    self.assertEqual(saved["payload_components_sha256"], components)
                    self.assertEqual(stat.S_IMODE(report.stat().st_mode), 0o600)
                    with self.assertRaises(FileExistsError):
                        local.collect_report(report, mode=home_remote.MODE)
                    self.assertEqual(start.call_count, 1)
            for field in ("payload_sha256", "metadata_sha256", "transport_sha256", "validator_sha256"):
                altered = copy.deepcopy(saved)
                altered[field] = "0" * 64
                with self.subTest(field=field), self.assertRaises(home_validation.CollectionError):
                    home_validation.validate_report(altered)

    def test_same_inode_parent_mount_rebind_is_detected(self):
        with self.fixture():
            original = home_remote.fdinfo
            calls = 0

            def rebound(fd):
                nonlocal calls
                calls += 1
                row = original(fd)
                # Before/after held descriptor records remain 42. Only the
                # freshly opened pathname now resolves to same-inode mount 43.
                if calls == 5:
                    row["text"] = row["text"].replace("42", "43")
                    row["sha256"] = storage_remote.digest(row["text"].encode())
                    row["mount_id"] = "43"
                return row

            with patch.object(home_remote, "fdinfo", side_effect=rebound):
                result = home_remote.collect()
        home_validation.validate_metadata(result)
        observed = result["home"]
        self.assertEqual(observed["parent_before"], observed["parent_after"])
        self.assertEqual(observed["parent_before"], observed["parent_path_after"])
        self.assertEqual(observed["mount_before"]["selected_line"], observed["mount_after"]["selected_line"])
        self.assertEqual(observed["status"], "race")
        altered = copy.deepcopy(result)
        altered["home"].update(status="ok", failure=None)
        with self.assertRaises(home_validation.CollectionError):
            home_validation.validate_metadata(altered)

    @unittest.skipUnless(hasattr(os, "O_PATH"), "Linux metadata-only O_PATH required")
    def test_candidate_no_follow_descriptor_and_mount_rebind(self):
        for rebound in (False, True):
            with self.subTest(rebound=rebound), self.fixture() as (parent, _fd, _commands):
                candidate = parent / home_remote.CANDIDATE.name
                candidate.mkdir()
                # The fixture chain's prior parent stat changes when this child
                # is created; its own chain predicate is tested separately.
                with (
                    patch.object(storage_remote, "chain_unchanged", return_value=True),
                    patch.object(storage_remote, "mount_id", side_effect=[42, 42, 43 if rebound else 42]),
                ):
                    result = home_remote.collect()
            home_validation.validate_metadata(result)
            self.assertTrue(result["home"]["candidate_exists"])
            self.assertEqual(result["home"]["status"], "race" if rebound else "ok")
            self.assertEqual(result["home"]["candidate_before"], result["home"]["candidate_path_after"])

    def test_unavailable_inode_counts_preserve_raw_and_stay_unknown(self):
        for files, available in ((0, 0), (2**64 - 1, 2**64 - 1), (-1, -1)):
            with self.subTest(files=files), self.fixture() as (_parent, fd, _commands):
                values = {field: getattr(os.fstatvfs(fd), field) for field in home_remote.STATVFS_FIELDS}
                values.update(f_files=files, f_favail=available)
                with patch.object(home_remote.os, "fstatvfs", return_value=SimpleNamespace(**values)):
                    result = home_remote.collect()
            home_validation.validate_metadata(result)
            self.assertEqual(result["home"]["statvfs"]["f_favail"], available)
            self.assertIsNone(result["home"]["statvfs"]["available_inodes"])
            result["home"]["statvfs"]["available_inodes"] = 10**12
            with self.assertRaises(home_validation.CollectionError):
                home_validation.validate_metadata(result)

    @unittest.skipUnless(hasattr(signal, "SIGALRM"), "Hard alarm required")
    def test_home_hard_deadline_includes_blocked_frame_emission(self):
        source, _ = local.payload_source(home_remote.MODE)
        source = source.replace("types.ModuleType('__main__')", "types.ModuleType('inert_fixture')")
        source += "m.collect=lambda:{'padding':'x'*120000}\nm.LIMITS['hard_seconds']=1\nm.main()\n"
        read_fd, write_fd = os.pipe()
        process = None
        try:
            process = subprocess.Popen(
                [sys.executable, "-I", "-S", "-B", "-c", source], stdout=write_fd, stderr=subprocess.DEVNULL
            )
            os.close(write_fd)
            write_fd = -1
            self.assertEqual(process.wait(timeout=5), 70)
            self.assertNotIn(home_remote.END.encode(), os.read(read_fd, 131072))
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=2)
            os.close(read_fd)
            if write_fd != -1:
                os.close(write_fd)


class NativeHomeQuotaTests(unittest.TestCase):
    def test_native_units_reported_file_semantics_and_raw_unknowns_are_preserved(self):
        data = native_home_observation()
        before = copy.deepcopy(data)
        capacity = home_quota.interpret(data, required_bytes=20_000_000_000, required_entries=200_000)
        self.assertEqual(capacity.nominal_user_bytes, 24_553_701_376)
        self.assertEqual(capacity.entry_limit_semantics, "reported_rpc_maximum_unresolved")
        self.assertEqual(capacity.reported_soft_entries, 4_294_967_295)
        self.assertEqual(capacity.available_entries, data["home"]["statvfs"]["available_inodes"])
        self.assertEqual(data, before)
        self.assertEqual(data["quota"]["units"], "unknown")
        self.assertFalse(data["capacity_verified"])

    def test_existing_private_course_root_accepts_matching_mount_only(self):
        data = native_home_observation()
        observed = data["home"]
        candidate = dict(observed["parent_before"], inode=observed["parent_before"]["inode"] + 1)
        observed["candidate_exists"] = True
        for key in ("candidate_before", "candidate_after", "candidate_path_after"):
            observed[key] = candidate.copy()
        mount_id = int(observed["mount_before"]["record"]["mount_id"])
        for delta in (0, 1):
            for key in ("candidate_mount_before", "candidate_mount_after", "candidate_path_mount_after"):
                observed[key] = mount_id + delta
            home_validation.validate_metadata(data)
            if delta:
                with self.assertRaisesRegex(ValueError, "Course root ownership or mount"):
                    home_quota.interpret(data, required_bytes=1, required_entries=1)
            else:
                self.assertEqual(
                    home_quota.interpret(data, required_bytes=1, required_entries=1).nominal_user_bytes,
                    24_553_701_376,
                )

    def test_native_parser_accepts_dynamic_limits_but_refuses_ambiguity(self):
        raw = native_home_observation()["quota"]["native_user"]["stdout"]
        args: dict[str, Any] = {
            "version": home_quota.VERSION,
            "source": home_quota.SOURCE,
            "uid": home_quota.UID,
        }
        self.assertEqual(
            home_quota.native_headroom(raw.replace("31457280 31457280", "30000000 31457280"), **args)[0],
            (30_000_000 - 7_479_056) * 1024,
        )
        for bad in (
            raw.replace("blocks", "kbytes"),
            raw.replace("7479056", "7479056*"),
            raw.replace("7479056", "7.1G"),
            raw.replace("31457280 31457280", "0 0"),
            raw.replace("7479056", "31457280"),
            raw.replace("37907", "7days 37907"),
            raw + raw.splitlines()[-1] + "\n",
            raw.replace(home_quota.SOURCE, "other:/home"),
            raw.replace("3030262", "3030263"),
            raw + "\x1b[0m",
        ):
            with self.subTest(raw=bad), self.assertRaises(ValueError):
                home_quota.native_headroom(bad, **args)
        for changed in (
            {"version": home_quota.VERSION.replace("4.09", "4.10")},
            {"uid": 1},
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                home_quota.native_headroom(raw, **(args | changed))

    def test_fresh_identity_mount_tool_command_and_time_bindings_fail_closed(self):
        for path, value in (
            (("identity", "uid"), 1),
            (("home", "parent_before", "uid"), 1),
            (("home", "parent_before", "mode"), stat.S_IFDIR | 0o755),
            (("home", "mount_before", "record", "source"), "other:/home"),
            (("home", "mount_before", "record", "filesystem_type"), "ext4"),
            (("home", "started_utc"), "2026-01-01T00:00:00+00:00"),
            (("quota", "version", "status"), "timeout"),
            (("quota", "native_user", "exit"), 1),
            (("quota", "native_user", "argv"), ["/usr/bin/quota", "-s"]),
            (("quota", "tools_before", 0, "trusted"), False),
        ):
            data = native_home_observation()
            row = data
            for component in path[:-1]:
                row = row[component]
            row[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                home_quota.interpret(data, required_bytes=1, required_entries=1)

    def test_finite_entry_demand_is_checked_against_both_available_counters(self):
        for soft, hard, free, needed, expected in (
            (40000, 50000, 3000, 2093, True),
            (40000, 50000, 3000, 2094, False),
            (4294967295, 4294967295, 100, 101, False),
        ):
            data = native_home_observation()
            native = data["quota"]["native_user"]
            native["stdout"] = native["stdout"].replace("4294967295 4294967295", f"{soft} {hard}")
            native["stdout_sha256"] = hashlib.sha256(native["stdout"].encode()).hexdigest()
            native["retained_bytes"] = len(native["stdout"].encode())
            fs = data["home"]["statvfs"]
            fs["f_favail"] = fs["available_inodes"] = free
            if expected:
                self.assertEqual(
                    home_quota.interpret(data, required_bytes=1, required_entries=needed).available_entries,
                    2093,
                )
            else:
                with self.assertRaises(ValueError):
                    home_quota.interpret(data, required_bytes=1, required_entries=needed)
        with self.assertRaises(ValueError):
            home_quota.from_text(InstallerControllerTests().quota(), required_bytes=1, required_entries=1)

    def test_fixed_home_root_does_not_rewrite_historical_scratch_metadata(self):
        self.assertEqual(provision.COURSE, Path("/home/hice1/fbrunner3/python-test-anchoring"))
        self.assertEqual(remote.COURSE, Path("/storage/ice1/6/2/fbrunner3/python-test-anchoring"))
        self.assertEqual(provision.CHECKOUT, provision.COURSE / "checkouts/pilot")
        self.assertIn("scripts/slurm/pace_home_quota.py", provision.FILES)
        with (
            patch.object(home_quota.metadata, "trusted_executable", return_value=True),
            patch.object(
                home_quota.runtime,
                "run_command",
                return_value=runtime.CommandResult("timeout", None, b"", True, True, 12),
            ),
            self.assertRaisesRegex(ValueError, "did not complete cleanly"),
        ):
            home_quota.observe(time.monotonic() + 60)

    def test_supervised_observation_is_bounded_and_duplicate_json_is_refused(self):
        text = native_quota_text()
        output = ("\n" + home_remote.BEGIN + "\n" + text + "\n" + home_remote.END + "\n").encode()
        with (
            patch.object(home_quota.metadata, "trusted_executable", return_value=True),
            patch.object(
                home_quota.runtime,
                "run_command",
                return_value=runtime.CommandResult("ok", 0, output, True, True, 12),
            ) as command,
        ):
            deadline = time.monotonic() + 60
            self.assertEqual(home_quota.observe(deadline), text)
        self.assertLessEqual(command.call_args.kwargs["deadline"], deadline)
        self.assertEqual(command.call_args.kwargs["cwd"], home_quota.PARENT)
        self.assertIn("pace_home.main()", command.call_args.args[0][-1])
        self.assertEqual(command.call_args.args[0][1:4], ["-I", "-S", "-B"])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            home_quota.from_text('{"home": {}, "home": {}}', required_bytes=1, required_entries=1)

    def test_native_source_tracks_fresh_mount_and_irrelevant_banner_changes_are_allowed(self):
        data = native_home_observation()
        native = data["quota"]["native_user"]["stdout"]
        version = home_quota.VERSION.replace("USE_LDAP_MAIL_LOOKUP ", "").replace(
            "jack@suse.cz", "maintainer@example.org"
        )
        source = "new-server:/ice/ice_home/6/2/fbrunner3"
        self.assertEqual(
            home_quota.native_headroom(
                native.replace(home_quota.SOURCE, source), version=version, source=source, uid=home_quota.UID
            )[0],
            24_553_701_376,
        )
        with self.assertRaises(ValueError):
            home_quota.native_headroom(native, version=version, source=source, uid=home_quota.UID)


class ManualUploadTransportTests(unittest.TestCase):
    """Local inert PTYs exercise transfer only; no SSH or uploaded-code execution."""

    @staticmethod
    def upload_fixture(payload=b"inert transfer bytes\x00\xff"):
        from scripts.slurm import pace_manual_transport as transport

        spec = transport.TransferSpec(
            "b7fc8bd8-c47c-4dd0-b180-274fb3f62c27", len(payload), hashlib.sha256(payload).hexdigest()
        )
        return transport, spec, payload, transport.encode_frame(payload, spec)

    def test_frame_exact_bytes_crlf_and_fixed_bootstrap(self):
        transport, spec, payload, frame = self.upload_fixture(bytes(range(256)) * 7)
        output = io.BytesIO()
        self.assertEqual(
            transport.receive_frame(io.BytesIO(frame.replace(b"\n", b"\r\n")), output, spec), payload
        )
        self.assertEqual(
            output.getvalue(), b"\n" + spec.marker("READY") + b"\n" + spec.marker("COMPLETE") + b"\n"
        )
        source = transport.bootstrap_source(spec)
        self.assertLess(len(source.encode()), transport.MAX_SOURCE)
        completed = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", source],
            input=frame,
            capture_output=True,
            timeout=5,
            check=True,
        )
        self.assertEqual(completed.stdout, output.getvalue())
        self.assertNotIn("exec(", source)
        self.assertNotIn("open(", source)

    def test_frame_refuses_mismatch_bounds_and_truncation(self):
        transport, spec, _, frame = self.upload_fixture()
        bad_frames = [
            frame.replace(spec.marker("BEGIN"), spec.marker("BEGIN").replace(b"b7fc8", b"a7fc8"), 1),
            frame.replace(spec.marker("END"), spec.marker("END") + b" trailing", 1),
            frame[: frame.index(b"\n") + 1] + b"!invalid!\n" + spec.marker("END") + b"\n",
            frame[: frame.index(b"\n") + 1] + b"A" * (transport.MAX_LINE + 1) + b"\n",
            frame[:-1],
            frame[: frame.index(b"\n") + 1],
        ]
        for bad in bad_frames:
            with self.subTest(frame=bad[:40]):
                with self.assertRaises(transport.TransferError):
                    transport.receive_frame(io.BytesIO(bad), io.BytesIO(), spec)
        corrupt = frame.replace(
            base64.b64encode(b"inert transfer bytes\x00\xff"),
            base64.b64encode(b"other transfer bytes\x00\xff"),
        )
        with self.assertRaises(transport.TransferError):
            transport.receive_frame(io.BytesIO(corrupt), io.BytesIO(), spec)
        for length in (0, True, transport.MAX_PAYLOAD + 1):
            with self.assertRaises(transport.TransferError):
                transport.TransferSpec(spec.operation, length, spec.sha256).validate()

    def test_gateway_adaptation_preserves_confined_route(self):
        import shlex

        transport, spec, _, _ = self.upload_fixture()
        source = transport.bootstrap_source(spec)
        original = local.command(source)
        adapted = transport.upload_command(source)
        self.assertEqual(adapted[:-1], original[:-1])
        original_gateway = shlex.split(original[-1])[3]
        gateway = shlex.split(adapted[-1])[3]
        self.assertEqual(gateway.replace("\ntest -t 0\nstty -echo -echonl", ""), original_gateway)
        with patch.object(local, "command", return_value=[*original[:-1], "sudo changed-command"]):
            with self.assertRaises(transport.TransferError):
                transport.upload_command(source)

    @staticmethod
    def relay_local(transport, spec, frame, source, seconds=10):
        import pty
        import termios

        owner_master, owner_terminal = pty.openpty()
        before = termios.tcgetattr(owner_terminal)
        display = io.BytesIO()
        try:
            result = transport._relay(
                [sys.executable, "-I", "-S", "-B", "-c", source],
                frame,
                spec,
                owner_terminal,
                display,
                seconds,
            )
            return result, display.getvalue()
        finally:
            after = termios.tcgetattr(owner_terminal)
            os.close(owner_terminal)
            os.close(owner_master)
            # macOS sets transient PENDIN when canonical input is restored.
            transient = getattr(termios, "PENDIN", 0)
            before[3] &= ~transient
            after[3] &= ~transient
            if after != before:
                raise AssertionError("Owner terminal attributes were not restored")

    def test_real_pty_large_transfer_waits_for_exact_ready_and_hides_payload(self):
        transport, spec, payload, frame = self.upload_fixture(bytes(range(256)) * 1024)
        # A marker embedded in a banner and a delayed prompt do not allow upload.
        source = (
            "import select,sys,time\n"
            "print('fixture authentication prompt: ',end='',flush=True)\n"
            "assert not select.select([sys.stdin],[],[],0.1)[0]\n"
            + "print("
            + repr("\nbanner contains " + spec.marker("READY").decode() + " in prose")
            + ",flush=True)\n"
            "assert not select.select([sys.stdin],[],[],0.1)[0]\n" + "class SplitWriter:\n"
            " def write(self,data):\n"
            "  sys.stdout.buffer.write(data[:17]);sys.stdout.buffer.flush();time.sleep(0.03)\n"
            "  return sys.stdout.buffer.write(data[17:])\n"
            " def flush(self):sys.stdout.buffer.flush()\n"
            "split_writer=SplitWriter()\n"
            + transport.bootstrap_source(spec)
            .replace("from __future__ import annotations\n", "")
            .replace(
                "receive_frame(sys.stdin.buffer,sys.stdout.buffer,TransferSpec",
                "receive_frame(sys.stdin.buffer,split_writer,TransferSpec",
            )
            + "print('FIXTURE-RESULT',flush=True)\n"
        )
        result, display = self.relay_local(transport, spec, frame, source)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.output.replace(b"\r\n", b"\n"), b"FIXTURE-RESULT\n")
        self.assertIn(b"fixture authentication prompt:", display)
        self.assertNotIn(b"FIXTURE-RESULT", display)
        self.assertNotIn(base64.b64encode(payload[:384]), display)

    def test_real_pty_wrong_ready_and_early_complete_refuse(self):
        transport, spec, _, frame = self.upload_fixture()
        wrong = spec.marker("READY").replace(b"b7fc8", b"a7fc8").decode()
        with self.assertRaisesRegex(transport.TransferError, "another transfer"):
            self.relay_local(
                transport, spec, frame, "import time;print(" + repr(wrong) + ",flush=True);time.sleep(3)"
            )
        early = b"\n" + spec.marker("READY") + b"\n" + spec.marker("COMPLETE") + b"\n"
        with self.assertRaisesRegex(transport.TransferError, "preceded"):
            self.relay_local(
                transport, spec, frame, "import os,time;os.write(1," + repr(early) + ");time.sleep(3)"
            )
        capture = transport._Capture(spec)
        capture.feed(spec.marker("READY") + b"\n")
        with self.assertRaisesRegex(transport.TransferError, "Unexpected output"):
            capture.feed(spec.marker("COMPLETE").replace(b"b7fc8", b"a7fc8") + b"\n")

    def test_post_transfer_output_is_bounded_and_not_authentication(self):
        transport, spec, _, _ = self.upload_fixture()
        capture = transport._Capture(spec)
        capture.feed(b"fixture authentication output\n" + spec.marker("READY") + b"\n")
        capture.feed(spec.marker("COMPLETE") + b"\n")
        self.assertEqual(capture.result, b"")
        with self.assertRaisesRegex(transport.TransferError, "result exceeds"):
            capture.feed(b"x" * (transport.MAX_RESULT + 1))

    def test_timeout_restores_terminal_and_does_not_imply_remote_stop(self):
        transport, spec, _, frame = self.upload_fixture()
        with self.assertRaisesRegex(TimeoutError, "reconcile"):
            self.relay_local(transport, spec, frame, "import time;time.sleep(5)", seconds=0.15)

    def test_operational_entry_rejects_changed_source_payload_and_nonterminal(self):
        transport, spec, payload, frame = self.upload_fixture()
        with patch.object(transport, "_relay") as relay:
            with self.assertRaises(transport.TransferError):
                transport.run_manual("unreviewed source", payload, spec)
            with self.assertRaises(transport.TransferError):
                transport.run_manual(transport.bootstrap_source(spec), payload + b"x", spec)
            relay.assert_not_called()
        with tempfile.TemporaryFile() as pipe:
            with self.assertRaisesRegex(transport.TransferError, "interactive owner terminal"):
                transport._relay(["not-executed"], frame, spec, pipe.fileno(), io.BytesIO(), 1)


class ProvisionRunnerTests(unittest.TestCase):
    """Inert local integration; real export/journal/PTY boundaries, no PACE calls."""

    def setUp(self):
        self.fixture = CPULaunchTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.root = self.fixture.root
        self.source = self.fixture.source
        self.intent = self.fixture.intent

    def authority(self, intent):
        return self.fixture.authority(intent)

    def prepared_course(self):
        return self.fixture.prepared_course()

    candidate = staticmethod(CPULaunchTests.candidate)

    def held_job(self, intent):
        return self.fixture.held_job(intent)

    def request(self, intent, authority, mode="launch"):
        return {
            "version": 1,
            "mode": mode,
            "operation": "52c8194c-276c-470c-a7dd-ab8f0e02e2c1",
            "intent": intent,
            "plan": base64.b64encode(authority.reviewed_plan).decode(),
            "transport": "",
            "modules": {},
        }

    @staticmethod
    def result_frame(request, **changes):
        from scripts.slurm import pace_provision_runner as runner

        result = {
            "version": 1,
            "operation": request["operation"],
            "attempt_id": request["intent"]["attempt_id"],
            "mode": request["mode"],
            "status": "needs_reconciliation",
            "termination": "unverified",
            "error_type": "ValueError",
        } | changes
        raw = runner.canonical(result)
        return (
            f"TEAM18-RESULT {request['operation']} {runner.digest(raw)} ".encode()
            + base64.b64encode(raw)
            + b"\n"
        )

    def test_parser_rejects_invalid_results_before_retaining_them(self):
        from scripts.slurm import pace_provision_runner as runner

        request = self.request(self.intent, self.authority(self.intent), "reconcile")
        for changes in (
            {"mode": "launch"},
            {"attempt_id": "foreign"},
            {"version": 2},
            {"status": "arbitrary"},
            {"unexpected": "secret must not persist"},
        ):
            with self.subTest(changes=changes):
                replies = runner.AuthorityReplies(request, lambda: self.fail("no authority"))
                with self.assertRaises(ValueError):
                    replies.feed(self.result_frame(request, **changes))
                self.assertIsNone(replies.result)
        for tail in (
            self.result_frame(request),
            b"TEAM18-RESULT foreign invalid bad\n",
            f"TEAM18-AUTH {request['operation']} root\n".encode(),
            b"Connection to another-host closed.\n",
            b"private unexpected output\n",
        ):
            replies = runner.AuthorityReplies(request, lambda: self.fail("no authority"))
            replies.feed(self.result_frame(request))
            with self.assertRaises(ValueError):
                replies.feed(tail)
            assert replies.result is not None
            self.assertEqual(replies.result["mode"], "reconcile")

    def test_real_pty_tail_and_failure_preserve_only_validated_evidence(self):
        import pty

        from scripts.slurm import pace_manual_transport as transport
        from scripts.slurm import pace_provision_runner as runner

        request = self.request(self.intent, self.authority(self.intent), "reconcile")
        raw = runner.canonical(request)
        spec = transport.TransferSpec(request["operation"], len(raw), runner.digest(raw))
        cases = (
            ("close", self.result_frame(request) + b"Connection to factcheck-hetzner closed.\n", 0, False),
            (
                "close_crlf",
                self.result_frame(request) + b"Connection to factcheck-hetzner closed.\r\n",
                0,
                False,
            ),
            (
                "close_nonzero",
                self.result_frame(request) + b"Connection to factcheck-hetzner closed.\r\n",
                7,
                True,
            ),
            (
                "embedded_cr",
                self.result_frame(request) + b"Connection to factcheck-\rhetzner closed.\r\n",
                0,
                True,
            ),
            (
                "extra_cr",
                self.result_frame(request) + b"Connection to factcheck-hetzner closed.\r\r\n",
                0,
                True,
            ),
            (
                "duplicate_close",
                self.result_frame(request) + b"Connection to factcheck-hetzner closed.\r\n" * 2,
                0,
                True,
            ),
            ("unexpected", self.result_frame(request) + b"PRIVATE-UNFRAMED-TEXT\n", 0, True),
            ("nonzero", self.result_frame(request), 7, True),
            ("loader", b"Traceback: PRIVATE-UNFRAMED-TEXT\n", 1, True),
            ("partial", self.result_frame(request) + b"PRIVATE-PARTIAL", 0, True),
        )
        for name, output, code, fails in cases:
            with self.subTest(name=name):
                program = (
                    transport.bootstrap_source(spec) + "\nimport os,termios\n"
                    "attrs=termios.tcgetattr(1)\n"
                    "attrs[1] |= termios.OPOST | termios.ONLCR\n"
                    "termios.tcsetattr(1,termios.TCSANOW,attrs)\n"
                    + f"os.write(1,{output!r})\nos._exit({code})\n"
                )
                master, terminal = pty.openpty()
                receipt = self.root / f"pty-{name}.json"
                try:
                    with (
                        patch.object(runner.sys, "stdin", SimpleNamespace(fileno=lambda fd=terminal: fd)),
                        patch.object(runner.sys, "stdout", SimpleNamespace(buffer=io.BytesIO())),
                    ):
                        if fails:
                            with self.assertRaises(ValueError):
                                runner._run_session(
                                    request,
                                    raw,
                                    [sys.executable, "-I", "-S", "-B", "-c", program],
                                    receipt,
                                    lambda: self.fail("no authority"),
                                    time.monotonic() + 5,
                                )
                        else:
                            runner._run_session(
                                request,
                                raw,
                                [sys.executable, "-I", "-S", "-B", "-c", program],
                                receipt,
                                lambda: self.fail("no authority"),
                                time.monotonic() + 5,
                            )
                finally:
                    os.close(master)
                    os.close(terminal)
                stored = runner.decode(receipt.read_bytes())
                self.assertTrue(stored["local_transport"]["upload_verified"])
                self.assertNotIn(b"PRIVATE", receipt.read_bytes())
                if fails:
                    self.assertEqual((stored["status"], stored["termination"]), ("unknown", "unverified"))
                    self.assertEqual(stored["local_transport"]["status"], "failed")
                    self.assertEqual("validated_application_result" in stored, name != "loader")
                else:
                    self.assertEqual(stored["local_transport"]["diagnostics"], ["ssh_connection_closed"])

    def historical_package(self):
        from scripts.slurm import pace_provision_runner as runner

        package = self.root / "historical-package"
        package.mkdir(mode=0o700)
        launched = self.request(self.intent, self.authority(self.intent))
        request = launched | {"mode": "reconcile", "operation": "cc94ce30-2990-479d-a168-ad0ad90aea0b"}
        _, argv = runner.prepared_command(runner.canonical(request), request["operation"])
        for mode, value in (("launch", launched), ("reconcile", request)):
            (package / f"request-{mode}.json").write_bytes(runner.canonical(value))
        (package / "command-reconcile.json").write_bytes(runner.canonical({"argv": argv}))
        manifest = {
            "version": 1,
            "task": "T030",
            "source_commit": self.intent["source_commit"],
            "intent_sha256": runner.digest(runner.canonical(self.intent)),
            "plan_sha256": self.intent["reviewed_plan_sha256"],
            "requests": {
                mode: runner.digest((package / f"request-{mode}.json").read_bytes())
                for mode in ("launch", "reconcile")
            },
            "commands": {"reconcile": runner.digest(runner.canonical(argv))},
        }
        (package / "manifest.json").write_bytes(runner.canonical(manifest))
        (package / "review-requirements.json").write_bytes(
            runner.canonical(
                {
                    "version": 1,
                    "task": "T030",
                    "source_commit": self.intent["source_commit"],
                    "verdict": "accept",
                    "manifest_sha256": runner.digest(runner.canonical(manifest)),
                }
            )
        )
        (package / "launch-started.json").write_bytes(
            runner.canonical(
                {
                    "version": 1,
                    "operation": launched["operation"],
                    "request_sha256": manifest["requests"]["launch"],
                }
            )
        )
        receipt = self.root / "original-launch-receipt.json"
        receipt.write_bytes(
            runner.canonical(
                {
                    "version": 1,
                    "operation": launched["operation"],
                    "attempt_id": self.intent["attempt_id"],
                    "mode": "launch",
                    "status": "unknown",
                    "termination": "unverified",
                }
            )
        )
        # A later committed client preserves the historical remote source binding.
        for name in ("pace_manual_transport.py", "pace_preflight.py"):
            source = Path(__file__).resolve().parents[2] / "scripts/slurm" / name
            shutil.copyfile(source, self.source / "scripts/slurm" / name)
        with (self.source / runner.RUNNER_PATH).open("ab") as stream:
            stream.write(b"\n# inert later controller revision\n")
        for args in (
            ["add", "."],
            [
                "-c",
                "user.name=Inert Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "--quiet",
                "-m",
                "inert client correction",
            ],
        ):
            subprocess.run(
                ["/usr/bin/git", "-C", str(self.source), *args], check=True, timeout=5, capture_output=True
            )
        return package, receipt, request, argv

    def observation_input(self, intent, authority):
        from scripts.slurm import pace_provision_runner as runner

        request = self.request(intent, authority)
        request["modules"] = {
            name: base64.b64encode((self.source / name).read_bytes()).decode()
            for name in intent["input_files"]
            if name.endswith(".py")
        }
        raw = runner.canonical(request)
        manifest = runner.canonical(
            {
                "version": 1,
                "task": "T030",
                "source_commit": intent["source_commit"],
                "intent_sha256": runner.digest(runner.canonical(intent)),
                "plan_sha256": intent["reviewed_plan_sha256"],
                "requests": {"launch": runner.digest(raw)},
            }
        )
        return raw, manifest, runner.digest(manifest)

    def test_observer_refuses_unbound_input_before_target_or_filesystem_observation(self):
        from scripts.slurm import pace_attempt_observer as observer
        from scripts.slurm import pace_provision_runner as runner

        raw, manifest, sha = self.observation_input(self.intent, self.authority(self.intent))
        cases = [(raw + b" ", manifest, sha), (raw, manifest, "0" * 64)]
        changes: list[dict[str, Any]] = [{"mode": "reconcile"}, {"modules": {}}, {"plan": ""}]
        for change in changes:
            changed = runner.canonical(runner.decode(raw) | change)
            bound = runner.canonical(
                runner.decode(manifest) | {"requests": {"launch": runner.digest(changed)}}
            )
            cases.append((changed, bound, runner.digest(bound)))
        with patch.object(provision, "_target", side_effect=AssertionError("unbound target access")):
            for data, binding, expected in cases:
                result = observer.observe_original_attempt(
                    data, binding, manifest_sha256=expected, deadline=time.monotonic() + 10
                )
                self.assertEqual(result["stages"], [{"stage": "original_binding", "state": "invalid"}])
                self.assertNotIn("exports", result)
        result = observer.observe_original_attempt(
            raw, manifest, manifest_sha256=sha, deadline=time.monotonic() + 10
        )
        self.assertEqual(result["stages"][-1], {"stage": "target_platform", "state": "invalid"})
        self.assertEqual(result["platform"]["python"], provision.platform.python_version())
        self.assertNotIn("exports", result)

    def test_observer_reads_real_journals_without_mutation_and_queries_only_read_tools(self):
        from scripts.slurm import pace_attempt_observer as observer
        from scripts.slurm import pace_attempt_observer_runner as observer_runner
        from scripts.slurm import pace_cpu_scheduler as cpu

        with self.prepared_course() as (course, intent, authority, admission):
            receipt = launch.submit_once(
                course / "logs",
                intent,
                fresh_admission=admission,
                review_authority=authority,
                submit=lambda _: "123",
                lookup=lambda *_: [self.candidate(intent)],
            )
            raw, manifest, sha = self.observation_input(intent, authority)
            commands = []

            def inert(argv, data, deadline, limit):
                self.assertIsNone(data)
                self.assertLessEqual(deadline, time.monotonic() + 30)
                self.assertLessEqual(limit, 16_384)
                tool = Path(argv[0]).name
                self.assertIn(tool, {"squeue", "sacct"})
                commands.append(argv)
                output = (
                    cpu.VERSION + "\n"
                    if argv[1:] == ["--version"]
                    else (
                        ""
                        if tool == "squeue"
                        else f"123|123|{intent['job_name']}|fbrunner3|{os.getuid()}|ice-slurm|COMPLETED|0:0|2026-11-01T10:01:00|2026-11-01T10:00:00\n"
                    )
                )
                process = subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        "-B",
                        "-c",
                        "import sys;sys.stdout.write(sys.argv[1])",
                        output,
                    ],
                    capture_output=True,
                    timeout=3,
                    check=True,
                )
                return runtime.CommandResult("ok", process.returncode, process.stdout, True, True, 123)

            def snapshot():
                return {
                    str(path.relative_to(course)): (
                        observer._identity(path.lstat()),
                        path.read_bytes() if path.is_file() else None,
                    )
                    for path in course.rglob("*")
                }

            before = snapshot()
            with ExitStack() as stack:
                stack.enter_context(patch.object(provision, "_target"))
                for obj, name in (
                    (launch, "submit_once"),
                    (launch, "release_once"),
                    (cpu.Scheduler, "submit"),
                    (cpu.Scheduler, "release"),
                    (cpu.Scheduler, "cancel"),
                ):
                    stack.enter_context(
                        patch.object(obj, name, side_effect=AssertionError("observer mutation"))
                    )
                result = observer.observe_original_attempt(
                    raw,
                    manifest,
                    manifest_sha256=sha,
                    deadline=time.monotonic() + 120,
                    accounting_window={"start": "2026-11-01T00:00:00", "end": "2026-11-02T00:00:00"},
                    run=inert,
                )
            self.assertEqual(snapshot(), before)
            self.assertEqual(
                result["scheduler_snapshots"]["queries"][1]["candidates"][0]["id"], receipt["id"]
            )
            self.assertEqual((result["status"], result["termination"]), ("unknown", "unverified"))
            self.assertEqual(len(commands), 4)
            self.assertTrue(all("stdout" not in row for row in result["scheduler_snapshots"]["queries"]))
            observed_request = {
                "version": 1,
                "purpose": observer_runner.PURPOSE,
                "operation": "c8951b59-a349-47e3-bf75-2b7e86ba8ae7",
                "source_commit": intent["source_commit"],
                "accounting_window": {"start": "2026-11-01T00:00:00", "end": "2026-11-02T00:00:00"},
                "attempt_id": intent["attempt_id"],
                "originals": {"launch_request": base64.b64encode(raw).decode()},
                "original_hashes": {"manifest": sha, "launch_request": hashlib.sha256(raw).hexdigest()},
            }
            observer_runner.validate_result(
                observer_runner._base_result(observed_request) | {"observation": result}, observed_request
            )

            attempt = course / "logs" / f"launch-{intent['attempt_id']}"
            (attempt / "job.json").unlink()
            before = snapshot()
            with patch.object(provision, "_target"):
                missing = observer.observe_original_attempt(
                    raw,
                    manifest,
                    manifest_sha256=sha,
                    deadline=time.monotonic() + 120,
                    accounting_window={"start": "2026-11-01T00:00:00", "end": "2026-11-02T00:00:00"},
                    run=inert,
                )
            self.assertEqual(snapshot(), before)
            self.assertEqual(missing["journals"]["job.json"], {"state": "absent"})
            self.assertEqual(missing["stages"][-1], {"stage": "scheduler_snapshots", "state": "ok"})
            self.assertNotIn("scheduler_observation", missing)
            observer_runner.validate_result(
                observer_runner._base_result(observed_request) | {"observation": missing}, observed_request
            )

    def test_observer_rejects_symlinks_and_malformed_partial_journals_without_repairs(self):
        from scripts.slurm import pace_attempt_observer as observer

        with self.prepared_course() as (course, intent, authority, _):
            raw, manifest, sha = self.observation_input(intent, authority)
            state = course / "logs"
            attempt = state / f"launch-{intent['attempt_id']}"
            attempt.mkdir(mode=0o700)
            lock = attempt / "launcher.lock"
            lock.write_bytes(b"")
            started = attempt / "submission-started.json"
            started.write_bytes(b"PRIVATE-MALFORMED-RECORD")
            with patch.object(provision, "_target"):
                result = observer.observe_original_attempt(
                    raw,
                    manifest,
                    manifest_sha256=sha,
                    deadline=time.monotonic() + 10,
                    run=lambda *_: self.fail("unsafe journal reached scheduler"),
                )
            self.assertEqual(result["stages"][-1], {"stage": "submission_chain", "state": "invalid"})
            self.assertNotIn("PRIVATE", json.dumps(result))
            self.assertEqual(started.read_bytes(), b"PRIVATE-MALFORMED-RECORD")
            lock.unlink()
            lock.symlink_to(started)
            with patch.object(provision, "_target"):
                result = observer.observe_original_attempt(
                    raw,
                    manifest,
                    manifest_sha256=sha,
                    deadline=time.monotonic() + 10,
                    run=lambda *_: self.fail("symlink reached scheduler"),
                )
            self.assertEqual(result["stages"][-1], {"stage": "journal_identity", "state": "invalid"})
            self.assertTrue(lock.is_symlink())

    def test_reviewed_reconciliation_keeps_original_attempt_command_and_evidence(self):
        from scripts.slurm import pace_manual_transport as transport
        from scripts.slurm import pace_provision_runner as runner

        package, original_receipt, request, argv = self.historical_package()
        before = {path: path.read_bytes() for path in [*package.iterdir(), original_receipt]}
        recovery = self.root / "recovery-review"
        receipt = self.root / "new-reconciliation-receipt.json"
        author = "568dab03-b3d7-4726-9748-228621939a0b"
        with patch.object(runner, "__file__", str(self.source / runner.RUNNER_PATH)):
            runner.prepare_reconciliation(
                package, recovery, launch_receipt=original_receipt, receipt=receipt, author_session=author
            )
            required = runner.decode((recovery / "review-requirements.json").read_bytes())
            self.assertNotEqual(required["source_commit"], self.intent["source_commit"])
            self.assertIn("scripts/slurm/pace_manual_transport.py", required["controller_files"])

            def relay(actual_argv, frame, spec, terminal, display, seconds, application):
                self.assertEqual(actual_argv, argv)
                self.assertEqual(spec.operation, request["operation"])
                self.assertEqual(
                    frame, transport.encode_frame(before[package / "request-reconcile.json"], spec)
                )
                application(self.result_frame(request))
                return transport.UploadResult(0, b"")

            with (
                patch.object(runner.sys.stdin, "isatty", return_value=True),
                patch.object(runner, "_verify_review") as review,
                patch.object(transport, "_relay", side_effect=relay),
            ):
                result = runner.reconcile_existing(
                    package,
                    recovery=recovery,
                    launch_receipt=original_receipt,
                    main=self.source,
                    review=self.root / "old-review",
                    recovery_review=self.root / "new-review",
                    receipt=receipt,
                )
            self.assertEqual(result["attempt_id"], self.intent["attempt_id"])
            self.assertEqual(review.call_count, 2)
            self.assertEqual(review.call_args.kwargs["excluded_sessions"], (author,))
        self.assertEqual(before, {path: path.read_bytes() for path in before})

    def test_reconciliation_rejects_changed_retained_bindings_before_network(self):
        from scripts.slurm import pace_manual_transport as transport
        from scripts.slurm import pace_provision_runner as runner

        package, original_receipt, _, _ = self.historical_package()
        recovery = self.root / "recovery-review"
        receipt = self.root / "new-reconciliation-receipt.json"
        with patch.object(runner, "__file__", str(self.source / runner.RUNNER_PATH)):
            runner.prepare_reconciliation(
                package,
                recovery,
                launch_receipt=original_receipt,
                receipt=receipt,
                author_session="568dab03-b3d7-4726-9748-228621939a0b",
            )
            for path, key, value in (
                (package / "request-reconcile.json", "mode", "launch"),
                (package / "request-reconcile.json", "transport", "changed"),
                (package / "launch-started.json", "operation", "foreign"),
                (original_receipt, "attempt_id", "foreign"),
                (package / "command-reconcile.json", "argv", ["forbidden"]),
                (recovery / "review-requirements.json", "source_commit", "0" * 40),
                (recovery / "review-requirements.json", "receipt", str(self.root / "different.json")),
            ):
                original = path.read_bytes()
                path.chmod(0o600)
                path.write_bytes(runner.canonical(runner.decode(original) | {key: value}))
                try:
                    with (
                        self.subTest(path=path, key=key),
                        patch.object(runner.sys.stdin, "isatty", return_value=True),
                        patch.object(
                            runner, "_verify_review", side_effect=AssertionError("network forbidden")
                        ),
                        patch.object(transport, "_relay", side_effect=AssertionError("remote forbidden")),
                        self.assertRaises(ValueError),
                    ):
                        runner.reconcile_existing(
                            package,
                            recovery=recovery,
                            launch_receipt=original_receipt,
                            main=self.source,
                            review=self.root / "old-review",
                            recovery_review=self.root / "new-review",
                            receipt=receipt,
                        )
                finally:
                    path.write_bytes(original)
            with (
                patch.object(runner.sys.stdin, "isatty", return_value=True),
                self.assertRaisesRegex(ValueError, "exact reviewed source"),
            ):
                runner.operate(
                    package, "launch", main=self.source, review=self.root / "old-review", receipt=receipt
                )
        self.assertFalse(receipt.exists())

    def test_recovery_review_requires_distinct_session_and_exact_original_comment(self):
        from scripts.slurm import pace_provision_runner as runner

        package = self.root / "review-fixture"
        package.mkdir(mode=0o700)
        required = {"version": 1, "purpose": "same-attempt-reconciliation", "verdict": "accept"}
        review_path = self.root / "recovery-review.json"
        author = "568dab03-b3d7-4726-9748-228621939a0b"
        reviewer = "313a2f92-5a3c-4570-a2c6-3c7820a599f4"
        review = required | {
            "reviewer_session": author,
            "review_source": "https://github.com/florinbrunner/python-test-anchoring/pull/110#issuecomment-123",
        }
        review_path.write_bytes(runner.canonical(review))
        with (
            patch.object(runner, "_bounded", side_effect=AssertionError("network forbidden")),
            self.assertRaisesRegex(ValueError, "distinct reviewer"),
        ):
            runner._verify_review(
                package,
                review_path,
                self.source,
                deadline=time.monotonic() + 5,
                requirements=required,
                excluded_sessions=(author,),
            )
        review["reviewer_session"] = reviewer
        review_path.write_bytes(runner.canonical(review))
        marker = "T030 command review SHA256: " + runner.digest(
            runner.canonical({key: value for key, value in review.items() if key != "review_source"})
        )
        comment = {"user": {"login": "florinbrunner"}, "body": marker}
        with patch.object(runner, "_bounded", return_value=runner.canonical(comment)):
            self.assertEqual(
                runner._verify_review(
                    package,
                    review_path,
                    self.source,
                    deadline=time.monotonic() + 5,
                    requirements=required,
                    excluded_sessions=(author,),
                ),
                review,
            )
        with (
            patch.object(
                runner, "_bounded", return_value=runner.canonical(comment | {"body": "stale review"})
            ),
            self.assertRaisesRegex(ValueError, "no longer matches"),
        ):
            runner._verify_review(
                package,
                review_path,
                self.source,
                deadline=time.monotonic() + 5,
                requirements=required,
                excluded_sessions=(author,),
            )

    def test_false_plan_refuses_before_network_or_launch_marker(self):
        from scripts.slurm import pace_provision_runner as runner

        authority = self.authority(self.intent)
        plan = json.loads(authority.reviewed_plan)
        plan["home_adoption_proposal"]["authorized"] = False
        raw_plan = launch.canonical(plan)
        self.intent["reviewed_plan_sha256"] = hashlib.sha256(raw_plan).hexdigest()
        request = self.request(self.intent, authority)
        request["plan"] = base64.b64encode(raw_plan).decode()
        package = self.root / "request"
        package.mkdir(mode=0o700)
        (package / "request-launch.json").write_bytes(launch.canonical(request))
        with (
            patch.object(runner.sys.stdin, "isatty", return_value=True),
            patch.object(runner, "_bounded", side_effect=AssertionError("network forbidden")),
            patch.object(runner, "actual_status", side_effect=AssertionError("status forbidden")),
            self.assertRaisesRegex(ValueError, "no original-source-bound"),
        ):
            runner.operate(
                package,
                "launch",
                main=self.source,
                review=self.root / "review",
                receipt=self.root / "receipt",
            )
        self.assertFalse((package / "launch-started.json").exists())
        self.assertFalse((self.root / "receipt").exists())

    def test_inmemory_loader_verifies_real_modules_without_remote_checkout(self):
        from scripts.slurm import pace_manual_transport as transport
        from scripts.slurm import pace_provision_runner as runner

        authority = self.authority(self.intent)
        request = self.request(self.intent, authority)
        request["modules"] = {
            name: base64.b64encode((self.source / name).read_bytes()).decode()
            for name in provision.FILES
            if name.endswith(".py")
        }
        raw = launch.canonical(request)
        source, argv = runner.prepared_command(raw, request["operation"])
        self.assertIn("factcheck-hetzner", argv)
        spec = transport.TransferSpec(request["operation"], len(raw), hashlib.sha256(raw).hexdigest())
        completed = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", source],
            input=transport.encode_frame(raw, spec),
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        lines = completed.stdout.splitlines()
        self.assertIn(spec.marker("COMPLETE"), lines)
        replies = runner.AuthorityReplies(request, lambda: self.fail("local target refuses before status"))
        replies.feed(b"\n".join(lines[lines.index(spec.marker("COMPLETE")) + 1 :]) + b"\n")
        assert replies.result is not None
        self.assertEqual(replies.result["status"], "needs_reconciliation")
        self.assertEqual(replies.result["error_type"], "ValueError")
        self.assertFalse(provision.COURSE.exists())
        request["modules"][runner.RUNNER_PATH] = base64.b64encode(
            b"raise RuntimeError('unverified')"
        ).decode()
        tampered = launch.canonical(request)
        spec = transport.TransferSpec(
            request["operation"], len(tampered), hashlib.sha256(tampered).hexdigest()
        )
        source = transport.bootstrap_source(spec) + runner._loader_source()
        refused = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", source],
            input=transport.encode_frame(tampered, spec),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=10,
        )
        self.assertEqual(refused.returncode, 0)
        lines = refused.stdout.splitlines()
        rejected = runner.AuthorityReplies(request, lambda: self.fail("no authority after loader failure"))
        rejected.feed(b"\n".join(lines[lines.index(spec.marker("COMPLETE")) + 1 :]) + b"\n")
        assert rejected.result is not None
        self.assertEqual(rejected.result["error_type"], "LoaderError")
        self.assertNotIn(b"Traceback", refused.stdout)

    def test_real_pty_authority_phases_are_fresh_ordered_and_result_is_separate(self):
        import pty
        import termios

        from scripts.slurm import pace_manual_transport as transport
        from scripts.slurm import pace_provision_runner as runner

        authority = self.authority(self.intent)
        request = self.request(self.intent, authority)
        raw = launch.canonical(request)
        spec = transport.TransferSpec(request["operation"], len(raw), hashlib.sha256(raw).hexdigest())
        # The peer is fixed inert test code; it only asks for actual-parser fixture sources.
        program = transport.bootstrap_source(spec) + (
            "\nimport sys,json,base64\nsys.path.insert(0,"
            + repr(str(Path(__file__).resolve().parents[2]))
            + ")\n"
            "from scripts.slurm import pace_provision_runner as r\nq=json.loads(verified_payload)\n"
            "for phase in r.PHASES:\n a=r._read_authority(sys.stdin.buffer,sys.stdout.buffer,q,phase)\n"
            "result=r.canonical({'version':1,'operation':q['operation'],'attempt_id':q['intent']['attempt_id'],'mode':q['mode'],'status':'needs_reconciliation','termination':'unverified','error_type':'ValueError'})\n"
            "print('TEAM18-RESULT '+q['operation']+' '+r.digest(result)+' '+base64.b64encode(result).decode(),flush=True)\n"
        )
        calls = []

        def acquire():
            calls.append(time.monotonic())
            return authority.status_snapshot

        replies = runner.AuthorityReplies(request, acquire)
        master, terminal = pty.openpty()
        saved = termios.tcgetattr(terminal)
        display = io.BytesIO()
        try:
            outcome = transport._relay(
                [sys.executable, "-I", "-S", "-B", "-c", program],
                transport.encode_frame(raw, spec),
                spec,
                terminal,
                display,
                8,
                replies.feed,
            )
            restored = termios.tcgetattr(terminal)
            pendin = getattr(termios, "PENDIN", 0)
            saved[3] &= ~pendin
            restored[3] &= ~pendin
            self.assertEqual(saved, restored)
        finally:
            os.close(master)
            os.close(terminal)
        self.assertEqual(outcome.exit_code, 0)
        self.assertEqual(len(calls), 3)
        assert replies.result is not None
        self.assertEqual(replies.result["status"], "needs_reconciliation")
        self.assertNotIn(authority.status_snapshot, display.getvalue())
        bad = runner.AuthorityReplies(request, acquire)
        with self.assertRaisesRegex(ValueError, "out of order"):
            bad.feed(f"TEAM18-AUTH {request['operation']} release\n".encode())
        revoked = json.loads(authority.status_snapshot)
        revoked["tasks"][0]["state"] = "cancelled"
        bad = runner.AuthorityReplies(request, lambda: launch.canonical(revoked))
        with self.assertRaisesRegex(ValueError, "differs"):
            bad.feed(f"TEAM18-AUTH {request['operation']} root\n".encode())

    def test_connected_prepared_submit_release_and_historical_modes(self):
        from scripts.slurm import pace_provision_runner as runner

        with self.prepared_course() as (course, intent, authority, admission):
            request = self.request(intent, authority)
            calls = []
            test = self

            class Scheduler:
                def submit(self, script):
                    calls.append("submit")
                    return "123"

                def lookup(self, *args):
                    calls.append("lookup")
                    return [test.candidate(intent)]

                def job_text(self, job_id):
                    return test.held_job(intent)

                def release(self, job_id):
                    calls.append("release")

                def reconcile(self, receipt):
                    return {"status": "pending", "termination": "unverified", "job": receipt}

                def cancel(self, receipt):
                    return {"status": "cancellation_requested", "termination": "unverified", "job": receipt}

            phases = []

            def authorize(phase):
                phases.append(phase)
                return authority

            # Root creation is already exercised by the real transport tests;
            # this seam uses its actual prepared tree and actual durable journals.
            with (
                patch.object(runner, "absent_admission", return_value={}),
                patch.object(launch, "receive_transport", return_value=(course, {})),
                patch.object(launch, "make_prepared_admission", return_value=admission),
            ):
                result = runner.execute_remote(
                    request,
                    {},
                    authorize=authorize,
                    observe=lambda: "inert observation",
                    scheduler=Scheduler(),
                )
            self.assertEqual(phases, ["root", "submit", "release"])
            self.assertEqual(result["status"], "released")
            self.assertEqual(calls.count("submit"), 1)
            (course / "logs/cpu-123.log").write_bytes(b"inert log")
            for mode in ("reconcile", "cancel"):
                historical = runner.execute_remote(
                    request | {"mode": mode},
                    {},
                    authorize=lambda _: self.fail("historical lookup cannot release"),
                    observe=lambda: self.fail("historical lookup needs no new quota"),
                    scheduler=Scheduler(),
                )
                self.assertEqual(historical["termination"], "unverified")
            self.assertEqual(calls.count("submit"), 1)
            self.assertEqual(calls.count("release"), 1)

    def test_local_prepare_is_reviewable_while_disabled_and_uses_committed_plan(self):
        from scripts.slurm import pace_provision_runner as runner

        plan_path = self.source / "records/compute/pace-provisioning-plan.json"
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        original = Path(__file__).resolve().parents[2] / "records/compute/pace-provisioning-plan.json"
        fixture_plan = json.loads(original.read_bytes())
        fixture_plan["home_adoption_proposal"].update(authorized=False, owner_decision="pending")
        fixture_plan["provisioning_authorized"] = False
        plan_path.write_bytes(runner.canonical(fixture_plan))
        self.assertFalse(json.loads(plan_path.read_bytes())["home_adoption_proposal"]["authorized"])
        for args in (
            ["add", "records/compute/pace-provisioning-plan.json"],
            [
                "-c",
                "user.name=Inert Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "--quiet",
                "-m",
                "inert plan",
            ],
        ):
            subprocess.run(
                ["/usr/bin/git", "-C", str(self.source), *args],
                check=True,
                timeout=5,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        evidence = self.root / "runner-allocation.json"
        evidence.write_bytes(
            launch.canonical(
                {
                    "version": 1,
                    "filesystem": str(provision.COURSE.parent),
                    "observed_at": datetime.now(UTC).isoformat(),
                    "allocation_unit_upper_bound": 65536,
                    "source": "inert allocation fixture",
                }
            )
        )
        with patch.object(runner, "_bounded", side_effect=AssertionError("no network during prepare")):
            package = runner.prepare(
                self.source,
                self.root / "manual-package",
                allocation_evidence=evidence,
                allocation_evidence_sha256=runner.digest(evidence.read_bytes()),
                allocation_justification="Inert fixture; not real filesystem evidence.",
            )
        manifest = runner.decode((package / "manifest.json").read_bytes())
        for mode in runner.MODES:
            request, raw = runner._request(package, mode)
            self.assertEqual(manifest["requests"][mode], runner.digest(raw))
            self.assertFalse(
                json.loads(base64.b64decode(request["plan"]))["home_adoption_proposal"]["authorized"]
            )
            source, argv = runner.prepared_command(raw, request["operation"])
            self.assertEqual(manifest["commands"][mode], runner.digest(runner.canonical(argv)))
            compile(source, "inert prepared source", "exec")
        self.assertFalse((package / "launch-started.json").exists())

    def test_delayed_status_acquisition_shares_deadline_and_refuses_before_authority_response(self):
        from scripts.slurm import pace_provision_runner as runner

        authority = self.authority(self.intent)
        request = self.request(self.intent, authority)
        deadline = time.monotonic() + 0.15
        real_bounded = runner._bounded
        calls = []

        def acquire_command(argv, cwd, *, limit, deadline):
            calls.append((argv, deadline))
            # Actual owned subprocess blocks like a delayed CLI/GitHub child.
            return real_bounded(
                [sys.executable, "-I", "-S", "-c", "import time; time.sleep(10)"],
                cwd,
                limit=limit,
                deadline=deadline,
            )

        replies = runner.AuthorityReplies(
            request, lambda: runner.actual_status(self.source, deadline=deadline)
        )
        started = time.monotonic()
        with patch.object(runner, "_bounded", side_effect=acquire_command), self.assertRaises(TimeoutError):
            replies.feed(f"TEAM18-AUTH {request['operation']} root\n".encode())
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], deadline)
        self.assertEqual(replies.phase, 0)
        self.assertIsNone(replies.result)
        with patch.object(runner.subprocess, "Popen") as spawn, self.assertRaises(TimeoutError):
            real_bounded(["unused"], self.source, limit=10, deadline=deadline)
        spawn.assert_not_called()

    def test_local_authority_command_success_timeout_and_overflow(self):
        from scripts.slurm import pace_provision_runner as runner

        for _ in range(3):
            self.assertEqual(
                runner._bounded(
                    [sys.executable, "-I", "-S", "-c", "print('ok')"],
                    self.source,
                    limit=128,
                    deadline=time.monotonic() + 3,
                ),
                b"ok\n",
            )
        for program, limit, seconds, error in (
            ("import time; print('partial',flush=True); time.sleep(10)", 128, 0.1, TimeoutError),
            ("import time; print('x'*1024,flush=True); time.sleep(10)", 128, 3, ValueError),
            # EOF alone must not extend the deadline or count as successful exit.
            ("import os,time; os.close(1); time.sleep(10)", 128, 0.1, TimeoutError),
        ):
            with self.subTest(program=program), self.assertRaises(error):
                runner._bounded(
                    [sys.executable, "-I", "-S", "-c", program],
                    self.source,
                    limit=limit,
                    deadline=time.monotonic() + seconds,
                )

    def test_existing_local_receipt_does_not_consume_launch(self):
        from scripts.slurm import pace_provision_runner as runner

        authority = self.authority(self.intent)
        request = self.request(self.intent, authority)
        raw = runner.canonical(request)
        package = self.root / "receipt-preflight-package"
        package.mkdir(mode=0o700)
        (package / "request-launch.json").write_bytes(raw)
        _, argv = runner.prepared_command(raw, request["operation"])
        manifest = {
            "requests": {"launch": runner.digest(raw)},
            "commands": {"launch": runner.digest(runner.canonical(argv))},
            "source_commit": self.intent["source_commit"],
        }
        manifest_raw = runner.canonical(manifest)
        (package / "manifest.json").write_bytes(manifest_raw)
        (package / "review-requirements.json").write_bytes(
            runner.canonical(
                {
                    "version": 1,
                    "task": "T030",
                    "manifest_sha256": runner.digest(manifest_raw),
                    "source_commit": self.intent["source_commit"],
                    "verdict": "accept",
                }
            )
        )
        receipt = self.root / "existing-receipt"
        receipt.write_bytes(b"retained evidence")
        with (
            patch.object(runner.sys.stdin, "isatty", return_value=True),
            patch.object(runner, "__file__", str(self.source / runner.RUNNER_PATH)),
            patch.object(runner, "_verify_review"),
            patch.object(runner, "actual_status", side_effect=AssertionError("untouched attempt")),
            self.assertRaisesRegex(ValueError, "receipt already exists"),
        ):
            runner.operate(package, "launch", main=self.source, review=self.root / "review", receipt=receipt)
        self.assertEqual(receipt.read_bytes(), b"retained evidence")
        self.assertFalse((package / "launch-started.json").exists())


class CPUSchedulerTests(unittest.TestCase):
    """Version-matched scheduler grammar with wholly inert command observations."""

    fixture: ClassVar[CPULaunchTests]

    @classmethod
    def setUpClass(cls):
        cls.fixture = CPULaunchTests()
        cls.fixture.setUp()
        cls.addClassCleanup(cls.fixture.doCleanups)

    def setUp(self):
        from scripts.slurm import pace_cpu_scheduler

        self.api = pace_cpu_scheduler
        self.intent = copy.deepcopy(self.fixture.intent)
        self.name = self.intent["job_name"]
        self.receipt = {
            **CPULaunchTests.candidate(self.intent),
            "intent_sha256": hashlib.sha256(launch.canonical(self.intent)).hexdigest(),
            "script_sha256": hashlib.sha256(launch.render_cpu_batch(self.intent).encode()).hexdigest(),
        }
        self.commands: list[tuple[list[str], bytes | None]] = []
        self.responses: dict[str, list[str | runtime.CommandResult]] = {}

        def inert_run(argv, data, deadline, limit):
            self.commands.append((argv, data))
            self.assertLessEqual(deadline, time.monotonic() + 12)
            self.assertLessEqual(limit, 65_536)
            self.assertEqual(Path(argv[0]).parent, self.api.BIN)
            if argv[1:] == ["--version"]:
                value = self.api.VERSION + "\n"
            else:
                value = self.responses[Path(argv[0]).name].pop(0)
            if isinstance(value, runtime.CommandResult):
                return value
            return runtime.CommandResult("ok", 0, value.encode(), True, True, 12345)

        self.scheduler = self.api.Scheduler(self.intent, deadline=time.monotonic() + 120, run=inert_run)

    def queue(self, state="PENDING"):
        return f"123 {self.name} fbrunner3 3030262 ice-slurm {state}\n"

    def accounting(self, state="COMPLETED"):
        return (
            f"123|123|{self.name}|fbrunner3|3030262|ice-slurm|{state}|0:0|"
            "2026-11-01T10:01:00|2026-11-01T10:00:00\n"
        )

    def job_text(self):
        return f"JobId=123 JobName={self.name} UserId=fbrunner3(3030262) Requeue=0 Restarts=0\n"

    def effects(self):
        return [(argv, data) for argv, data in self.commands if argv[1:] != ["--version"]]

    def test_queue_requires_full_name_whole_id_uid_and_cluster(self):
        self.assertEqual(self.api.queue_rows(self.queue(), self.name)[0]["id"], "123")
        self.assertEqual(self.api.queue_rows("", self.name), [])
        for raw in (
            self.queue() * 2,
            self.queue().replace("123 ", "123.batch "),
            self.queue().replace("123 ", "123_7 "),
            self.queue().replace(self.name, self.name[:10] + "+"),
            self.queue().replace("3030262", "3030263"),
            self.queue().replace("ice-slurm", "different-cluster"),
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.api.queue_rows(raw, self.name)

    def test_accounting_accepts_only_one_exact_allocation_with_termination_time(self):
        row = self.api.accounting_row(self.accounting("CANCELLED by 3030262"), "123", self.name)
        self.assertEqual(row["state"], "CANCELLED")
        self.assertEqual(self.api.accounting_row("", "123", self.name), None)
        for raw in (
            self.accounting() * 2,
            self.accounting().replace("123|123|", "123.batch|123.batch|"),
            self.accounting().replace("123|123|", "123|123_7|"),
            self.accounting().replace("123|123|", "123|123+1|"),
            self.accounting().replace(self.name, self.name[:8]),
            self.accounting().replace("COMPLETED", "COMPLE+"),
            self.accounting().replace("2026-11-01T10:01:00", "Unknown"),
            self.accounting().replace("3030262", "3030263"),
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.api.accounting_row(raw, "123", self.name)

    def test_interrupted_submit_is_one_invocation_followed_by_exact_lookup(self):
        self.responses = {
            "sbatch": [runtime.CommandResult("timeout", None, b"", True, True, 12345)],
            "squeue": [self.queue()],
        }
        script = launch.render_cpu_batch(self.intent)
        with self.assertRaises(ValueError):
            self.scheduler.submit(script)
        found = self.scheduler.lookup(self.name, "fbrunner3", "ice-slurm")
        self.assertEqual(found, [CPULaunchTests.candidate(self.intent)])
        effects = self.effects()
        self.assertEqual([Path(argv[0]).name for argv, _ in effects], ["sbatch", "squeue"])
        self.assertEqual(effects[0][1], script.encode())
        self.assertIn("--user=fbrunner3", effects[1][0])
        self.assertIn(f"--name={self.name}", effects[1][0])
        self.assertIn("--clusters=ice-slurm", effects[1][0])

    def test_empty_or_ambiguous_submission_lookup_stays_uncertain(self):
        for raw in ("", self.queue() * 2):
            self.responses = {"squeue": [raw]}
            with self.assertRaises(ValueError):
                self.scheduler.lookup(self.name, "fbrunner3", "ice-slurm")
        self.assertTrue(all(Path(argv[0]).name == "squeue" for argv, _ in self.effects()))

    def test_cancel_mismatch_or_stale_receipt_never_sends_scancel(self):
        self.responses = {"squeue": [self.queue().replace("123 ", "124 ")]}
        with self.assertRaises(ValueError):
            self.scheduler.cancel(self.receipt)
        self.assertEqual([Path(argv[0]).name for argv, _ in self.effects()], ["squeue"])
        self.commands.clear()
        with self.assertRaises(ValueError):
            self.scheduler.cancel({**self.receipt, "script_sha256": "0" * 64})
        self.assertEqual(self.commands, [])

    def test_successful_scancel_and_missing_accounting_remain_unknown(self):
        self.responses = {
            "squeue": [self.queue(), ""],
            "scontrol": [self.job_text()],
            "scancel": [""],
            "sacct": [""],
        }
        before = copy.deepcopy(self.receipt)
        result = self.scheduler.cancel(self.receipt)
        self.assertEqual(self.receipt, before)
        self.assertEqual(result["cancel_request"], "requested")
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(result["scheduler_stopped"])
        cancel = next(argv for argv, _ in self.effects() if Path(argv[0]).name == "scancel")
        self.assertEqual(
            cancel[1:],
            ["--clusters=ice-slurm", "--user=fbrunner3", f"--name={self.name}", "123"],
        )
        self.assertEqual(
            [e["tool"] for e in result["evidence"]], ["squeue", "scontrol", "scancel", "squeue", "sacct"]
        )

    def test_terminal_parent_proof_and_conflicting_controller_observation(self):
        self.responses = {"squeue": ["", self.queue("RUNNING")], "sacct": [self.accounting()] * 2}
        terminal = self.scheduler.reconcile(self.receipt)
        self.assertEqual(terminal["status"], "terminal")
        self.assertTrue(terminal["scheduler_stopped"])
        self.assertEqual(terminal["allocation"]["end"], "2026-11-01T10:01:00")
        conflict = self.scheduler.reconcile(self.receipt)
        self.assertEqual(conflict["status"], "unknown")
        self.assertFalse(conflict["scheduler_stopped"])
        self.assertEqual(conflict["reason"], "controller_accounting_disagree")
        accounting = next(argv for argv, _ in self.effects() if Path(argv[0]).name == "sacct")
        for flag in ("--allocations", "--duplicates", "--uid=3030262", "--jobs=123"):
            self.assertIn(flag, accounting)

    def test_pending_is_active_but_terminal_queue_without_accounting_is_unknown(self):
        self.responses = {"squeue": [self.queue(), self.queue("COMPLETED")], "sacct": ["", ""]}
        self.assertEqual(self.scheduler.reconcile(self.receipt)["status"], "active")
        self.assertEqual(self.scheduler.reconcile(self.receipt)["status"], "unknown")

    def test_reconcile_results_pass_protocol_and_survive_failed_pty_sessions(self):
        import pty

        from scripts.slurm import pace_manual_transport as transport
        from scripts.slurm import pace_provision_runner as runner

        request: dict[str, Any] = {
            "version": 1,
            "mode": "reconcile",
            "operation": "cc94ce30-2990-479d-a168-ad0ad90aea0b",
            "intent": self.intent,
        }
        raw = runner.canonical(request)
        spec = transport.TransferSpec(request["operation"], len(raw), runner.digest(raw))
        cases: tuple[tuple[str, dict[str, list[str | runtime.CommandResult]], str], ...] = (
            ("terminal", {"squeue": [""], "sacct": [self.accounting()]}, "terminal"),
            ("active", {"squeue": [self.queue()], "sacct": [""]}, "active"),
            ("unknown", {"squeue": [""], "sacct": [""]}, "unknown"),
            (
                "timeout",
                {"squeue": [runtime.CommandResult("timeout", None, b"", True, True, 12345)]},
                "unknown",
            ),
        )
        for name, responses, status in cases:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temporary:
                self.responses = responses
                self.scheduler.evidence.clear()
                result = self.scheduler.reconcile(self.receipt) | {
                    "version": 1,
                    "operation": request["operation"],
                    "attempt_id": self.intent["attempt_id"],
                    "mode": request["mode"],
                }
                self.assertEqual(result["status"], status)
                if name == "timeout":
                    self.assertIsNone(result["evidence"][0]["exit"])
                    self.assertEqual(result["reason"], "unavailable_or_mismatched_scheduler_evidence")
                else:
                    accounting = next(item for item in result["evidence"] if item["tool"] == "sacct")
                    self.assertIn("--format=" + self.api.ACCOUNT_FORMAT, accounting["args"])
                body = runner.canonical(result)
                frame = (
                    f"TEAM18-RESULT {request['operation']} {runner.digest(body)} ".encode()
                    + base64.b64encode(body)
                    + b"\n"
                )
                replies = runner.AuthorityReplies(request, lambda: self.fail("no launch authority"))
                for offset in range(0, len(frame), 37):
                    self.assertEqual(replies.feed(frame[offset : offset + 37]), b"")
                self.assertEqual(replies.result, result)

                output = frame + b"PRIVATE-UNFRAMED-DIAGNOSTIC\n"
                program = (
                    transport.bootstrap_source(spec) + f"\nimport os\nos.write(1,{output!r})\nos._exit(1)\n"
                )
                master, terminal = pty.openpty()
                receipt = Path(temporary).resolve() / "failed-session.json"
                try:
                    with (
                        patch.object(runner.sys, "stdin", SimpleNamespace(fileno=lambda fd=terminal: fd)),
                        patch.object(runner.sys, "stdout", SimpleNamespace(buffer=io.BytesIO())),
                        self.assertRaisesRegex(ValueError, "Unexpected runner application output"),
                    ):
                        runner._run_session(
                            request,
                            raw,
                            [sys.executable, "-I", "-S", "-B", "-c", program],
                            receipt,
                            lambda: self.fail("no launch authority"),
                            time.monotonic() + 5,
                        )
                finally:
                    os.close(master)
                    os.close(terminal)
                stored = runner.decode(receipt.read_bytes())
                self.assertEqual((stored["status"], stored["termination"]), ("unknown", "unverified"))
                self.assertNotIn("scheduler_stopped", stored)
                self.assertEqual(stored["validated_application_result"], result)
                self.assertEqual(stored["local_transport"]["status"], "failed")
                self.assertTrue(stored["local_transport"]["upload_verified"])
                self.assertEqual(stored["local_transport"]["authority_replies_prepared"], [])
                self.assertNotIn(b"PRIVATE", receipt.read_bytes())

    def test_reconcile_protocol_rejects_invalid_exit_statuses_and_percent_arguments(self):
        from scripts.slurm import pace_provision_runner as runner

        request = {
            "mode": "reconcile",
            "operation": "cc94ce30-2990-479d-a168-ad0ad90aea0b",
            "intent": self.intent,
        }
        self.responses = {"squeue": [""], "sacct": [""]}
        original = self.scheduler.reconcile(self.receipt) | {
            "version": 1,
            "operation": request["operation"],
            "attempt_id": self.intent["attempt_id"],
            "mode": request["mode"],
        }
        for changes in (
            {"exit": None},
            {"exit": True},
            {"exit": 1},
            {"status": "timeout", "exit": False},
            {"args": ["--format=" + self.api.ACCOUNT_FORMAT + "%"]},
            {"args": ["--unreviewed=%20"]},
        ):
            with self.subTest(changes=changes):
                result = copy.deepcopy(original)
                result["evidence"][1].update(changes)
                body = runner.canonical(result)
                frame = (
                    f"TEAM18-RESULT {request['operation']} {runner.digest(body)} ".encode()
                    + base64.b64encode(body)
                    + b"\n"
                )
                replies = runner.AuthorityReplies(request, lambda: self.fail("no launch authority"))
                with self.assertRaisesRegex(ValueError, "Invalid scheduler evidence"):
                    replies.feed(frame)
                self.assertIsNone(replies.result)

    def test_reconcile_aged_out_job_uses_name_and_keeps_queue_failures_unknown(self):
        observed_run = self.scheduler.run

        def aged_out_run(argv, data, deadline, limit):
            if Path(argv[0]).name == "squeue" and "--jobs=123" in argv:
                self.commands.append((argv, data))
                return runtime.CommandResult(
                    "nonzero", 1, b"slurm_load_jobs error: Invalid job id specified\n", True, True, 12345
                )
            return observed_run(argv, data, deadline, limit)

        self.scheduler.run = aged_out_run
        self.responses = {"squeue": [""], "sacct": [self.accounting()]}
        result = self.scheduler.reconcile(self.receipt)
        self.assertEqual(result["status"], "terminal")
        self.assertTrue(result["scheduler_stopped"])
        queue = self.effects()[0][0]
        for flag in (f"--name={self.name}", "--user=fbrunner3", "--clusters=ice-slurm"):
            self.assertIn(flag, queue)
        self.assertNotIn("--jobs=123", queue)
        for observation in (
            self.queue().replace("123 ", "124 "),
            runtime.CommandResult("nonzero", 1, b"controller unavailable\n", True, True, 12345),
        ):
            with self.subTest(observation=observation):
                self.commands.clear()
                self.responses = {"squeue": [observation], "sacct": [self.accounting()]}
                result = self.scheduler.reconcile(self.receipt)
                self.assertEqual(result["status"], "unknown")
                self.assertFalse(result["scheduler_stopped"])
                self.assertEqual([Path(argv[0]).name for argv, _ in self.effects()], ["squeue"])

    def test_unapproved_script_or_elapsed_deadline_prevents_commands(self):
        with self.assertRaises(ValueError):
            self.scheduler.submit("#!/bin/sh\ntrue\n")
        self.scheduler.deadline = time.monotonic() - 1
        with self.assertRaises(ValueError):
            self.scheduler.submit(launch.render_cpu_batch(self.intent))
        self.assertEqual(self.commands, [])

    def test_retained_error_evidence_fits_transport_after_json_escaping(self):
        self.responses = {"squeue": ["\t" * 16_384]}
        result = self.scheduler.reconcile(self.receipt)
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(result["scheduler_stopped"])
        self.assertLess(len(json.dumps(result).encode()), 60_000)
        self.assertEqual(result["evidence"][0]["stdout"], "\t" * 16_384)

    @unittest.skipUnless(sys.platform == "linux", "Linux non-reaping waitid supervision")
    def test_native_stdin_runner_is_bounded_and_reaps_its_owned_inert_child(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            tool = root / "sbatch"
            tool.write_text(
                f"#!{sys.executable}\nimport sys\n"
                "data = sys.stdin.buffer.read()\n"
                "sys.stdout.buffer.write(data)\n"
            )
            tool.chmod(0o700)
            with (
                patch.object(self.api, "BIN", root),
                patch.object(provision, "COURSE", root),
                patch.object(provision, "_target"),
                patch.object(provision.metadata, "trusted_executable", return_value=True),
            ):
                result = self.api._native_run([str(tool)], b"inert stdin", time.monotonic() + 3, 64)
                self.assertEqual(result.status, "ok")
                self.assertEqual(result.output, b"inert stdin")
                self.assertTrue(result.group_cleanup_signalled and result.direct_child_reaped)
                capped = self.api._native_run([str(tool)], b"x" * 128, time.monotonic() + 3, 32)
                self.assertEqual(capped.status, "output_limit")
                self.assertEqual(len(capped.output), 32)
                self.assertTrue(capped.group_cleanup_signalled and capped.direct_child_reaped)


class IndependentAttemptStatusTests(unittest.TestCase):
    """Scheduler command boundaries are inert; no PACE or credential access."""

    def setUp(self):
        from scripts.slurm import pace_attempt_status as api
        from scripts.slurm import pace_cpu_scheduler as cpu

        self.api, self.cpu = api, cpu
        self.name = "team18-cpu-c79f0912ff96"
        self.bounds = {"start": "2026-11-10T00:00:00", "end": "2026-11-10T22:00:00"}
        self.queue = f"123 {self.name} fbrunner3 {provision.UID} ice-slurm PENDING\n".encode()
        self.account = f"123|123|{self.name}|fbrunner3|{provision.UID}|ice-slurm|PENDING|0:0|Unknown|2026-11-10T17:00:00\n".encode()
        self.calls = []

    def collect(self, responses):
        def run(argv, data, deadline, limit):
            self.calls.append(argv)
            self.assertIsNone(data)
            self.assertLessEqual(limit, 16384)
            tool = Path(argv[0]).name
            self.assertIn(tool, {"squeue", "sacct"})
            seconds = 12 if argv[1:] == ["--version"] else 30
            self.assertLessEqual(deadline, time.monotonic() + seconds)
            if argv[1:] == ["--version"]:
                return runtime.CommandResult("ok", 0, (self.cpu.VERSION + "\n").encode(), True, True, 1)
            status, code, raw = responses[tool]
            return runtime.CommandResult(status, code, raw, True, True, 1)

        result = self.api.collect(self.name, self.bounds, deadline=time.monotonic() + 150, run=run)
        self.api.validate(result, self.name, self.bounds)
        return result

    def test_timeout_is_independent_in_both_directions_with_fixed_accounting_window(self):
        for failed in ("squeue", "sacct"):
            responses = {"squeue": ("ok", 0, self.queue), "sacct": ("ok", 0, self.account)}
            responses[failed] = ("timeout", -9, b"")
            self.calls.clear()
            result = self.collect(responses)
            items = {item["tool"]: item for item in result["queries"]}
            self.assertEqual(items[failed]["query"]["status"], "timeout")
            other = "sacct" if failed == "squeue" else "squeue"
            self.assertEqual(items[other]["state"], "matched")
            self.assertEqual(len(self.calls), 4)
            account_args = next(
                args for args in self.calls if Path(args[0]).name == "sacct" and "--version" not in args
            )
            self.assertIn("--starttime=2026-11-10T00:00:00", account_args)
            self.assertIn("--endtime=2026-11-10T22:00:00", account_args)
            self.assertIn("--duplicates", account_args)
            self.assertIn("held_jobs_may_lack_eligible_time", result["coverage"])
            self.assertEqual(result["identity_consistency"], "unresolved")

    def test_ambiguous_mismatched_missing_and_out_of_window_records(self):
        for bad in (
            self.account * 2,
            self.account.replace(b"fbrunner3", b"foreign"),
            self.account.replace(b"2026-11-10T17:00:00", b"2026-11-09T17:00:00"),
            self.account.replace(b"123|123", b"123.batch|123.batch"),
        ):
            result = self.collect({"squeue": ("ok", 0, self.queue), "sacct": ("ok", 0, bad)})
            self.assertEqual(result["queries"][1]["state"], "invalid")
            self.assertEqual(result["queries"][1]["candidates"], [])
        for tool in ("squeue", "sacct"):
            responses = {"squeue": ("ok", 0, b""), "sacct": ("ok", 0, b"")}
            responses[tool] = ("nonzero", 1, b"private scheduler error")
            result = self.collect(responses)
            self.assertNotIn("private scheduler error", json.dumps(result))
            self.assertEqual(result["identity_consistency"], "unresolved")
        result = self.collect(
            {
                "squeue": ("ok", 0, self.queue),
                "sacct": ("ok", 0, self.account.replace(b"123|123", b"124|124")),
            }
        )
        self.assertEqual(result["identity_consistency"], "conflict")

    def test_schema_rejects_fabricated_success_changed_arguments_or_candidate(self):
        result = self.collect({"squeue": ("ok", 0, self.queue), "sacct": ("ok", 0, self.account)})
        for mutate in (
            lambda x: x["queries"][0]["query"].update(status="timeout"),
            lambda x: x["queries"][1]["version"].update(stdout_sha256="a" * 64),
            lambda x: x["queries"][1]["query"]["args"].append("--jobs=777"),
            lambda x: x["queries"][1]["candidates"][0].update(principal="foreign"),
            lambda x: x["queries"][0]["query"].update(stdout="private"),
        ):
            changed = copy.deepcopy(result)
            mutate(changed)
            with self.assertRaises(ValueError):
                self.api.validate(changed, self.name, self.bounds)

    def test_accounting_timestamps_are_sanitized_for_nonterminal_jobs(self):
        valid = self.collect({"squeue": ("ok", 0, self.queue), "sacct": ("ok", 0, self.account)})
        for field, bad in (
            ("end", "PRIVATE-DIAGNOSTIC"),
            ("end", "unknown"),
            ("end", "2026-11-10T1:00:00"),
            ("end", "2026-13-10T17:00:00"),
            ("submit", "Unknown"),
            ("submit", "2026-11-10T1:00:00"),
        ):
            with self.subTest(field=field, bad=bad):
                original = b"Unknown" if field == "end" else b"2026-11-10T17:00:00"
                raw = self.account.replace(original, bad.encode())
                result = self.collect({"squeue": ("ok", 0, self.queue), "sacct": ("ok", 0, raw)})
                self.assertEqual(result["queries"][1]["state"], "invalid")
                self.assertEqual(result["queries"][1]["candidates"], [])
                self.assertNotIn("PRIVATE-DIAGNOSTIC", json.dumps(result))
                changed = copy.deepcopy(valid)
                changed["queries"][1]["candidates"][0][field] = bad
                with self.assertRaises(ValueError):
                    self.api.validate(changed, self.name, self.bounds)
        raw = self.account.replace(b"Unknown", b"2026-11-10T18:00:00")
        result = self.collect({"squeue": ("ok", 0, self.queue), "sacct": ("ok", 0, raw)})
        self.assertEqual(result["queries"][1]["state"], "matched")


class AttemptObserverRunnerTests(unittest.TestCase):
    """Trusted local fixtures only: no remote transport or research code execution."""

    def setUp(self):
        from scripts.slurm import pace_attempt_observer_runner as api
        from scripts.slurm import pace_provision_runner as runner

        self.api, self.runner = api, runner
        self.fixture = ProvisionRunnerTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.root, self.source = self.fixture.root, self.fixture.source
        self.original = self.root / "original"
        self.original.mkdir(mode=0o700)
        raw, manifest_raw, _ = self.fixture.observation_input(
            self.fixture.intent, self.fixture.authority(self.fixture.intent)
        )
        old = runner.decode(raw)
        recovery = old | {"mode": "reconcile", "operation": "30c146f6-c8f5-48d2-a22a-458c69074cb0"}
        manifest = runner.decode(manifest_raw)
        manifest["requests"]["reconcile"] = runner.digest(runner.canonical(recovery))
        manifest_raw = runner.canonical(manifest)
        records = {
            "request-launch.json": raw,
            "request-reconcile.json": runner.canonical(recovery),
            "manifest.json": manifest_raw,
            "review-requirements.json": runner.canonical(
                {
                    "version": 1,
                    "task": "T030",
                    "verdict": "accept",
                    "source_commit": old["intent"]["source_commit"],
                    "manifest_sha256": runner.digest(manifest_raw),
                }
            ),
            "launch-started.json": runner.canonical(
                {
                    "version": 1,
                    "operation": old["operation"],
                    "request_sha256": runner.digest(raw),
                }
            ),
        }
        for name, data in records.items():
            runner._write(self.original / name, data)
        self.launch_receipt, self.reconciliation_receipt = (
            self.root / "launch.json",
            self.root / "reconcile.json",
        )
        for path, request in ((self.launch_receipt, old), (self.reconciliation_receipt, recovery)):
            runner._write(
                path,
                runner.canonical(
                    {
                        "version": 1,
                        "operation": request["operation"],
                        "mode": request["mode"],
                        "attempt_id": old["intent"]["attempt_id"],
                        "status": "unknown",
                        "termination": "unverified",
                    }
                ),
            )
        self.original_bytes = {
            p: p.read_bytes()
            for p in (*self.original.iterdir(), self.launch_receipt, self.reconciliation_receipt)
        }
        repository = Path(__file__).resolve().parents[2]
        for name in api.MODULE_FILES | api.CLIENT_FILES:
            shutil.copyfile(repository / name, self.source / name)
        for args in (
            ["add", "."],
            [
                "-c",
                "user.name=Inert Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "--quiet",
                "-m",
                "observer fixture",
            ],
        ):
            subprocess.run(
                ["/usr/bin/git", "-C", str(self.source), *args], check=True, capture_output=True, timeout=5
            )
        self.receipt, self.package = self.root / "observed.json", self.root / "observation"
        api.prepare_observation(
            self.source,
            self.original,
            self.package,
            launch_receipt=self.launch_receipt,
            reconciliation_receipt=self.reconciliation_receipt,
            receipt=self.receipt,
            author_session="8f4116b6-c693-45cd-957d-8c73bde8b7c2",
            epoch=8,
            pr=130,
            window_start="2026-11-01T00:00:00",
            window_end="2026-11-02T00:00:00",
        )
        self.raw = (self.package / "request.json").read_bytes()
        self.request = runner.decode(self.raw)
        self.status = runner.decode(self.fixture.authority(self.fixture.intent).status_snapshot)
        task = self.status["tasks"][0]
        task["epoch"] = 8
        task["lease"]["session"] = self.request["reservation"]["session"]
        task["submission"].update(pr=130, head=self.request["source_commit"])

    def inputs(self):
        with patch.object(
            self.api, "__file__", str(self.source / "scripts/slurm/pace_attempt_observer_runner.py")
        ):
            return self.api._inputs(
                self.package, self.original, self.launch_receipt, self.reconciliation_receipt, self.receipt
            )

    def result(self):
        return self.api._base_result(self.request) | {
            "observation": {
                "version": 1,
                "purpose": "original-attempt-observation",
                "status": "unknown",
                "termination": "unverified",
                "stages": [{"stage": "original_binding", "state": "invalid"}],
            }
        }

    def frame(self, result=None):
        raw = self.runner.canonical(self.result() if result is None else result)
        return (
            f"TEAM18-OBSERVATION {self.request['operation']} {self.runner.digest(raw)} ".encode()
            + base64.b64encode(raw)
            + b"\n"
        )

    def observe(self):
        return self.api.observe_existing(
            self.package,
            self.original,
            launch_receipt=self.launch_receipt,
            reconciliation_receipt=self.reconciliation_receipt,
            main=self.source,
            original_review=self.root / "original-review.json",
            review=self.root / "observer-review.json",
            receipt=self.receipt,
        )

    def test_preparation_pins_current_code_and_preserves_consumed_artifacts(self):
        request, _, _, required = self.inputs()
        self.assertEqual(set(request["modules"]), self.api.MODULE_FILES)
        self.assertEqual(set(required["controller_files"]), self.api.MODULE_FILES | self.api.CLIENT_FILES)
        self.assertEqual(required["receipt"], str(self.receipt))
        self.assertNotEqual(request["source_commit"], self.fixture.intent["source_commit"])
        self.assertNotEqual(
            request["operation"],
            self.runner.decode(self.original_bytes[self.original / "request-launch.json"])["operation"],
        )
        self.assertEqual({p: p.read_bytes() for p in self.original_bytes}, self.original_bytes)
        self.assertNotIn("scripts/slurm/pace_attempt_observer_runner.py", provision.FILES)
        self.assertFalse((self.package / "observation-started.json").exists())
        self.assertFalse(self.receipt.exists())

    def test_current_authority_is_separate_from_original_launch_and_refuses_changes(self):
        authority = self.api.current_authority(self.runner.canonical(self.status), self.request)
        self.assertEqual(authority["ledger_head"], self.status["ledger_head"])
        for field, value in (("state", "done"), ("epoch", 7), ("epoch", True)):
            changed = copy.deepcopy(self.status)
            changed["tasks"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.api.current_authority(self.runner.canonical(changed), self.request)
        for section, field, value in (
            ("lease", "actor", "other"),
            ("lease", "session", "other"),
            ("submission", "pr", 111),
            ("submission", "head", self.fixture.intent["source_commit"]),
        ):
            changed = copy.deepcopy(self.status)
            changed["tasks"][0][section][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.api.current_authority(self.runner.canonical(changed), self.request)
        for server_time in (1, int(time.time()) + 120):
            with self.assertRaises(ValueError):
                self.api.current_authority(
                    self.runner.canonical(self.status | {"server_time": server_time}), self.request
                )

    def test_command_review_binds_new_pr_and_excludes_current_author(self):
        required = self.inputs()[3]
        reviewer = "0fcfa858-74cf-4281-97c6-62935b97c6b0"
        review = required | {
            "reviewer_session": reviewer,
            "review_source": "https://github.com/florinbrunner/python-test-anchoring/pull/130#issuecomment-1234",
        }
        path = self.root / "review.json"
        path.write_bytes(self.runner.canonical(review))
        marker = "T030 command review SHA256: " + self.runner.digest(
            self.runner.canonical({key: value for key, value in review.items() if key != "review_source"})
        )
        comment = {
            "user": {"login": "florinbrunner"},
            "body": marker,
            "issue_url": "https://api.github.com/repos/florinbrunner/python-test-anchoring/issues/130",
        }

        def verify():
            return self.api._verify_observation_review(
                self.package,
                path,
                self.source,
                deadline=time.monotonic() + 5,
                requirements=required,
                excluded_sessions=(required["author_session"],),
            )

        with patch.object(self.runner, "_bounded", return_value=json.dumps(comment).encode()):
            self.assertEqual(verify(), review)
            for change in (
                {"reviewer_session": required["author_session"]},
                {
                    "review_source": "https://github.com/florinbrunner/python-test-anchoring/pull/110#issuecomment-1234"
                },
                {"accounting_window": {"start": "2026-11-01T00:00:00", "end": "2026-11-03T00:00:00"}},
            ):
                path.write_bytes(self.runner.canonical(review | change))
                with self.assertRaises(ValueError):
                    verify()
            path.write_bytes(self.runner.canonical(review))
        with patch.object(
            self.runner,
            "_bounded",
            return_value=json.dumps(
                comment | {"issue_url": comment["issue_url"].replace("130", "110")}
            ).encode(),
        ):
            with self.assertRaises(ValueError):
                verify()

    def test_changed_original_or_current_source_is_refused_before_transport(self):
        self.launch_receipt.chmod(0o600)
        self.launch_receipt.write_bytes(
            self.original_bytes[self.launch_receipt].replace(b'"unknown"', b'"success"')
        )
        with self.assertRaises(ValueError):
            self.inputs()
        self.launch_receipt.write_bytes(self.original_bytes[self.launch_receipt])
        (self.source / "scripts/slurm/pace_attempt_observer.py").write_text(
            "raise AssertionError('changed')\n"
        )
        with self.assertRaisesRegex(ValueError, "clean"):
            self.inputs()

    def test_result_parser_handles_fragmented_frames_and_exact_ssh_close(self):
        for frame_ending in (b"\n", b"\r\n"):
            for close_ending in (b"\n", b"\r\n", b"\r\r\n"):
                with self.subTest(frame_ending=frame_ending, close_ending=close_ending):
                    parser = self.api.ObservationReplies(self.request)
                    data = (
                        self.frame()[:-1]
                        + frame_ending
                        + b"Connection to factcheck-hetzner closed."
                        + close_ending
                    )
                    for i in range(0, len(data), 17):
                        self.assertEqual(parser.feed(data[i : i + 17]), b"")
                    self.assertEqual(parser.result, self.result())
                    self.assertEqual(parser.diagnostics, ["ssh_connection_closed"])

    def test_result_parser_refuses_extra_crs_authority_and_unexpected_diagnostics(self):
        for ending in (b"\r\r\n", b"\r\r\r\n"):
            parser = self.api.ObservationReplies(self.request)
            with self.subTest(frame_ending=ending), self.assertRaises(ValueError):
                parser.feed(self.frame()[:-1] + ending)
            self.assertIsNone(parser.result)
        close = b"Connection to factcheck-hetzner closed.\r\r\n"
        for bad in (
            self.frame(),
            b"TEAM18-AUTH x root\n",
            b"sbatch --hold\n",
            b"private stdout\n",
            b"Connection to factcheck-hetzner closed.\r\r\r\n",
            b"Connection to another-host closed.\r\r\n",
            b"Connection to factcheck-hetzner closed. trailing\n",
            close + close,
        ):
            parser = self.api.ObservationReplies(self.request)
            parser.feed(self.frame())
            with self.subTest(output=bad):
                for i in range(0, len(bad), 17):
                    parser.feed(bad[i : i + 17])
            self.assertTrue(parser.tail_failed)
            self.assertGreater(parser.tail_bytes, 0)
            self.assertEqual(parser.result, self.result())
        parser = self.api.ObservationReplies(self.request)
        with self.assertRaises(ValueError):
            parser.feed(close)
        self.assertIsNone(parser.result)

    def test_result_schema_refuses_raw_facts_foreign_identity_and_job_control(self):
        for changes in ({"extra": "secret"}, {"status": "success"}, {"operation": "foreign"}):
            with self.assertRaises(ValueError):
                self.api.validate_result(self.result() | changes, self.request)
        for observation_changes in (
            {"raw_stdout": "secret"},
            {"stages": [{"stage": "release", "state": "ok"}]},
            {"stages": [{"stage": "original_binding", "state": "ok"}] * 2},
            {"exports": {"foreign": {"state": "absent"}}},
            {
                "scheduler_evidence": [
                    {
                        "tool": "scancel",
                        "args": [],
                        "status": "ok",
                        "exit": 0,
                        "stdout_bytes": 0,
                        "stdout_sha256": "a" * 64,
                    }
                ]
            },
        ):
            value = self.result()
            value["observation"].update(observation_changes)
            with self.subTest(changes=observation_changes), self.assertRaises(ValueError):
                self.api.validate_result(value, self.request)

    def test_fixed_loader_uses_only_reviewed_current_modules_and_old_modules_are_data(self):
        from scripts.slurm import pace_manual_transport as transport

        request = copy.deepcopy(self.request)
        old = self.runner.decode(base64.b64decode(request["originals"]["launch_request"]))
        for name in old["modules"]:
            data = b"raise AssertionError('original modules must not execute')\n"
            old["modules"][name] = base64.b64encode(data).decode()
            old["intent"]["input_files"][name] = self.runner.digest(data)
        old["intent"]["inputs_sha256"] = provision.ReviewedInputs(
            old["intent"]["input_files"], old["intent"]["allocation_unit_upper_bound"]
        ).digest()
        old["intent"]["transport_files"] = {
            f"checkouts/pilot/{name}": digest for name, digest in old["intent"]["input_files"].items()
        }
        old_raw = self.runner.canonical(old)
        manifest = self.runner.decode(base64.b64decode(request["originals"]["manifest"]))
        manifest["intent_sha256"] = self.runner.digest(self.runner.canonical(old["intent"]))
        manifest["requests"]["launch"] = self.runner.digest(old_raw)
        for key, raw in (("launch_request", old_raw), ("manifest", self.runner.canonical(manifest))):
            request["originals"][key] = base64.b64encode(raw).decode()
            request["original_hashes"][key] = self.runner.digest(raw)
        name = "scripts/slurm/pace_attempt_observer.py"
        # The reviewed current fixture stops before any target/filesystem access.
        code = (
            base64.b64decode(request["modules"][name])
            + b"\ndef observe_original_attempt(*args, **kwargs):\n return {'version':1,'purpose':'original-attempt-observation','status':'unknown','termination':'unverified','stages':[{'stage':'original_binding','state':'invalid'}]}\n"
        )
        request["modules"][name] = base64.b64encode(code).decode()
        request["module_hashes"][name] = self.runner.digest(code)
        raw = self.runner.canonical(request)
        self.api._request(raw)
        program, _ = self.api.prepared_command(raw, request)
        spec = transport.TransferSpec(request["operation"], len(raw), self.runner.digest(raw))
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", program],
            input=transport.encode_frame(raw, spec),
            capture_output=True,
            timeout=5,
            cwd=self.root,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        parser = self.api.ObservationReplies(request)
        # Bootstrap upload markers are consumed by the relay in production.
        frame = next(
            line
            for line in result.stdout.splitlines(keepends=True)
            if line.startswith(b"TEAM18-OBSERVATION ")
        )
        parser.feed(frame)
        self.assertIsNotNone(parser.result)
        self.assertNotIn("error", parser.result)

        import pty

        for label, tail, exit_code in (
            ("prepared", b"", 0),
            ("prepared-error-tail", b"unrecognized secret\n", 7),
        ):
            # An inert local gateway adds a second PTY, like the real confined route.
            child_program = (
                program.replace(
                    "from __future__ import annotations\n",
                    "from __future__ import annotations\nimport termios;attrs=termios.tcgetattr(0);attrs[3] &= ~(termios.ECHO|termios.ECHONL);termios.tcsetattr(0,termios.TCSANOW,attrs)\n",
                    1,
                )
                + f"\nsys.stdout.buffer.write({tail!r});sys.stdout.buffer.flush();sys.exit({exit_code})\n"
            )
            gateway = "import pty,sys,os,termios;attrs=termios.tcgetattr(1);attrs[1] &= ~termios.OPOST;termios.tcsetattr(1,termios.TCSANOW,attrs);code=pty.spawn([sys.executable,'-I','-S','-B','-c',sys.argv[1]]);sys.exit(os.waitstatus_to_exitcode(code))"
            master, terminal = pty.openpty()
            receipt = self.root / (label + ".json")
            try:
                with (
                    patch.object(self.api.sys, "stdin", SimpleNamespace(fileno=lambda fd=terminal: fd)),
                    patch.object(self.api.sys, "stdout", SimpleNamespace(buffer=io.BytesIO())),
                ):
                    argv = [sys.executable, "-I", "-S", "-B", "-c", gateway, child_program]
                    if tail:
                        with self.assertRaises(ValueError):
                            self.api._run_session(request, raw, argv, receipt, time.monotonic() + 8)
                    else:
                        self.api._run_session(request, raw, argv, receipt, time.monotonic() + 8)
            finally:
                os.close(master)
                os.close(terminal)
            saved = self.runner.decode(receipt.read_bytes())
            self.assertEqual(saved["local_transport"]["exit_code"], exit_code)
            self.assertEqual(saved["local_transport"]["status"], "failed" if tail else "complete")
            self.assertEqual("validated_application_result" in saved, bool(tail))
            self.assertNotIn(b"unrecognized secret", receipt.read_bytes())

    def test_one_shot_marker_survives_failure_including_missing_receipt(self):
        prepared = self.inputs()
        with (
            patch.object(self.api.sys, "stdin", SimpleNamespace(isatty=lambda: True)),
            patch.object(self.api, "_inputs", return_value=prepared),
            patch.object(self.runner, "_verify_review"),
            patch.object(self.api, "_verify_observation_review") as reviews,
            patch.object(self.runner, "actual_status", return_value=self.runner.canonical(self.status)),
            patch.object(self.api, "_run_session", side_effect=TimeoutError("inert")) as run,
        ):
            with self.assertRaises(TimeoutError):
                self.observe()
            marker = self.package / "observation-started.json"
            before = marker.read_bytes()
            self.assertFalse(self.receipt.exists())
            with self.assertRaises(FileExistsError):
                self.observe()
            self.assertEqual(marker.read_bytes(), before)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(reviews.call_args.kwargs["excluded_sessions"], (prepared[3]["author_session"],))
        self.assertEqual({p: p.read_bytes() for p in self.original_bytes}, self.original_bytes)

    def test_stale_authority_does_not_consume_operation_or_start_transport(self):
        prepared = self.inputs()
        with (
            patch.object(self.api.sys, "stdin", SimpleNamespace(isatty=lambda: True)),
            patch.object(self.api, "_inputs", return_value=prepared),
            patch.object(self.runner, "_verify_review"),
            patch.object(self.api, "_verify_observation_review"),
            patch.object(
                self.runner,
                "actual_status",
                return_value=self.runner.canonical(self.status | {"server_time": 1}),
            ),
            patch.object(self.api, "_run_session") as run,
        ):
            with self.assertRaises(ValueError):
                self.observe()
        run.assert_not_called()
        self.assertFalse((self.package / "observation-started.json").exists())

    def test_real_pty_success_nonzero_partial_and_timeout_receipts(self):
        import pty

        from scripts.slurm import pace_manual_transport as transport

        spec = transport.TransferSpec(self.request["operation"], len(self.raw), self.runner.digest(self.raw))
        cases = (
            ("complete", self.frame() + b"Connection to factcheck-hetzner closed.\r\n", 0, False),
            ("nonzero", self.frame(), 7, True),
            ("unknown_tail", self.frame() + b"unrecognized private tail\r\n", 7, True),
            ("large_tail", self.frame() + b"x" * 140_000, 0, True),
            ("partial", self.frame()[:-10], 0, True),
            ("authority", b"TEAM18-AUTH x root\n", 0, True),
        )
        for label, output, exit_code, fails in cases:
            receipt = self.root / f"{label}.json"
            # Linux bounds each argv string separately. Emit the large tail
            # inside the child so this exercises transport, not exec failure.
            output_expression = (
                f"{self.frame()!r} + b'x' * 140_000" if label == "large_tail" else repr(output)
            )
            program = (
                transport.bootstrap_source(spec)
                + f"\nimport sys\nsys.stdout.buffer.write({output_expression});sys.stdout.buffer.flush();sys.exit({exit_code})\n"
            )
            self.assertLess(len(program.encode()), 64 * 1024, msg=label)
            master, terminal = pty.openpty()
            try:
                with (
                    patch.object(self.api.sys, "stdin", SimpleNamespace(fileno=lambda fd=terminal: fd)),
                    patch.object(self.api.sys, "stdout", SimpleNamespace(buffer=io.BytesIO())),
                ):
                    argv = [sys.executable, "-I", "-S", "-B", "-c", program]
                    if fails:
                        with self.assertRaises(ValueError):
                            self.api._run_session(self.request, self.raw, argv, receipt, time.monotonic() + 5)
                    else:
                        self.api._run_session(self.request, self.raw, argv, receipt, time.monotonic() + 5)
            finally:
                os.close(master)
                os.close(terminal)
            value = self.runner.decode(receipt.read_bytes())
            self.assertEqual((value["status"], value["termination"]), ("unknown", "unverified"))
            self.assertEqual(value["local_transport"]["status"], "failed" if fails else "complete")
            self.assertEqual(
                "validated_application_result" in value,
                label in {"nonzero", "unknown_tail", "large_tail"},
                msg=label,
            )
            if label in {"nonzero", "unknown_tail", "large_tail"}:
                self.assertEqual(value["local_transport"]["exit_code"], exit_code, msg=label)
            if label == "large_tail":
                self.assertEqual(
                    value["local_transport"]["unexpected_tail"],
                    {
                        "state": "unexpected",
                        "bytes": 140_000,
                        "sha256": self.runner.digest(b"x" * 140_000),
                    },
                )
            self.assertNotIn(b"unrecognized private tail", receipt.read_bytes())
        with (
            patch.object(self.api.sys, "stdin", SimpleNamespace(fileno=lambda: 0)),
            patch.object(self.api.sys, "stdout", SimpleNamespace(buffer=io.BytesIO())),
            patch.object(transport, "_relay", side_effect=TimeoutError("private error")),
        ):
            with self.assertRaises(TimeoutError):
                self.api._run_session(self.request, self.raw, [], self.receipt, time.monotonic() + 5)
        self.assertEqual(
            self.runner.decode(self.receipt.read_bytes())["local_transport"]["error_category"], "timeout"
        )
        self.assertNotIn(b"private error", self.receipt.read_bytes())

    def test_short_post_frame_tail_is_hashed_on_timeout_and_interruption(self):
        from scripts.slurm import pace_manual_transport as transport

        tail = b"partial-tail"
        for error in (TimeoutError, KeyboardInterrupt):

            def relay(argv, frame, spec, terminal, display, seconds, application, failure=error, **options):
                application(self.frame() + tail)
                raise failure("private transport detail")

            receipt = self.root / (error.__name__ + ".json")
            with (
                patch.object(self.api.sys, "stdin", SimpleNamespace(fileno=lambda: 0)),
                patch.object(self.api.sys, "stdout", SimpleNamespace(buffer=io.BytesIO())),
                patch.object(transport, "_relay", side_effect=relay),
            ):
                with self.assertRaises(error):
                    self.api._run_session(self.request, self.raw, [], receipt, time.monotonic() + 5)
            value = self.runner.decode(receipt.read_bytes())
            self.assertIn("validated_application_result", value)
            self.assertEqual(value["local_transport"]["status"], "failed")
            self.assertIsNone(value["local_transport"]["exit_code"])
            self.assertEqual(value["local_transport"]["incomplete_output_bytes"], 0)
            self.assertEqual(
                value["local_transport"]["unexpected_tail"],
                {"state": "unexpected", "bytes": len(tail), "sha256": self.runner.digest(tail)},
            )
            self.assertNotIn(tail, receipt.read_bytes())
            self.assertNotIn(b"private transport detail", receipt.read_bytes())


class OrdinaryCpuInstallationTests(unittest.TestCase):
    """Exercise refusal, retained failures and remaining-space arithmetic without installing."""

    def test_actual_slurm_admission_does_not_depend_on_cgroup_path_format(self) -> None:
        installer = ordinary_install.Installer.__new__(ordinary_install.Installer)
        installer.job = "123"
        installer.attempt_id = "11111111-1111-4111-8111-111111111111"
        installer.deadline = time.monotonic() + 1800
        text = (
            "JobId=123 JobName=team18-install-11111111-111 UserId=fbrunner3(3030262) "
            "JobState=RUNNING Partition=coc-cpu Account=coc QOS=coc-ice NumNodes=1 "
            "NumCPUs=2 Requeue=0 Restarts=0 NodeList=ice-node TimeLimit=00:30:00 "
            "RunTime=00:01:00 MinMemoryNode=8G AllocTRES=cpu=2,mem=8G,node=1,billing=2"
        )
        with (
            patch.object(ordinary_install.socket, "gethostname", return_value="ice-node"),
            patch.dict(os.environ, SLURM_CLUSTER_NAME="ice-slurm"),
            patch.object(Path, "read_text", side_effect=AssertionError("Unexpected cgroup probe")),
        ):
            installer.command = lambda argv, **kw: (  # type: ignore[method-assign]
                "slurm 26.05.4" if "--version" in argv else text
            )
            installer.validate_job()
            for before, after in (
                ("fbrunner3(3030262)", "other(3030263)"),
                ("NodeList=ice-node", "NodeList=other"),
                ("NumCPUs=2", "NumCPUs=4"),
                ("Restarts=0", "Restarts=1"),
                ("JobName=team18-install-11111111-111", "JobName=other"),
                ("AllocTRES=cpu=2", "AllocTRES=gres/gpu=1,cpu=2"),
            ):
                changed = text.replace(before, after)
                installer.command = lambda argv, value=changed, **kw: (  # type: ignore[method-assign]
                    "slurm 26.05.4" if "--version" in argv else value
                )
                with self.subTest(change=after), self.assertRaises(ValueError):
                    installer.validate_job()

    def test_known_failed_setup_is_preserved_but_unknown_targets_are_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            course = Path(temp).resolve()
            root = course / "checkouts/install-new"
            for path in (
                root,
                course / "checkouts/pilot",
                course / "checkouts" / f"install-{ordinary_install.FAILED_SETUP}",
            ):
                path.mkdir(parents=True)
            logs = course / "logs"
            (logs / f"launch-{ordinary_install.ORIGINAL}").mkdir(parents=True)
            (logs / f"launch-intent-{ordinary_install.ORIGINAL}.json").write_text("{}")
            (logs / "install-new").mkdir()
            previous = logs / f"install-{ordinary_install.FAILED_SETUP}"
            previous.mkdir()
            for name in ("6968124.out", "6968124.err", "sbatch.stderr"):
                (previous / name).write_text("retained evidence")
            response = previous / "sbatch-response.txt"
            response.write_text("6968124;ice-slurm\n")
            snapshot = ordinary_install.runtime.AllocationSnapshot(4096, 1, 4096, False)
            with (
                patch.object(ordinary_install, "COURSE", course),
                patch.object(ordinary_install.runtime, "course_allocation", return_value=snapshot),
            ):
                self.assertEqual(ordinary_install.admit_tree(root, "new", "456"), course / "attempt-new")
                self.assertEqual(response.read_text(), "6968124;ice-slurm\n")
                response.write_text("999;ice-slurm\n")
                with self.assertRaisesRegex(ValueError, "Retained failed setup"):
                    ordinary_install.admit_tree(root, "new", "456")
                response.write_text("6968124;ice-slurm\n")
                (course / "checkouts/unexplained").mkdir()
                with self.assertRaisesRegex(ValueError, "checkout content"):
                    ordinary_install.admit_tree(root, "new", "456")

    def test_batch_verifies_source_before_importing_exported_python(self) -> None:
        script = Path("scripts/slurm/install_course_cpu.sbatch").read_text()
        verifier = script.split("<<'TEAM18_VERIFY_SOURCE'\n", 1)[1].rsplit("TEAM18_VERIFY_SOURCE", 1)[0]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            source = root / "scripts/slurm/install_course_cpu.py"
            source.parent.mkdir(parents=True)
            sentinel = root / "imported"
            source.write_text(
                f"from pathlib import Path\nPath({str(sentinel)!r}).touch()\ndef main(): pass\n"
            )
            manifest_path = root / "records/compute/install-manifest.json"
            manifest_path.parent.mkdir(parents=True)
            manifest_path.write_text(
                json.dumps(
                    {
                        "files": {
                            "scripts/slurm/install_course_cpu.py": hashlib.sha256(
                                source.read_bytes()
                            ).hexdigest()
                        }
                    }
                )
            )
            expected = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
            result = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-", str(root), expected],
                input=verifier,
                text=True,
                capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(sentinel.exists())
            sentinel.unlink()
            source.write_text(source.read_text() + "# changed\n")
            result = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-", str(root), expected],
                input=verifier,
                text=True,
                capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("source changed before import", result.stderr)
            self.assertFalse(sentinel.exists())
            source.write_text(source.read_text().removesuffix("# changed\n"))
            injection = root / "scripts/__init__.py"
            injection.write_text(f"from pathlib import Path\nPath({str(sentinel)!r}).touch()\n")
            result = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-", str(root), expected],
                input=verifier,
                text=True,
                capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Unexplained source content before import", result.stderr)
            self.assertFalse(sentinel.exists())

    def test_template_is_disabled_and_exact_inputs_load(self) -> None:
        root = Path(__file__).resolve().parents[2]
        manifest = ordinary_install.template(root, "11111111-1111-4111-8111-111111111111")
        self.assertIs(manifest["execution_authorized"], False)
        self.assertNotIn("scripts/slurm/pace_launch.py", manifest["files"])
        self.assertNotIn("scripts/slurm/pace_manual_transport.py", manifest["files"])
        self.assertIn("scripts/slurm/install_course_cpu.sbatch", manifest["files"])
        with self.assertRaisesRegex(ValueError, "not authorized"):
            ordinary_install.admit_manifest(root, manifest)

    def test_manifest_refuses_changed_sources_unknown_files_and_links(self) -> None:
        attempt = "11111111-1111-4111-8111-111111111111"
        with tempfile.TemporaryDirectory() as temp:
            course = Path(temp).resolve() / "course"
            root = course / "checkouts" / f"install-{attempt}"
            (root / "records/compute").mkdir(parents=True)
            (root / "records/compute/install-manifest.json").write_text("{}")
            (root / "source.py").write_text("# inert\n")
            files = {"source.py": hashlib.sha256((root / "source.py").read_bytes()).hexdigest()}
            manifest = {
                "version": 1,
                "attempt": attempt,
                "execution_authorized": True,
                "expires_at": int(time.time()) + 3600,
                "files": files,
            }
            with (
                patch.object(ordinary_install, "COURSE", course),
                patch.object(ordinary_install, "source_files", return_value=files),
            ):
                self.assertEqual(ordinary_install.admit_manifest(root, manifest), attempt)
                for expires in (int(time.time()) - 1, True, "later", time.time() + 3600, 2**64):
                    with (
                        self.subTest(expires=expires),
                        self.assertRaisesRegex(ValueError, "expired or malformed"),
                    ):
                        ordinary_install.admit_manifest(root, manifest | {"expires_at": expires})
                with self.assertRaisesRegex(ValueError, "changed"):
                    ordinary_install.admit_manifest(root, manifest | {"files": {}})
                (root / "hidden.pyc").write_bytes(b"inert")
                with self.assertRaisesRegex(ValueError, "Unexplained"):
                    ordinary_install.admit_manifest(root, manifest)
                (root / "hidden.pyc").unlink()
                (root / "source.py").unlink()
                (root / "source.py").symlink_to(root / "records/compute/install-manifest.json")
                with self.assertRaisesRegex(ValueError, "Unexplained"):
                    ordinary_install.admit_manifest(root, manifest)
                with self.assertRaisesRegex(ValueError, "checkout"):
                    ordinary_install.admit_manifest(course / "checkouts/pilot", manifest)

    def test_prior_installation_targets_stop_before_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            course = Path(temp)
            (course / "venvs").mkdir()
            with patch.object(ordinary_install, "COURSE", course):
                with self.assertRaisesRegex(ValueError, "prior installation"):
                    ordinary_install.admit_tree(course / "checkouts/install-test", "test", "123")

    def test_remaining_space_credits_used_reserve_and_refuses_overflow(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            course = Path(temp).resolve() / "course"
            (course / "checkouts").mkdir(parents=True)
            (course / "logs").mkdir()
            installer = ordinary_install.Installer.__new__(ordinary_install.Installer)
            installer.attempt = course / "attempt-not-created"
            installer.deadline = time.monotonic() + 60
            installer.manifest = {"expires_at": int(time.time()) + 3600}
            installer.validate_job = lambda: None  # type: ignore[method-assign]
            installer.command = lambda argv, **kwargs: "native observation"  # type: ignore[method-assign]
            snapshots = {
                course: ordinary_install.runtime.AllocationSnapshot(10_000_000_000, 500, 4096, False),
                course / "checkouts": ordinary_install.runtime.AllocationSnapshot(
                    1_000_000_000, 50, 4096, False
                ),
                course / "logs": ordinary_install.runtime.AllocationSnapshot(100_000_000, 20, 4096, False),
            }
            mount = {
                "status": "ok",
                "record": {
                    "filesystem_type": "nfs4",
                    "source": home_quota.SOURCE,
                    "mountpoint": str(course.parent),
                },
                "mount_options": ["rw"],
            }
            with (
                patch.object(ordinary_install, "COURSE", course),
                patch.object(
                    ordinary_install.runtime, "course_allocation", side_effect=lambda p, **kw: snapshots[p]
                ),
                patch.object(
                    ordinary_install.wheels,
                    "_directory",
                    side_effect=lambda p, **kw: os.open(p, os.O_RDONLY | os.O_DIRECTORY),
                ),
                patch.object(ordinary_install.quota.home, "mount_for_fd", return_value=mount),
                patch.object(ordinary_install.metadata, "trusted_executable", return_value=True),
                patch.object(
                    ordinary_install.quota,
                    "native_headroom",
                    return_value=(10_000_000_000, 500, 10000, 10000),
                ) as headroom,
                patch.object(
                    ordinary_install.os,
                    "statvfs",
                    return_value=SimpleNamespace(f_bavail=10_000_000_000, f_frsize=1, f_favail=10000),
                ),
            ):
                # U=10GB, A=9GB, R=0.9GB: fits, despite less than 20GB remaining quota.
                self.assertEqual(installer.capacity(9_000_000_000, 100), (4096, 9_100_000_000))
                self.assertEqual(headroom.call_count, 1)
                with self.assertRaisesRegex(ValueError, "course budget"):
                    installer.capacity(9_200_000_000, 100)
                headroom.return_value = (9_800_000_000, 500, 10000, 10000)
                with self.assertRaisesRegex(ValueError, "headroom"):
                    installer.capacity(9_000_000_000, 100)
                mount["mount_options"] = ["rw", "noexec"]
                with self.assertRaisesRegex(ValueError, "mount changed"):
                    installer.capacity(1, 1)

    def test_failed_command_retains_output_and_never_retries(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            installer = ordinary_install.Installer.__new__(ordinary_install.Installer)
            installer.attempt = Path(temp)
            installer.deadline = time.monotonic() + 5
            installer.environment = {"PATH": "/usr/bin:/bin"}
            installer.command_index = 0
            failed = ordinary_install.runtime.CommandResult(
                "timeout", None, b"partial output", True, True, 123
            )
            with patch.object(ordinary_install.runtime, "run_command", return_value=failed) as run:
                with self.assertRaisesRegex(ValueError, "failed"):
                    installer.command(["/inert/not-executed"])
            self.assertEqual(run.call_count, 1)
            saved = json.loads((Path(temp) / "command-001.json").read_text())
            self.assertEqual(saved["output"], "partial output")
            with self.assertRaises(FileExistsError):
                installer.write("command-001.json", {})


if __name__ == "__main__":
    unittest.main()
