"""Exercise T068's metadata-only plan verification without evaluating candidate bytes."""

import hashlib
import json
import os
import stat
import unittest
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts.curation import validate_mbpp429_reference as reference


class Mbpp429PreflightTests(unittest.TestCase):
    def test_retained_plan_and_registry_match_exact_inputs(self):
        plan, prospective_registry = reference.preflight()
        self.assertEqual(reference.baseline.read(reference.PLAN), reference.common.encoded(plan))
        self.assertEqual(reference.baseline.read(reference.PROSPECTIVE_REGISTRY), prospective_registry)
        self.assertEqual([row["request_index"] for row in plan["schedule"]], list(range(13)))
        self.assertEqual(
            plan["case_counts"], {"proposed_domain": 114, "upstream_only": 2, "separate_control": 4}
        )
        self.assertFalse(plan["build_authorized"])
        self.assertFalse(plan["execution_authorized"])
        self.assertIsNone(plan["image_manifest_sha256"])
        active = reference.parse_registry(reference.baseline.read(reference.ACTIVE_REGISTRY))
        prospective = reference.parse_registry(prospective_registry)
        self.assertEqual(
            [(entry.implementation_sha256, entry.public_functions) for entry in prospective[:-1]],
            [(entry.implementation_sha256, entry.public_functions) for entry in active],
        )
        self.assertEqual(prospective[-1].public_functions, ("and_tuples",))

    def test_tampered_suite_bytes_are_refused_before_plan(self):
        source = "config/sandbox/development-reference-batch-02/mbpp-429-suite-00.py.txt"
        original_read = reference.baseline.read

        def read(path):
            if path == source:
                return b"changed bytes"
            return original_read(path)

        with patch.object(reference.baseline, "read", side_effect=read):
            with self.assertRaisesRegex(ValueError, "immutable preparation bytes differ"):
                reference.preflight()

    def test_staging_writes_only_exact_projection_under_private_root(self):
        active = reference.baseline.read(reference.ACTIVE_REGISTRY)
        plan, files = reference.build_context_plan()
        self.assertEqual(
            reference.baseline.read(reference.BUILD_CONTEXT_PLAN), reference.common.encoded(plan)
        )
        self.assertEqual(plan["cached_dependency"], reference.DEPENDENCY_BASE)
        self.assertFalse(plan["build_authorized"])
        self.assertFalse(plan["execution_authorized"])
        command = plan["future_build_command"]
        self.assertIn("--network=none", command)
        self.assertIn("--pull=false", command)
        self.assertEqual(command[-1], plan["private_build_paths"]["context"])
        self.assertEqual(command[command.index("--iidfile") + 1], plan["private_build_paths"]["image_id"])

        with TemporaryDirectory(prefix="t068-test-") as directory:
            root = Path(directory).resolve()
            context = reference.stage_build_context(root)
            self.assertEqual(list(root.iterdir()), [context])
            reference.verify_context(context, files)
            with self.assertRaisesRegex(ValueError, "empty private owned build root required"):
                reference.stage_build_context(root)

        registry_destination = reference.SOURCE_MAP[reference.ACTIVE_REGISTRY]
        self.assertEqual(files[registry_destination], reference.baseline.read(reference.PROSPECTIVE_REGISTRY))
        self.assertEqual(reference.baseline.read(reference.ACTIVE_REGISTRY), active)
        expected = {
            reference.SOURCE_MAP[name]: raw
            for name, raw in reference.source_snapshot().items()
            if name != reference.ACTIVE_REGISTRY
        }
        self.assertEqual({name: raw for name, raw in files.items() if name != registry_destination}, expected)

    def test_sealed_payload_modes_survive_restrictive_umask(self):
        plan, files = reference.verified_build_context()
        self.assertEqual(
            plan["context_modes"],
            {
                "private_root": "0700",
                "copied_file": "0644",
                "copied_child_directory": "0755",
            },
        )
        with TemporaryDirectory(prefix="t068-private-modes-") as temporary:
            root = Path(temporary).resolve()
            previous = os.umask(0o077)
            try:
                context = reference.stage_build_context(root)
            finally:
                os.umask(previous)
            self.assertEqual(stat.S_IMODE(root.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(context.stat().st_mode), 0o700)
            for name in files:
                self.assertEqual(stat.S_IMODE((context / name).stat().st_mode), 0o644)
            for directory in reference.copied_directories(files):
                self.assertEqual(stat.S_IMODE((context / directory).stat().st_mode), 0o755)

            probe = context / "probe.py"
            probe.chmod(0o600)
            with self.assertRaisesRegex(ValueError, "context file mode differs"):
                reference.verify_context(context, files)
            probe.chmod(0o644)
            (context / "src").chmod(0o700)
            with self.assertRaisesRegex(ValueError, "context child directory mode differs"):
                reference.verify_context(context, files)

    def test_staging_refuses_stale_context_plan_before_creating_files(self):
        original_read = reference.baseline.read

        def read(path):
            if path == reference.BUILD_CONTEXT_PLAN:
                return b"{}"
            return original_read(path)

        with TemporaryDirectory(prefix="t068-test-") as directory:
            root = Path(directory).resolve()
            with patch.object(reference.baseline, "read", side_effect=read):
                with self.assertRaisesRegex(ValueError, "retained build context plan differs"):
                    reference.stage_build_context(root)
            self.assertEqual(list(root.iterdir()), [])

    def test_context_verifies_bytes_and_rejects_unplanned_entries(self):
        files = {"Dockerfile": b"fixture recipe", "config/stub.json": b"{}"}
        with TemporaryDirectory(prefix="t068-test-") as directory:
            context = Path(directory).resolve()
            recipe = context / "Dockerfile"
            recipe.write_bytes(files["Dockerfile"])
            recipe.chmod(0o644)
            stub = context / "config/stub.json"
            stub.parent.mkdir(mode=0o755)
            stub.parent.chmod(0o755)
            stub.write_bytes(files["config/stub.json"])
            stub.chmod(0o644)
            reference.verify_context(context, files)

            stub.write_bytes(b"[]")
            with self.assertRaisesRegex(ValueError, "projected context bytes differ"):
                reference.verify_context(context, files)
            stub.unlink()
            with self.assertRaisesRegex(ValueError, "projected context files are missing"):
                reference.verify_context(context, files)

            stub.symlink_to(recipe)
            with self.assertRaisesRegex(ValueError, "projected context contains a symlink"):
                reference.verify_context(context, files)
            stub.unlink()
            stub.write_bytes(files["config/stub.json"])
            stub.chmod(0o644)
            (context / ".dockerignore").write_text("*")
            with self.assertRaisesRegex(ValueError, "projected context contains an unexpected file"):
                reference.verify_context(context, files)


class Mbpp429CachedBuildTests(unittest.TestCase):
    def test_disabled_operator_refuses_before_effects(self):
        with (
            patch.object(reference, "verified_build_context") as load,
            patch.object(reference.os, "open") as open_path,
            patch.object(reference.cached_builder, "BuildControl") as docker,
        ):
            with self.assertRaisesRegex(ValueError, "cached build is not authorized"):
                reference.build_cached_image("head", "operator", "plan", "client", "plugin")
            load.assert_not_called()
            open_path.assert_not_called()
            docker.assert_not_called()

    def test_build_command_requires_exact_disabled_template(self):
        plan, _ = reference.verified_build_context()
        root = Path("/private/tmp/t068 fixture")
        argv = reference.build_argv(plan, root)
        self.assertEqual(argv[-1], str(root / "context"))
        self.assertEqual(argv[argv.index("--iidfile") + 1], str(root / "image-id"))
        for position, substitute in (
            (argv.index("--network=none"), "--network=default"),
            (argv.index("--pull=false"), "--pull=true"),
            (argv.index("--builder") + 1, "remote"),
        ):
            command = list(plan["future_build_command"])
            command[position] = substitute
            with self.assertRaisesRegex(ValueError, "exact reviewed cached build command required"):
                reference.build_argv(dict(plan, future_build_command=command), root)

    def test_cached_image_refuses_changed_tag_or_onbuild(self):
        identity = reference.DEPENDENCY_BASE["image_id"]
        image = self.image(identity)
        for responses in (
            [dict(image, Id="sha256:" + "0" * 64)],
            [image, ["RUN fixture-trigger"]],
        ):
            control = Mock()
            control.metadata.side_effect = responses
            with self.assertRaises(ValueError):
                reference.verify_image(control, reference.DEPENDENCY_BASE["local_tag"], identity)
            control.command.assert_not_called()

        control = Mock()
        control.metadata.side_effect = [image, None]
        self.assertEqual(
            reference.verify_image(control, reference.DEPENDENCY_BASE["local_tag"], identity), image
        )
        control.metadata.assert_called_with(
            ["image", "inspect", "--format", '{{json (index .Config "OnBuild")}}', identity]
        )

    @staticmethod
    def image(identity):
        return {
            "Id": identity,
            "Architecture": "arm64",
            "Config": {
                "Labels": {"org.gatech.team18.task": "T002"},
                "User": "65532:65532",
                "WorkingDir": "/tmp",
                "Entrypoint": ["/usr/bin/env"],
            },
        }

    def test_stubbed_operator_retains_only_one_attempt(self):
        plan = {
            "build_authorized": True,
            "staging_driver_sha256": "operator",
            "future_build_command": reference.cached_builder.SMALL_BATCH_BUILD_COMMAND,
            "source_map": {},
            "context_sha256": {},
        }
        preflight = {
            "prospective_image_inputs_sha256": {},
            "host_inputs_sha256": {},
            "seccomp_profile_sha256": "sha256:profile",
        }
        plan["preflight_sha256"] = reference.common.digest(reference.common.encoded(preflight))
        plan["cached_dependency"] = reference.DEPENDENCY_BASE
        plan["base_image"] = reference.BASE_IMAGE
        plan_sha = reference.common.digest(reference.common.encoded(plan))
        files = {"fixture.txt": b"inert context bytes"}
        before = [{"name": "/tid-fixture", "running": True, "health": "healthy"}]
        image_id = "sha256:" + "1" * 64
        dependency = reference.DEPENDENCY_BASE["image_id"]
        for fault in (None, "build", "preflight", "plan", "head", "context"):
            with (
                self.subTest(fault=fault),
                TemporaryDirectory(prefix="t068-operator-test-") as temporary,
            ):
                private = Path(temporary).resolve()
                root = private / "T068" / "build-01"
                argv = reference.build_argv(plan, root)
                control = Mock()
                control.base = argv[:5]
                state = SimpleNamespace(launch_count=0)

                def command(arguments, argv=argv, fault=fault, root=root, state=state):
                    if arguments == argv[5:]:
                        state.launch_count += 1
                        if fault == "build":
                            raise ValueError("fixture daemon failure")
                        (root / "image-id").write_text(image_id + "\n")
                        if fault == "context":
                            (root / "context/fixture.txt").write_bytes(b"changed")
                        return b""
                    if arguments[:3] == ["ps", "-aq", "--no-trunc"]:
                        return b""
                    if arguments == ["ps", "--format", "{{.Names}}"]:
                        return b"tid-fixture\n"
                    if arguments[:2] == ["stats", "--no-stream"]:
                        return b'{"name":"tid-fixture","cpu":"10%","memory":"20MiB / 4GiB"}\n'
                    if arguments == ["buildx", "inspect", "default"]:
                        return b"Name: default\nDriver: docker\nNodes:\n"
                    raise AssertionError(arguments)

                def metadata(arguments):
                    if arguments[:2] == ["image", "inspect"]:
                        if arguments[3] == '{{json (index .Config "OnBuild")}}':
                            return []
                        return self.image(image_id if arguments[-1] == image_id else dependency)
                    if arguments[0] == "version":
                        return {}
                    if arguments[0] == "info":
                        return {"memory": 6 * 1024**3, "cpus": 6}
                    raise AssertionError(arguments)

                def current_plan(fault=fault, state=state):
                    return (
                        dict(plan, source_map={"changed": "fixture.txt"})
                        if state.launch_count and fault == "plan"
                        else plan
                    ), files

                def current_preflight(fault=fault, state=state):
                    return (
                        dict(preflight, host_inputs_sha256={"changed": "input"})
                        if state.launch_count and fault == "preflight"
                        else preflight
                    ), b""

                def current_head(_head, fault=fault, state=state):
                    if state.launch_count and fault == "head":
                        raise ValueError("fixture checkout changed")

                control.command.side_effect = command
                control.metadata.side_effect = metadata
                with (
                    patch.object(reference, "BUILD_AUTHORIZED", True),
                    patch.object(reference, "BUILD_ROOT", root),
                    patch.object(reference, "verified_build_context", side_effect=current_plan),
                    patch.object(reference, "verified_preflight", side_effect=current_preflight),
                    patch.object(reference, "verify_checkout", side_effect=current_head),
                    patch.object(reference, "verify_tools"),
                    patch.object(reference, "git_output", return_value=str(private)),
                    patch.object(
                        reference.shutil, "disk_usage", return_value=SimpleNamespace(free=6 * 1024**3)
                    ),
                    patch.object(
                        reference.cached_builder, "capture", side_effect=AssertionError("external command")
                    ),
                    patch.object(reference.cached_builder, "BuildControl", return_value=control),
                    patch.object(reference.cached_builder, "service_snapshot", return_value=before),
                    patch.object(reference.cached_builder, "assess", return_value={"runtime_blockers": []}),
                ):
                    result = reference.build_cached_image("head", "operator", plan_sha, "client", "plugin")
                    if fault in (None, "build"):
                        with self.assertRaises(FileExistsError):
                            reference.build_cached_image("head", "operator", plan_sha, "client", "plugin")
                self.assertEqual(result["complete"], fault is None)
                self.assertEqual(state.launch_count, 1)
                retained = b"changed" if fault == "context" else files["fixture.txt"]
                self.assertEqual((root / "context/fixture.txt").read_bytes(), retained)
                self.assertEqual((root / "image-manifest.json").exists(), fault is None)
                receipt = json.loads((root / "build-receipt.json").read_bytes())
                self.assertEqual(receipt["complete"], fault is None)
                self.assertEqual((root / "build-plan.json").read_bytes(), reference.common.encoded(plan))
                if fault not in (None, "build"):
                    self.assertIn(
                        "postflight_identity_failure", [event["kind"] for event in receipt["events"]]
                    )
                self.assertFalse(receipt["automatic_retry"])


class Mbpp429RuntimeProjectionTests(unittest.TestCase):
    @staticmethod
    def projection_fixture():
        plan, _ = reference.build_context_plan()
        plan["build_authorized"] = True
        # The build and later execution phases have independently reviewed source.
        plan["staging_driver_sha256"] = "sha256:" + "2" * 64
        preflight, _ = reference.verified_preflight()
        fake_image = "sha256:" + "3" * 64
        candidate = reference.projected_image_manifest(plan, preflight, fake_image)
        return candidate, reference.common.encoded(plan)

    def test_exact_projected_registry_and_finally_restoration(self):
        from src.test_anchoring.execution import implementation_registry as registry
        from src.test_anchoring.execution import restricted_image as image

        original_registry = registry.REGISTRY_PATH
        original_map = image.SOURCE_MAP
        candidate, build_plan = self.projection_fixture()
        with self.assertRaisesRegex(RuntimeError, "fixture interruption"):
            with reference.fixed_runtime_profile(candidate, build_plan) as projected:
                self.assertEqual(
                    registry.REGISTRY_PATH, reference.baseline.ROOT / reference.PROSPECTIVE_REGISTRY
                )
                self.assertEqual(image.SOURCE_MAP[reference.PROSPECTIVE_REGISTRY], reference.ACTIVE_REGISTRY)
                self.assertNotIn(reference.ACTIVE_REGISTRY, projected["inputs_sha256"])
                self.assertEqual(image.verify_inputs(projected), candidate["image_id"])
                _, projected_registry = reference.preflight()
                enrolled = reference.parse_registry(projected_registry)[-1]
                self.assertEqual(registry.implementation_entry(enrolled.implementation_sha256), enrolled)
                with self.assertRaisesRegex(ValueError, "ambient or nested T068 runtime"):
                    with reference.fixed_runtime_profile(candidate, build_plan):
                        self.fail("nested runtime profile was accepted")
                raise RuntimeError("fixture interruption")
        self.assertIs(registry.REGISTRY_PATH, original_registry)
        self.assertIs(image.SOURCE_MAP, original_map)
        self.assertIn(reference.ACTIVE_REGISTRY, candidate["inputs_sha256"])

    def test_ambient_registry_thread_and_report_alias_refused(self):
        candidate, build_plan = self.projection_fixture()
        for ambient in (
            patch.object(reference.implementation_registry, "REGISTRY_PATH", Path("/unreviewed")),
            patch.object(reference.restricted_report, "implementation_entry"),
            patch.object(reference.restricted_launcher, "report_evidence"),
            patch.object(reference.restricted_launcher, "verified_runtime"),
            patch.object(reference.restricted_launcher, "_run_one"),
            patch.object(reference.threading, "active_count", return_value=2),
        ):
            with ambient, self.assertRaisesRegex(ValueError, "ambient or nested T068 runtime"):
                with reference.fixed_runtime_profile(candidate, build_plan):
                    self.fail("ambient runtime profile was accepted")

    def test_historical_build_without_eligible_payload_modes_refused(self):
        candidate, build_plan = self.projection_fixture()
        plan = reference.common.json_value(build_plan)
        del plan["context_modes"]
        with self.assertRaisesRegex(ValueError, "does not bind runtime-readable payload modes"):
            with reference.fixed_runtime_profile(candidate, reference.common.encoded(plan)):
                self.fail("historical build without readable modes was accepted")

    def test_rejects_stale_image_and_plan_without_selecting_inputs(self):
        candidate, build_plan = self.projection_fixture()
        plan = reference.common.json_value(build_plan)
        for image, raw in (
            (dict(candidate, profile_sha256="changed"), build_plan),
            (dict(candidate, runtime_verified=True), build_plan),
            (candidate, reference.common.encoded(dict(plan, execution_authorized=True))),
            (candidate, reference.common.encoded(dict(plan, source_map={}))),
        ):
            with self.assertRaisesRegex(ValueError, "exact projected T068 image manifest"):
                with reference.fixed_runtime_profile(image, raw):
                    self.fail("tampered runtime profile was accepted")


class Mbpp429SerialExecutionTests(unittest.TestCase):
    def test_replacement_requires_independent_identity_and_no_triggers(self):
        image_id = "sha256:" + "1" * 64
        retired_id = "sha256:" + "2" * 64
        base_id = "sha256:" + "3" * 64
        observation = {"Id": image_id, "Architecture": "arm64", "Config": {"User": "65532:65532"}}
        manifest = {
            "image_id": image_id,
            "dependency_base": {"image_id": base_id},
            "runtime_verified": False,
        }
        reference.verify_replacement_image(
            manifest, observation, dict(observation, OnBuild=None), image_id, retired_id
        )
        for candidate, inspected, identity, retired in (
            (manifest, observation, image_id, retired_id),
            (manifest, dict(observation, OnBuild=["RUN false"]), image_id, retired_id),
            (manifest, dict(observation, OnBuild=None, Architecture="amd64"), image_id, retired_id),
            (dict(manifest, runtime_verified=True), dict(observation, OnBuild=None), image_id, retired_id),
            (manifest, dict(observation, OnBuild=None), image_id, image_id),
            (
                dict(manifest, dependency_base={"image_id": image_id}),
                dict(observation, OnBuild=None),
                image_id,
                retired_id,
            ),
        ):
            with self.subTest(inspected=inspected, identity=identity, retired=retired):
                with self.assertRaisesRegex(ValueError, "replacement image identity"):
                    reference.verify_replacement_image(candidate, observation, inspected, identity, retired)

    def test_disabled_serial_operator_refuses_before_effects(self):
        with (
            patch.object(reference, "verified_execution_plan") as load,
            patch.object(reference, "adopted_build") as adopt,
            patch.object(reference.Path, "mkdir") as mkdir,
            patch.object(reference.restricted_launcher, "verified_runtime") as runtime,
        ):
            with self.assertRaisesRegex(ValueError, "serial execution is not authorized"):
                reference.execute_references("head", "operator", "plan", reference.EXECUTION_CLIENT_SHA256)
            for mock in (load, adopt, mkdir, runtime):
                mock.assert_not_called()

    def test_private_build_custody_refuses_changed_or_linked_bytes(self):
        with TemporaryDirectory(prefix="t068-custody-fixture-") as temporary:
            root = Path(temporary).resolve()
            record = root / "build-receipt.json"
            raw = b'{"complete":true}'
            record.write_bytes(raw)
            expected = {record.name: reference.common.digest(raw)}
            self.assertEqual(reference.private_build_bytes(root, expected), {record.name: raw})
            record.write_bytes(b'{"complete":false}')
            with self.assertRaisesRegex(ValueError, "build custody identity differs"):
                reference.private_build_bytes(root, expected)
            alternate = root / "alternate"
            alternate.write_bytes(raw)
            record.unlink()
            record.symlink_to(alternate)
            with self.assertRaisesRegex(ValueError, "private build custody file unavailable"):
                reference.private_build_bytes(root, expected)

    def test_execution_only_client_mismatch_refuses_before_reservation(self):
        with TemporaryDirectory(prefix="t068-client-fixture-") as temporary:
            root = Path(temporary).resolve()
            executable = root / "docker"
            executable.write_bytes(b"unreviewed fixture client")
            destination = root / "execution"
            plan = {
                "execution_authorized": True,
                "build_authorized": False,
                "driver_sha256": "operator",
                "runtime_client_sha256": reference.EXECUTION_CLIENT_SHA256,
            }
            digest = reference.common.digest(reference.common.encoded(plan))
            with (
                patch.object(reference, "EXECUTION_AUTHORIZED", True),
                patch.object(reference, "EXECUTION_ROOT", destination),
                patch.object(reference, "verified_execution_plan", return_value=(plan, [])),
                patch.object(reference, "adopted_build", return_value=({}, b"historical plan", {})),
                patch.object(reference, "verify_checkout"),
                patch.object(reference.cached_builder, "DOCKER", str(executable)),
                patch.object(reference.restricted_launcher, "verified_runtime") as runtime,
            ):
                with self.assertRaisesRegex(ValueError, "reviewed local tool differs"):
                    reference.execute_references(
                        "head", "operator", digest, reference.EXECUTION_CLIENT_SHA256
                    )
            runtime.assert_not_called()
            self.assertFalse(destination.exists())

    def test_inert_serial_attempt_stops_first_typed_mismatch_without_retry(self):
        requests = [reference.ExecutionRequest(f"suite {i}".encode(), b"fixture") for i in range(13)]
        image = "sha256:" + "a" * 64
        plan = {
            "build_authorized": False,
            "execution_authorized": True,
            "driver_sha256": "operator",
            "runtime_client_sha256": reference.EXECUTION_CLIENT_SHA256,
            "case_counts": {"proposed_domain": 13},
            "image_id": image,
            "schedule": [
                {"request_index": i, "proposed_expected_outcome": ["passed", 1, 1, 0]} for i in range(13)
            ],
        }
        digest = reference.common.digest(reference.common.encoded(plan))
        manifest = {"image_id": image, "profile_sha256": "fixture-profile"}
        services = [{"name": "/tid-fixture", "running": True, "health": "healthy"}]
        grant = {"argv": ["--reviewed-client-sha256", "client", "--reviewed-plugin-sha256", "plugin"]}
        for fault in (None, "typed", "copied_id"):
            with self.subTest(fault=fault), TemporaryDirectory(prefix="t068-run-fixture-") as temporary:
                destination = Path(temporary).resolve() / "attempt"
                control = Mock()
                control.base = [reference.cached_builder.DOCKER, "--host", reference.cached_builder.ENDPOINT]
                control.command.return_value = b""
                state = SimpleNamespace(cases=[])

                @contextmanager
                def project(candidate, _plan):
                    yield candidate

                @contextmanager
                def runtime(candidate, control=control, destination=destination):
                    yield control, candidate["image_id"], {}, destination / "unused-profile", {}

                def run_one(
                    _control,
                    current_image,
                    _profile,
                    _path,
                    case,
                    *,
                    boundary_verified,
                    request=None,
                    state=state,
                    fault=fault,
                ):
                    i = len(state.cases)
                    state.cases.append(case)
                    container = format(1 if fault == "copied_id" and i == 2 else i + 1, "064x")
                    framed = len(reference.frame_request(request)) if request else 0
                    raw = "inert receipt fixture"
                    item = {
                        "case": case,
                        "container_id": container,
                        "image_id": current_image,
                        "configuration_verified": True,
                        "cleanup_confirmed": True,
                        "boundary_verified": True,
                        "removal_response_uncertain": False,
                        "execution_enabled": request is not None,
                        "raw_output": raw,
                        "raw_output_encoding": "latin-1",
                        "output_sha256": hashlib.sha256(raw.encode("latin-1")).hexdigest(),
                        "capture": {
                            "returncode": 0,
                            "client_reaped": True,
                            "input_error": None,
                            "timed_out": False,
                            "overflow": False,
                            "input_complete": True,
                            "input_requested": framed,
                            "input_written": framed,
                        },
                    }
                    if request is None:
                        self.assertFalse(boundary_verified)
                    else:
                        self.assertTrue(boundary_verified)
                        item["outcome"] = {
                            "suite_sha256": hashlib.sha256(request.suite).hexdigest(),
                            "implementation_sha256": hashlib.sha256(request.implementation).hexdigest(),
                            "status": "passed",
                            "collected": True if fault == "typed" and i == 2 else 1,
                            "passed": 1,
                            "failed": 0,
                            "skipped": 0,
                            "trusted_outer_completion": True,
                            "runtime_provenance": {
                                "image_id": current_image,
                                "container_id": container,
                                "profile_sha256": "fixture-profile",
                            },
                        }
                    return item

                def snapshot(_control, raw_writer):
                    raw_writer(reference.common.encoded(services))
                    return services

                with (
                    patch.object(reference, "EXECUTION_AUTHORIZED", True),
                    patch.object(reference, "EXECUTION_ROOT", destination),
                    patch.object(reference, "verified_execution_plan", return_value=(plan, requests)),
                    patch.object(reference, "adopted_build", return_value=(manifest, b"plan", grant)),
                    patch.object(reference, "verify_checkout"),
                    patch.object(reference, "verify_local_tool") as verify_client,
                    patch.object(reference, "verified_capacity", return_value={"fixture_capacity": True}),
                    patch.object(reference, "fixed_runtime_profile", side_effect=project),
                    patch.object(reference.shutil, "which", return_value=reference.cached_builder.DOCKER),
                    patch.object(
                        reference.cached_builder, "capture", side_effect=AssertionError("external command")
                    ),
                    patch.object(reference.cached_builder, "service_snapshot", side_effect=snapshot),
                    patch.object(reference.restricted_launcher, "verified_runtime", runtime),
                    patch.object(reference.restricted_launcher, "_run_one", run_one),
                    patch.object(reference, "_DEFAULT_RUNTIME", (runtime, run_one)),
                ):
                    result = reference.execute_references(
                        "head", "operator", digest, reference.EXECUTION_CLIENT_SHA256
                    )
                    self.assertEqual(verify_client.call_count, 2)
                    self.assertTrue(
                        all(
                            args == (Path(reference.cached_builder.DOCKER), reference.EXECUTION_CLIENT_SHA256)
                            for args, kwargs in verify_client.call_args_list
                        )
                    )
                    with self.assertRaises(FileExistsError):
                        reference.execute_references(
                            "head", "operator", digest, reference.EXECUTION_CLIENT_SHA256
                        )
                self.assertEqual(result["complete"], fault is None)
                self.assertEqual(state.cases, ["probe"] + ["request"] * (13 if fault is None else 2))
                self.assertEqual(result["retained_requests"], 13 if fault is None else 2)
                self.assertEqual(result["matched_requests"], 13 if fault is None else 1)
                self.assertTrue(result["shared_services_unchanged"])
                self.assertEqual(result["remaining_course_containers"], 0)
                self.assertEqual(json.loads((destination / "summary.json").read_bytes()), result)
                self.assertTrue((destination / "request-01.json").is_file())
                self.assertEqual((destination / "request-02-intent.json").exists(), fault is None)


if __name__ == "__main__":
    unittest.main()
