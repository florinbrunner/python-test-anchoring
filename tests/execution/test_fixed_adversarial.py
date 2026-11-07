"""Mock outer lifecycle evidence only; never execute fixed attack programs on the host."""

import hashlib
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.test_anchoring.execution.docker_probe import CONFIG, Capture, _run_fixed, fixed_command
from src.test_anchoring.execution.fixed_adversarial import expected_observation, run_demonstration
from tests.execution.test_docker_probe import created


def encoded(value):
    return Capture(json.dumps(value).encode(), 0, False, False)


def simulate(*, timeout=False, failed_inspect=False, cleanup_failed=False):
    image = json.loads((CONFIG / "boundary-image.json").read_text())["image_id"]
    identity = "f" * 64
    item = created()
    item.update({"Id": identity, "Image": image})
    item["Config"]["Cmd"] = fixed_command("boundary-memory_limit")
    exited = {
        "Id": identity,
        "State": {
            "Status": "exited",
            "Running": False,
            "Pid": 0,
            "Error": "",
            "ExitCode": 137,
            "OOMKilled": True,
            "StartedAt": "synthetic",
            "FinishedAt": "synthetic",
        },
    }
    replies = [
        encoded(
            {
                "Version": "29.9.2",
                "Platform": {"Name": "Docker Desktop 4.98.0"},
                "Components": [{"Name": "runc", "Version": "1.5.2"}],
            }
        ),
        encoded(["name=seccomp,profile=builtin"]),
        Capture(b"", 0, False, False),
        encoded([{"Id": image, "Architecture": "arm64"}]),
        Capture(identity.encode(), 0, False, False),
        encoded([item]),
        Capture(b"\xff", -9 if timeout else 137, timeout, False),
    ]
    if not timeout:
        replies.append(Capture(b"unavailable", 1, False, False) if failed_inspect else encoded([exited]))
    replies += [
        Capture(b"", 0, False, False),
        Capture(identity.encode() if cleanup_failed else b"", 0, False, False),
    ]
    with (
        patch("src.test_anchoring.execution.docker_probe.capture", side_effect=replies) as capture,
        patch("src.test_anchoring.execution.docker_probe.shutil.which", return_value="/docker"),
        patch(
            "src.test_anchoring.execution.docker_probe.uuid.uuid4",
            return_value=SimpleNamespace(hex="fixture"),
        ),
        patch(
            "src.test_anchoring.execution.docker_probe._read_json",
            return_value=[{"Endpoints": {"docker": {"Host": "unix:///fixture.sock"}}}],
        ),
    ):
        result = _run_fixed("boundary-memory_limit")
    return result, capture.call_args_list


class FixedAdversarialTests(unittest.TestCase):
    def test_nonzero_oom_retains_daemon_state_before_exact_removal_and_raw_bytes(self):
        result, calls = simulate()
        self.assertTrue(result["outer_observed"])
        self.assertTrue(result["cleanup_confirmed"])
        self.assertTrue(result["outer_state"]["OOMKilled"])
        self.assertEqual(result["raw_output"].encode("latin-1"), b"\xff")
        self.assertEqual(result["output_digest"], "sha256:" + hashlib.sha256(b"\xff").hexdigest())
        self.assertLessEqual(calls[7].kwargs["seconds"], 0.25)
        self.assertEqual(calls[8].args[0][5:7], ["rm", "--force"])
        self.assertNotIn("status", result)

    def test_timeout_removes_before_inspect_without_inventing_exit_or_oom(self):
        result, calls = simulate(timeout=True)
        self.assertEqual(calls[7].args[0][5:7], ["rm", "--force"])
        self.assertEqual(result["outer_disposition"], "removed_at_limit")
        self.assertIsNone(result["outer_state"]["ExitCode"])
        self.assertIsNone(result["outer_state"]["OOMKilled"])

    def test_failed_exit_inspection_immediately_removes_and_retains_unresolved_output(self):
        result, calls = simulate(failed_inspect=True)
        self.assertEqual(calls[8].args[0][5:7], ["rm", "--force"])
        self.assertEqual(result["reason"], "boundary_exit_inspection_failed")
        self.assertFalse(result.get("outer_observed", False))
        self.assertEqual(result["raw_output"].encode("latin-1"), b"\xff")

    def test_cleanup_failure_revokes_outer_evidence(self):
        result, _ = simulate(cleanup_failed=True)
        self.assertFalse(result["cleanup_confirmed"])
        self.assertFalse(result["outer_observed"])
        self.assertFalse(expected_observation("memory_limit", result))

    def test_malformed_trusted_flagged_evidence_is_retained_and_stops_later_launches(self):
        probe = {
            "boundary_verified": True,
            "cleanup_confirmed": True,
            "container_id": "probe",
            "image_id": "image",
            "profile_sha256": "profile",
        }
        partial = {"configuration_verified": True, "outer_observed": True, "cleanup_confirmed": True}
        self.assertFalse(expected_observation("collection_timeout", partial))
        with patch(
            "src.test_anchoring.execution.fixed_adversarial._run_fixed", side_effect=[probe, partial]
        ) as launch:
            receipt = run_demonstration()
        self.assertEqual(launch.call_count, 2)
        self.assertFalse(receipt["complete"])
        self.assertEqual(receipt["cases"][0]["run"], partial)
        self.assertNotIn("score", receipt)

    def test_missing_started_marker_cannot_attribute_resource_event_to_fixed_case(self):
        result, _ = simulate()
        self.assertFalse(expected_observation("memory_limit", result))

    def test_missing_provenance_retains_otherwise_valid_limit_observation(self):
        raw = json.dumps({"case": "collection_timeout", "stage": "started"}) + "\n"
        partial = {
            "configuration_verified": True,
            "outer_observed": True,
            "cleanup_confirmed": True,
            "raw_output": raw,
            "raw_output_encoding": "latin-1",
            "output_digest": "sha256:" + hashlib.sha256(raw.encode()).hexdigest(),
            "capture": {"timed_out": True, "overflow": False},
            "outer_state": {"OOMKilled": None},
            "outer_disposition": "removed_at_limit",
        }
        self.assertTrue(expected_observation("collection_timeout", partial))
        probe = {
            "boundary_verified": True,
            "cleanup_confirmed": True,
            "container_id": "probe",
            "image_id": "image",
            "profile_sha256": "profile",
        }
        with patch(
            "src.test_anchoring.execution.fixed_adversarial._run_fixed", side_effect=[probe, partial]
        ) as launch:
            receipt = run_demonstration()
        self.assertEqual(launch.call_count, 2)
        self.assertEqual(receipt["reason"], "fixed_case_provenance_or_freshness_mismatch")
        self.assertEqual(receipt["cases"][0]["run"], partial)
        self.assertFalse(receipt["complete"])
