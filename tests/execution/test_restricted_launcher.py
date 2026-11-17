"""Fake Docker control and inert image fixtures; no container or source execution."""

import ast
import copy
import hashlib
import json
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src.test_anchoring.execution.docker_probe import CONFIG, Capture, capture
from src.test_anchoring.execution.framing import frame_request
from src.test_anchoring.execution.permitted import SuiteRejected, admit_suite
from src.test_anchoring.execution.restricted_image import (
    BASE_IMAGE,
    DEPENDENCY_BASE,
    SOURCE_MAP,
    host_hashes,
    prepare_context,
    source_snapshot,
    verify_manifest,
)
from src.test_anchoring.execution.restricted_launcher import (
    CORPUS_CASES,
    DEADLINE_CASES,
    LIMIT_CASES,
    RUNTIME_COMMAND,
    DockerControl,
    _run_one,
    expected_case,
    fixed_request,
    replay_equal,
    restricted_create,
    verify_restricted_created,
)
from src.test_anchoring.execution.restricted_report import input_receipt
from tests.execution.test_docker_probe import COMMAND, created, probe
from tests.execution.test_restricted_report import PUBLIC_FUNCTIONS, fixture, wire

IDENTITY = "f" * 64
IMAGE = "sha256:" + "a" * 64


class FakeControl(DockerControl):
    def __init__(
        self,
        *,
        still_present=False,
        bad_state=False,
        foreign=False,
        inactive=False,
        lost_remove=False,
        lost_create=False,
    ):
        super().__init__(["docker", "--config", "/private", "--host", "unix:///fake"], {})
        self.events = []
        self.inspections = 0
        self.still_present = still_present
        self.bad_state = bad_state
        self.foreign = foreign
        self.inactive = inactive
        self.lost_remove = lost_remove
        self.lost_create = lost_create
        self.is_probe = False

    def command(self, arguments, *, seconds=10):
        self.events.append((arguments, seconds))
        if arguments[0] == "create":
            if self.lost_create:
                raise ValueError("create response unavailable")
            self.is_probe = arguments[-1] == COMMAND[-1]
            return IDENTITY.encode()
        if arguments[0] == "kill":
            if self.inactive:
                raise ValueError("container was no longer active")
            return IDENTITY.encode()
        if arguments[0] == "rm":
            if self.lost_remove:
                raise ValueError("response lost after actual removal")
            return IDENTITY.encode()
        if arguments[0] == "ps":
            return IDENTITY.encode() if self.still_present else b""
        raise AssertionError(arguments)

    def metadata(self, arguments, *, seconds=10):
        self.events.append((arguments, seconds))
        self.inspections += 1
        if self.lost_create:
            raise ValueError("delayed create identity not yet resolved")
        item = created()
        item.update(Id=IDENTITY, Image=IMAGE)
        item["Config"].update(
            Cmd=COMMAND if self.is_probe else RUNTIME_COMMAND,
            OpenStdin=not self.is_probe,
            StdinOnce=not self.is_probe,
            Tty=False,
            AttachStdin=not self.is_probe,
            AttachStdout=True,
            AttachStderr=True,
        )
        if self.foreign:
            item["Config"]["Labels"]["org.gatech.team18.task"] = "other-project"
        if self.inspections > 1 and arguments[-1] == IDENTITY:
            item["State"] = {
                "Status": "exited",
                "Running": self.bad_state,
                "Pid": 0,
                "ExitCode": 0,
                "OOMKilled": False,
                "Error": "",
            }
        return [item]


def run_fake(control, attached, *, case="reference", request=None):
    if case != "probe":
        size = len(frame_request(request or fixed_request(case)))
        attached = replace(
            attached, input_requested=size, input_written=size if attached.input_complete else 0
        )

    def attach(arguments, **kwargs):
        control.events.append((arguments[5:], "attach"))
        if case != "probe":
            assert kwargs["input_data"] == frame_request(request or fixed_request(case))
            assert arguments[-2] == "--interactive"
        if attached.timed_out or attached.overflow or attached.input_error:
            kwargs["stop_before_reap"]()
            control.events.append((["fake-client-reap"], "reap"))
        return attached

    with (
        patch(
            "src.test_anchoring.execution.restricted_launcher.uuid.uuid4",
            return_value=SimpleNamespace(hex="fixture"),
        ),
        patch("src.test_anchoring.execution.restricted_launcher.capture", side_effect=attach),
    ):
        return _run_one(
            control,
            IMAGE,
            json.loads((CONFIG / "seccomp.json").read_text()),
            CONFIG / "seccomp.json",
            case,
            boundary_verified=True,
            request=request,
        )


class RestrictedLauncherTests(unittest.TestCase):
    def test_context_has_only_verified_transitive_sources_and_manifest_rejects_drift(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            hashes = prepare_context(target)
            self.assertEqual(
                {str(p.relative_to(target)) for p in target.rglob("*") if p.is_file()},
                set(SOURCE_MAP.values()),
            )
            for source, destination in SOURCE_MAP.items():
                self.assertEqual(
                    hashlib.sha256((target / destination).read_bytes()).hexdigest(), hashes[source]
                )
            self.assertFalse(any("toy_" in p or "restricted_suite" in p for p in SOURCE_MAP))
            with self.assertRaises(ValueError):
                prepare_context(target)
        manifest = {
            "image_id": IMAGE,
            "base_image": BASE_IMAGE,
            "dependency_base": DEPENDENCY_BASE,
            "inputs_sha256": {p: hashlib.sha256(b).hexdigest() for p, b in source_snapshot().items()},
            "host_inputs_sha256": host_hashes(),
            "profile_sha256": hashlib.sha256((CONFIG / "seccomp.json").read_bytes()).hexdigest(),
        }
        image = {
            "Id": IMAGE,
            "Architecture": "arm64",
            "Config": {"Labels": {"org.gatech.team18.task": "T002"}},
        }
        self.assertEqual(verify_manifest(manifest, image), IMAGE)
        for key, value in (
            ("inputs_sha256", {}),
            ("host_inputs_sha256", {}),
            ("profile_sha256", "wrong"),
            ("base_image", "mutable"),
            ("dependency_base", {}),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_manifest({**manifest, key: value}, image)

    def test_interactive_create_and_inspection_bind_eof_and_fixed_command(self):
        arguments = restricted_create(
            IMAGE, "course-t002-fixture", "fixture", CONFIG / "seccomp.json", probe=False
        )
        for arg in ("--interactive", "--attach=stdin", "--attach=stdout", "--attach=stderr", "--pull=never"):
            self.assertIn(arg, arguments)
        control = FakeControl()
        item = control.metadata(["inspect", IDENTITY])[0]

        def verify(value):
            verify_restricted_created(
                value,
                image=IMAGE,
                name="course-t002-fixture",
                run="fixture",
                profile=json.loads((CONFIG / "seccomp.json").read_text()),
                probe=False,
            )

        verify(item)
        for key in ("OpenStdin", "StdinOnce", "AttachStdin", "AttachStdout", "AttachStderr", "Tty"):
            changed = copy.deepcopy(item)
            changed["Config"][key] = not changed["Config"][key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(changed)
        with self.assertRaises(ValueError):
            fixed_request("/tmp/unknown.py")

    def test_completed_report_requires_daemon_exit_and_confirmed_removal(self):
        request, _, report = fixture()
        attached = Capture(wire(request, report), 0, False, False)
        for options in ({}, {"bad_state": True}, {"still_present": True}):
            control = FakeControl(**options)
            outcome = run_fake(control, attached)
            self.assertEqual(outcome["outcome"]["status"], "infrastructure_error" if options else "passed")
            self.assertIn((["rm", "--force", IDENTITY], 1), control.events)
            self.assertEqual(outcome["raw_output"].encode("latin-1"), attached.output)

    def test_limit_removes_before_client_reap_and_needs_exact_complete_receipt(self):
        receipt = json.dumps(input_receipt(fixed_request("reference"))).encode() + b"\n"
        for raw, delivered, expected in (
            (receipt, True, "timeout"),
            (b"", True, "infrastructure_error"),
            (receipt, False, "infrastructure_error"),
            (receipt[:-1], True, "infrastructure_error"),
        ):
            control = FakeControl()
            outcome = run_fake(control, Capture(raw, -9, True, False, input_complete=delivered))
            self.assertEqual(outcome["outcome"]["status"], expected)
            removal = next(i for i, (argv, _) in enumerate(control.events) if argv[0] == "rm")
            reap = next(i for i, (argv, _) in enumerate(control.events) if argv[0] == "fake-client-reap")
            self.assertLess(removal, reap)
        outcome = run_fake(FakeControl(), Capture(receipt, -1, True, False, client_reaped=False))
        self.assertEqual(outcome["outcome"]["status"], "infrastructure_error")

    def test_foreign_identity_is_never_removed_and_probe_checks_live_shape(self):
        control = FakeControl(foreign=True)
        outcome = run_fake(control, Capture(b"", 0, False, False))
        self.assertFalse(outcome["cleanup_confirmed"])
        self.assertFalse(any(argv[0] == "rm" for argv, _ in control.events))
        outcome = run_fake(
            FakeControl(), Capture(json.dumps(probe()).encode(), 0, False, False), case="probe"
        )
        self.assertTrue(outcome["boundary_verified"])

    def test_unreaped_capture_stops_owner_first_without_context_wait(self):
        events = []
        process = MagicMock()
        process.stdin = None
        process.stdout.fileno.return_value = 123
        process.poll.return_value = None
        process.returncode = None

        def wait(*, timeout):
            events.append(("wait", timeout))
            raise subprocess.TimeoutExpired("fixed-client", timeout)

        process.wait.side_effect = wait
        process.kill.side_effect = lambda: events.append(("kill", None))
        selector = MagicMock()
        selector.__enter__.return_value.get_map.return_value = {}
        with (
            patch("src.test_anchoring.execution.docker_probe.subprocess.Popen", return_value=process),
            patch(
                "src.test_anchoring.execution.docker_probe.selectors.DefaultSelector", return_value=selector
            ),
            patch("src.test_anchoring.execution.docker_probe.os.set_blocking"),
        ):
            result = capture(
                ["fixed-client"],
                env={},
                seconds=0.1,
                stop_before_reap=lambda: events.append(("remove", None)),
            )
        process.__enter__.assert_not_called()
        process.__exit__.assert_not_called()
        self.assertFalse(result.client_reaped)
        self.assertEqual(result.returncode, -1)
        self.assertLess(events.index(("remove", None)), events.index(("kill", None)))
        self.assertEqual(events[-1], ("wait", 2))

    def test_hung_attach_after_completion_and_missing_active_proof_stay_infrastructure(self):
        request, _, report = fixture()
        for control, raw in (
            (FakeControl(), wire(request, report)),
            (FakeControl(inactive=True), json.dumps(input_receipt(request)).encode() + b"\n"),
        ):
            result = run_fake(control, Capture(raw, -9, True, False))
            self.assertEqual(result["outcome"]["status"], "infrastructure_error")
            self.assertTrue(result["cleanup_confirmed"])
        control = FakeControl(lost_remove=True)
        result = run_fake(control, Capture(wire(request, report), 0, False, False))
        self.assertTrue(result["cleanup_confirmed"])
        self.assertTrue(result["removal_response_uncertain"])
        self.assertEqual(result["outcome"]["status"], "infrastructure_error")
        self.assertEqual(sum(argv[0] == "rm" for argv, _ in control.events), 1)

    def test_ambiguous_create_retains_exact_owned_name_and_run_for_later_reconciliation(self):
        control = FakeControl(lost_create=True)
        result = run_fake(control, Capture(b"", 0, False, False))
        self.assertEqual(result["container_name"], "course-t002-fixture")
        self.assertEqual(result["run_id"], "fixture")
        self.assertNotIn("container_id", result)
        self.assertFalse(result["cleanup_confirmed"])
        self.assertEqual(result["outcome"]["status"], "infrastructure_error")
        self.assertFalse(any(argv[0] == "rm" for argv, _ in control.events))

    def test_receipt_only_oom_in_reusable_path_remains_unresolved(self):
        class OOMControl(FakeControl):
            def metadata(self, arguments, *, seconds=10):
                items = super().metadata(arguments, seconds=seconds)
                if "State" in items[0]:
                    items[0]["State"].update(OOMKilled=True, ExitCode=137)
                return items

        request = fixed_request("reference")
        raw = json.dumps(input_receipt(request)).encode() + b"\n"
        result = run_fake(OOMControl(), Capture(raw, 137, False, False), request=request)
        self.assertTrue(result["outer_state"]["OOMKilled"])
        self.assertTrue(result["cleanup_confirmed"])
        self.assertEqual(result["raw_output"].encode("latin-1"), raw)
        self.assertEqual(result["outcome"]["status"], "infrastructure_error")
        self.assertFalse(result["outcome"]["trusted_outer_completion"])


class RestrictedCorpusTests(unittest.TestCase):
    def test_fixed_admission_boundaries_without_running_fixture_source(self):
        rejected = {"over_limit", "malformed", "skipped", "plugin", "forgery"}
        for case in CORPUS_CASES:
            request = fixed_request(case)
            if case in rejected:
                with self.subTest(case=case), self.assertRaises(SuiteRejected):
                    admit_suite(request.suite, PUBLIC_FUNCTIONS)
            else:
                admitted = admit_suite(request.suite, PUBLIC_FUNCTIONS)
                expected = (
                    10 if case.startswith(("parameterized_", "replay_")) or case == "report_limit" else 1
                )
                self.assertEqual(admitted.predicted_cases, expected)
        self.assertEqual(fixed_request("parameterized_reference"), fixed_request("replay_reference"))
        self.assertEqual(fixed_request("parameterized_bug"), fixed_request("replay_bug"))
        self.assertNotEqual(fixed_request("replay_reference"), fixed_request("replay_bug"))

    def test_known_limit_requires_exact_runtime_reason(self):
        item = {
            "outcome": {"status": "invalid", "collected": 0, "passed": 0, "failed": 0},
            "raw_output": '{}\n{"disposition":"limited","reason":"transcript_limit"}\n',
        }
        self.assertTrue(expected_case("output_limit", item))
        self.assertFalse(expected_case("report_limit", item))
        item["raw_output"] = '{}\n{"disposition":"rejected","reason":"grammar_rejected"}\n'
        self.assertFalse(expected_case("output_limit", item))
        item["outcome"] = {"status": "infrastructure_error", "collected": 0, "passed": 0, "failed": 0}
        self.assertFalse(expected_case("over_limit", item))

    def test_replay_binds_raw_inputs_actual_nodes_and_phases_not_timing(self):
        request, _, report = fixture()
        first = {"container_id": "first", "raw_output": wire(request, report).decode("latin-1")}
        changed = copy.deepcopy(report)
        changed["transcript"] = "a different elapsed time"
        second = {"container_id": "second", "raw_output": wire(request, changed).decode("latin-1")}
        self.assertTrue(replay_equal(first, second))
        second["container_id"] = "first"
        self.assertFalse(replay_equal(first, second))
        second["container_id"] = "second"
        changed["reports"][0]["outcome"] = "failed"
        second["raw_output"] = wire(request, changed).decode("latin-1")
        self.assertFalse(replay_equal(first, second))

    def test_named_limit_selection_and_report_size_without_running_source(self):
        self.assertEqual(LIMIT_CASES, ("report_nodes", "deadline"))
        request = fixed_request("report_nodes")
        admitted = admit_suite(request.suite, PUBLIC_FUNCTIONS)
        self.assertEqual(admitted.predicted_cases, 1)
        name, count = admitted.tests[0]
        self.assertEqual(len(name), 20005)
        nodeid = "test_suite.py::" + name
        # Only the required name/node fields already exceed the report byte bound.
        fields = {
            "predicted": [{"name": name, "cases": count}],
            "collection": [{"nodeid": nodeid, "name": name}],
            "reports": [{"nodeid": nodeid, "when": phase} for phase in ("setup", "call", "teardown")],
        }
        self.assertGreater(len(json.dumps(fields).encode()), 65536)
        self.assertLess(len(request.suite), 131072)

    def test_low_memory_deadline_fixture_remains_inside_static_input_bounds(self):
        self.assertEqual(DEADLINE_CASES, ("deadline_sum",))
        request = fixed_request("deadline_sum")
        self.assertEqual(admit_suite(request.suite, PUBLIC_FUNCTIONS).predicted_cases, 1)
        tree = ast.parse(request.suite)
        self.assertEqual(sum(isinstance(node, ast.Assign) for node in ast.walk(tree)), 700)
        self.assertLess(sum(1 for _ in ast.walk(tree)), 10000)
        self.assertLess(len(request.suite), 131072)
        self.assertNotEqual(request.suite, fixed_request("deadline").suite)
