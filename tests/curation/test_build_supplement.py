"""Inert build receipt and service-boundary tests; no Docker or candidate execution."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.curation import build_supplement as build
from src.test_anchoring.execution.docker_probe import Capture
from src.test_anchoring.execution.restricted_launcher import DockerControl


class SnapshotControl(DockerControl):
    def __init__(self, names, records):
        super().__init__(["unused"], {})
        self.names = names
        self.records = records
        self.calls = []

    def command(self, arguments, *, seconds=10):
        self.calls.append(arguments)
        if arguments[0] == "ps":
            return ("\n".join(self.names) + "\n").encode()
        return b"".join(json.dumps(row).encode() + b"\n" for row in self.records)


class SupplementBuildTests(unittest.TestCase):
    def test_service_snapshot_retains_exact_bytes_and_refuses_changed_set(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            config = root / "config/sandbox"
            config.mkdir(parents=True)
            (config / "reusable-build-02.json").write_text(
                json.dumps({"tid_after": [{"name": "/tid-b"}, {"name": "/tid-a"}]})
            )
            rows = [{"name": "/tid-b", "running": True}, {"name": "/tid-a", "running": True}]
            control = SnapshotControl(["tid-a", "tid-b"], rows)
            saved: list[bytes] = []
            with patch.object(build, "ROOT", root):
                result = build.service_snapshot(control, saved.append)
                self.assertEqual(result, list(reversed(rows)))
                self.assertEqual(saved, [b"".join(json.dumps(row).encode() + b"\n" for row in rows)])
                self.assertEqual(
                    control.calls[1], ["inspect", "--format", build.TID_FORMAT, "tid-a", "tid-b"]
                )
                changed = SnapshotControl(["tid-a"], rows)
                with self.assertRaisesRegex(ValueError, "container set changed"):
                    build.service_snapshot(changed)
                self.assertEqual(len(changed.calls), 1)
                mismatched = SnapshotControl(["tid-a", "tid-b"], [{"name": "/wrong"}])
                with self.assertRaisesRegex(ValueError, "inspection identities differ"):
                    build.service_snapshot(mismatched)

    def test_failed_command_is_retained_once_before_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            path = root / "build.json"
            with path.open("xb") as stream:
                receipt = build.Receipt(stream)
                control = build.BuildControl(root, receipt, root)
                captured = Capture(b"partial build output\n", -9, True, False)
                with patch.object(build, "capture", return_value=captured) as run:
                    with self.assertRaisesRegex(ValueError, "failed or incomplete"):
                        control.command(["buildx", "build"])
                    run.assert_called_once()
                receipt.finish(complete=False, failure="synthetic timeout; daemon state unresolved")
            value = json.loads(path.read_text())
            event = value["events"][1]
            self.assertEqual(event["raw_output_latin1"], "partial build output\n")
            self.assertTrue(event["capture"]["timed_out"])
            self.assertFalse(value["complete"])
            self.assertFalse(value["automatic_retry"])
            with self.assertRaises(FileExistsError):
                path.open("xb")

    def test_service_inspection_raw_bytes_go_to_exclusive_sidecar(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            raw = b'{"name":"/tid-a","mounts":[{"source":"/volumes/public-id"}]}\n'
            with (root / "build.json").open("xb") as stream:
                receipt = build.Receipt(stream)
                control = build.BuildControl(root, receipt, root)
                with (
                    patch.object(build, "ROOT", root),
                    patch.object(build, "capture", return_value=Capture(raw, 0, False, False)),
                ):
                    self.assertEqual(control.command(["inspect", "--format", build.TID_FORMAT, "tid-a"]), raw)
                receipt.finish(complete=True, failure=None)
            value = json.loads((root / "build.json").read_text())
            event = value["events"][1]
            self.assertNotIn("raw_output_latin1", event)
            self.assertEqual((root / event["raw_output_path"]).read_bytes(), raw)
            self.assertEqual(event["output_sha256"], build.digest(raw))

    def test_operator_or_plan_mismatch_refuses_before_process_or_attempt(self):
        with patch.object(build, "capture") as process:
            with self.assertRaisesRegex(ValueError, "operator differs"):
                build.build("sha256:wrong", "sha256:wrong")
            process.assert_not_called()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            operator = root / "operator.py"
            operator.write_bytes(b"inert fixture, never executed")
            records = root / build.RECORDS
            records.mkdir(parents=True)
            (records / "plan.json").write_text("{}")
            with (
                patch.object(build, "ROOT", root),
                patch.object(build, "__file__", str(operator)),
                patch.object(build, "capture") as process,
            ):
                with self.assertRaisesRegex(ValueError, "plan differs"):
                    build.build(build.digest(operator.read_bytes()), "sha256:wrong")
                process.assert_not_called()
            self.assertFalse((records / "build-01.json").exists())

    def test_fixed_target_and_directory_cannot_redirect_existing_evidence(self):
        with patch.object(build, "capture") as process:
            with self.assertRaisesRegex(ValueError, "unknown fixed build target"):
                build.build("unused", "unused", target="../../elsewhere")
            process.assert_not_called()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            operator = root / "operator.py"
            operator.write_bytes(b"inert identity")
            old = root / build.RECORDS
            old.mkdir(parents=True)
            new = root / build.DEVELOPMENT_RECORDS
            new.parent.mkdir(parents=True, exist_ok=True)
            new.symlink_to(old, target_is_directory=True)
            with (
                patch.object(build, "ROOT", root),
                patch.object(build, "__file__", str(operator)),
                patch.object(build, "capture") as process,
            ):
                with self.assertRaisesRegex(ValueError, "ordinary in-checkout records directory"):
                    build.build(
                        build.digest(operator.read_bytes()), "unused", target="development-references"
                    )
                process.assert_not_called()
            self.assertEqual(list(old.iterdir()), [])
            new.unlink()
            new.mkdir()
            wrong_plan = {"build_target": "mbpp4-supplement", "build_authorized": True}
            plan_raw = json.dumps(wrong_plan).encode()
            (new / "execution-plan.json").write_bytes(plan_raw)
            with (
                patch.object(build, "ROOT", root),
                patch.object(build, "__file__", str(operator)),
                patch.object(build, "capture") as process,
            ):
                with self.assertRaisesRegex(ValueError, "reviewed build target differs"):
                    build.build(
                        build.digest(operator.read_bytes()),
                        build.digest(plan_raw),
                        target="development-references",
                    )
                process.assert_not_called()
            self.assertFalse((new / "build-01.json").exists())

    def test_capacity_units_are_explicit_and_invalid_statistics_fail(self):
        self.assertEqual(build.memory_bytes("1.5 GiB"), 1.5 * 1024**3)
        self.assertEqual(build.memory_bytes("2MB"), 2_000_000)
        for invalid in ("nanGiB", "infGB", "-1MB", "1TB", "1.2.3MB"):
            with self.assertRaises(ValueError):
                build.memory_bytes(invalid)

    def test_build_failure_keeps_owned_context_and_never_retries(self):
        for target in ("mbpp4-supplement", "development-references", "reference-batch04-qualification"):
            with self.subTest(target=target):
                self.build_failure(target)

    def build_failure(self, target):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            git_dir = root / ".git"
            git_dir.mkdir()
            records_name = {
                "mbpp4-supplement": build.RECORDS,
                "development-references": build.DEVELOPMENT_RECORDS,
                "reference-batch04-qualification": build.BATCH04_RECORDS,
            }[target]
            records = root / records_name
            records.mkdir(parents=True)
            config = root / "config/sandbox"
            config.mkdir(parents=True)
            (config / "seccomp.json").write_bytes(b"{}")
            operator = root / "operator.py"
            operator.write_bytes(b"inert operator identity")
            plugin_dir = root / "plugins"
            plugin_dir.mkdir()
            (plugin_dir / "docker-buildx").write_bytes(b"inert plugin identity")
            plan = {
                "build_target": target,
                "build_authorized": True,
                "build_operator_sha256": build.digest(operator.read_bytes()),
                "build_command": build.BUILD_COMMAND,
                "base_image": build.BASE_IMAGE,
                "host_inputs_sha256": {},
                "inputs_sha256": {},
                "profile_sha256": build.digest(b"{}").removeprefix("sha256:"),
            }
            plan_raw = json.dumps(plan).encode()
            plan_name = "plan.json" if target == "mbpp4-supplement" else "execution-plan.json"
            (records / plan_name).write_bytes(plan_raw)
            commands = []

            class InertBuildControl(DockerControl):
                def __init__(self, *_args):
                    super().__init__(["unused"], {})

                def command(self, arguments, *, seconds=10):
                    commands.append(arguments)
                    if arguments[:2] == ["buildx", "build"]:
                        raise ValueError("synthetic build timeout; daemon state unknown")
                    if arguments[:2] == ["buildx", "du"]:
                        return json.dumps(
                            {
                                "Description": "pulled from docker.io/library/" + build.BASE_IMAGE,
                                "Mutable": False,
                            }
                        ).encode()
                    if arguments[0] == "stats":
                        return b'{"name":"tid-a","cpu":"0%","memory":"1MiB / 8GiB"}\n'
                    return b""

                def metadata(self, arguments, *, seconds=10):
                    if arguments[0] == "info" and "MemTotal" in arguments[-1]:
                        return {"memory": 8 * 1024**3, "cpus": 4}
                    return {}

            def git_capture(arguments, **_kwargs):
                if "rev-parse" in arguments:
                    raw = str(git_dir).encode() + b"\n"
                elif "log" in arguments:
                    raw = b"git:synthetic-source-head\n"
                else:
                    raw = b""
                return Capture(raw, 0, False, False)

            with (
                patch.object(build, "ROOT", root),
                patch.object(build, "__file__", str(operator)),
                patch.object(build, "PLUGIN_DIRECTORY", plugin_dir),
                patch.object(build, "BATCH04_PRIVATE_BUILD", root / "private-build"),
                patch.object(build, "capture", side_effect=git_capture),
                patch.object(build, "BuildControl", InertBuildControl),
                patch.object(build, "host_hashes", return_value={}),
                patch.object(build, "prepare_context", return_value={}),
                patch.object(
                    build,
                    "service_snapshot",
                    return_value=[{"name": "/tid-a", "running": True, "health": None}],
                ),
                patch.object(build, "assess", return_value={"runtime_blockers": []}),
                patch.object(build.shutil, "disk_usage", return_value=SimpleNamespace(free=6 * 1024**3)),
            ):
                result = build.build(
                    build.digest(operator.read_bytes()), build.digest(plan_raw), target=target
                )
            receipt_path = (
                root / "private-build/build-01.json"
                if target == "reference-batch04-qualification"
                else records / "build-01.json"
            )
            self.assertEqual(
                result["receipt"],
                str(receipt_path)
                if target == "reference-batch04-qualification"
                else f"{records_name}/build-01.json",
            )
            self.assertFalse(result["complete"])
            receipt = json.loads(receipt_path.read_text())
            retained = [event for event in receipt["events"] if event["kind"] == "owned_context_retained"]
            self.assertEqual(len(retained), 1)
            self.assertTrue(Path(retained[0]["path"]).is_dir())
            self.assertEqual(sum(arguments[:2] == ["buildx", "build"] for arguments in commands), 1)
            self.assertFalse(receipt["automatic_retry"])
            self.assertFalse(receipt["manifest_advanced"])
            self.assertFalse((records / "image.json").exists())
