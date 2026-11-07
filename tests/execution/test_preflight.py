"""Runtime metadata contract checks; no Docker daemon required in CI."""

import subprocess
import unittest
from unittest.mock import patch

from src.test_anchoring.execution.preflight import assess, inspect_local_runtime, version_tuple


def metadata(desktop="4.38.0", runc="1.1.12"):
    return {
        "Platform": {"Name": f"Docker Desktop {desktop} (181591)"},
        "Version": "27.5.1",
        "Components": [{"Name": "runc", "Version": runc}],
    }


class PreflightTests(unittest.TestCase):
    def test_observed_old_server_has_specific_advisory_blockers(self):
        result = assess(metadata(), ["name=seccomp,profile=unconfined"])
        self.assertFalse(result["execution_enabled"])
        blockers = str(result["blockers"])
        self.assertIn("CVE-2025-9074", blockers)
        self.assertIn("CVE-2025-52881", blockers)
        self.assertIn("unconfined", blockers)

    def test_candidate_new_server_is_not_mistaken_for_verified_isolation(self):
        result = assess(metadata("4.97.0", "1.4.3"), ["name=seccomp,profile=builtin"])
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(result["blockers"], ["no implemented and independently verified execution backend"])

    def test_unrecognized_or_prerelease_versions_fail_closed(self):
        self.assertIsNone(version_tuple("1.4.0-rc.2"))
        self.assertIn("unrecognized_runc_version", str(assess(metadata(runc="unknown"), [])["blockers"]))

    def test_remote_context_never_queries_remote_daemon(self):
        context = [{"Endpoints": {"docker": {"Host": "tcp://other-project:2376"}}}]
        with patch("src.test_anchoring.execution.preflight._read_json", return_value=context) as read:
            self.assertFalse(inspect_local_runtime()["execution_enabled"])
            read.assert_called_once_with(["context", "inspect", "desktop-linux"])

    def test_unavailable_or_malformed_runtime_is_not_success(self):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("docker", 10), ValueError()):
            with (
                self.subTest(error=error),
                patch("src.test_anchoring.execution.preflight._read_json", side_effect=error),
            ):
                self.assertEqual(
                    inspect_local_runtime()["blockers"], ["runtime_metadata_unavailable_or_malformed"]
                )
