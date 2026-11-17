"""Inert bytes and synthetic outer receipts only; no Docker or Python collection."""

from __future__ import annotations

import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.pilot import assess_prospective as a
from src.test_anchoring.inference.manifest import canonical, digest
from src.test_anchoring.scoring.artifacts import collect
from tests.inference.test_response_envelope import EnvelopeFixture


class ProspectiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fixture = EnvelopeFixture(self.root)
        self.manifest = self.fixture.manifest
        for request in self.manifest["requests"]:
            self.fixture.generation(
                request["ordinal"],
                name=f"{a.GATE}/generations/{digest(self.manifest)}/{request['ordinal']:08d}",
                raw=b"```python\ninert authored bytes\n```\n"
                if request["ordinal"] != 5
                else b"```other\nrejected inert bytes\n```\n",
            )
        (self.root / a.BASE).mkdir(parents=True)
        (self.root / a.PUBLIC).mkdir(parents=True)

    def admit(self):
        return a.admission_rows(self.root, self.manifest, self.fixture.context, prepare=True)

    def test_all_six_body_input_binding_rejected_zero_and_no_parser(self):
        # A byte-only preparation must work even when every source parser is denied.
        with patch("ast.parse", side_effect=AssertionError("host parser forbidden")):
            rows, inputs = self.admit()
        self.assertEqual(len(rows), 6)
        self.assertEqual(len(inputs), 5)
        raw = (self.root / rows[0]["directory"] / "suite.py").read_bytes()
        self.assertNotEqual(a.identity(raw), inputs[0]["suite_sha256"])
        self.assertEqual(inputs[0]["suite_sha256"], a.identity(b"inert authored bytes\n"))
        self.assertEqual(inputs[0]["generation_receipt"], rows[0]["admission"])
        plan = {
            "version": 2,
            "evidence_kind": "development",
            "manifest": self.fixture.context["manifest"],
            "response_context": self.fixture.context,
            "primary_response_context": None,
            "implementations": [
                {
                    "task_id": "fixture-1",
                    "material_sha256": self.manifest["requests"][0]["material_sha256"],
                    "reference_sha256": "1" * 64,
                    "defect_sha256": "2" * 64,
                }
            ],
        }
        p = a.record(self.root, "plan.json", plan)
        s = a.record(
            self.root,
            "snapshot.json",
            {"version": 1, "plan_sha256": p["sha256"], "generations": rows, "assessments": []},
        )
        result = collect(self.root, p["path"], p["sha256"], s["path"], s["sha256"])
        self.assertEqual(len(result["cells"]), 6)
        self.assertEqual(result["cells"][5]["score"], 0)
        self.assertEqual(result["cells"][0]["status"], "assessment_missing")

    def test_missing_prospective_policy_and_attempt_authority_refused(self):
        authorization = self.root / self.fixture.context["authorization"]["path"]
        value = json.loads(authorization.read_bytes())
        value["evidence"] = value["evidence"][:-1]
        authorization.write_bytes(canonical(value))
        with self.assertRaises(ValueError):
            self.admit()
        self.assertFalse((self.root / a.ADMISSIONS / "00000000").exists())

    def test_body_raw_attempt_and_sidecar_tampering_refused(self):
        rows, _ = self.admit()
        for name in (
            rows[0]["directory"] + "/suite.py",
            rows[0]["directory"] + "/attempt.json",
            rows[0]["admission"]["path"],
            a.ADMISSIONS + "/00000000/executable-body.py",
        ):
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.subTest(name=name), self.assertRaises(ValueError):
                a.envelope.verify(
                    self.root,
                    self.fixture.context,
                    rows[0]["request_id"],
                    {key: rows[0][key] for key in ("directory", "receipt_sha256", "attempt_sha256")},
                    rows[0]["admission"],
                )
            path.write_bytes(original)
        self.assertEqual(
            a.admission_rows(self.root, self.manifest, self.fixture.context, prepare=False)[0], rows
        )
        with self.assertRaises(FileExistsError):
            self.admit()

    def test_archive_tamper_links_duplicates_and_escaping_refused(self):
        for foreign in ("../escape", "x", "/absolute"):
            output = io.BytesIO()
            with tarfile.open(fileobj=output, mode="w:gz") as archive:
                member = tarfile.TarInfo("x")
                member.size = 1
                archive.addfile(member, io.BytesIO(b"a"))
                extra = tarfile.TarInfo(foreign)
                extra.type = tarfile.SYMTYPE if foreign == "x" else tarfile.REGTYPE
                extra.linkname = "target"
                archive.addfile(extra)
            raw = output.getvalue()
            with self.assertRaises(ValueError):
                a.archive_bytes(
                    raw,
                    {
                        "archive_sha256": a.identity(raw),
                        "files": {"x": {"bytes": 1, "sha256": a.identity(b"a")}},
                    },
                )
        with self.assertRaises(ValueError):
            a.collection(b"wrong archive", {"archive_bytes": 59071, "archive_sha256": a.ARCHIVE})

    def test_execute_denied_then_single_infrastructure_attempt_stops(self):
        rows, _ = self.admit()
        value = {
            "run_id": a.RUN,
            "generations": rows,
            "runtime": {name: "1" * 64 for name in a.RUNTIME_PATHS},
            "schedule": {"sha256": "2" * 64},
            "response_context": self.fixture.context,
        }
        decision = {
            "version": 1,
            "evidence_type": "lead_reviewed_prospective_execution",
            "approved": False,
            "run_id": a.RUN,
            "prepared_sha256": "3" * 64,
            "source_head": "synthetic-reviewed-head",
            "reviewer_session": "different-engineering-session",
        }
        path = self.root / "decision.json"
        path.write_bytes(canonical(decision))
        implementations = {"reference": b"authored inert reference", "defect": b"authored inert defect"}
        for role, content in implementations.items():
            a.publish(self.root, f"{a.GATE}/execution-implementations/{role}.py.txt", content)
        with (
            patch.object(a, "isolated"),
            patch.object(a, "prepared", return_value=value),
            patch.object(
                a, "IMPLEMENTATIONS", {role: a.identity(content) for role, content in implementations.items()}
            ),
            patch.object(
                a.subprocess,
                "check_output",
                side_effect=lambda command, **kwargs: (
                    "synthetic-reviewed-head\n" if command[1] == "rev-parse" else b""
                ),
            ),
            patch("src.test_anchoring.execution.request_backend.authorize") as authorize,
            patch(
                "src.test_anchoring.execution.request_backend.run_request",
                return_value={"complete": False, "reason": "synthetic infrastructure refusal"},
            ) as run,
        ):
            with self.assertRaises(ValueError):
                a.execute(self.root, "3" * 64, path, a.identity(path.read_bytes()))
            self.assertFalse((self.root / a.BASE / "run-01").exists())
            decision["approved"] = 1
            path.write_bytes(canonical(decision))
            with self.assertRaises(ValueError):
                a.execute(self.root, "3" * 64, path, a.identity(path.read_bytes()))
            decision["approved"] = True
            decision["version"] = True
            path.write_bytes(canonical(decision))
            with self.assertRaises(ValueError):
                a.execute(self.root, "3" * 64, path, a.identity(path.read_bytes()))
            decision["version"] = 1
            path.write_bytes(canonical(decision))
            a.execute(self.root, "3" * 64, path, a.identity(path.read_bytes()))
            self.assertEqual(run.call_count, 1)
            self.assertEqual(authorize.call_args.args[0].suite, b"inert authored bytes\n")
            self.assertEqual(
                len(json.loads((self.root / a.BASE / "run-01/index.json").read_bytes())["pairs"]), 1
            )
            with self.assertRaises(FileExistsError):
                a.execute(self.root, "3" * 64, path, a.identity(path.read_bytes()))

    def test_real_backend_authorizes_twelve_and_refuses_old_paths(self):
        """Real evidence/registry/image guards; runtime is never entered."""
        from src.test_anchoring.execution import request_backend as backend
        from src.test_anchoring.execution.preparation import ExecutionRequest

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fixture = EnvelopeFixture(root)
            manifest = fixture.manifest
            (root / a.BASE).mkdir(parents=True)
            (root / a.PUBLIC).mkdir(parents=True)
            for request in manifest["requests"]:
                fixture.generation(
                    request["ordinal"],
                    name=f"{a.GATE}/generations/{digest(manifest)}/{request['ordinal']:08d}",
                    raw=f"```python\ninert authored cell {request['ordinal']}\n```\n".encode(),
                )
            generations, inputs = a.admission_rows(root, manifest, fixture.context, prepare=True)
            implementations = {
                role: (a.ROOT / f"config/sandbox/toy_{name}.py.txt").read_bytes()
                for role, name in (("reference", "reference"), ("defect", "bug"))
            }
            identities = [a.identity(raw) for raw in implementations.values()]
            image = (a.ROOT / "config/sandbox/reusable-image.json").read_bytes()
            a.publish(root, f"{a.GATE}/sandbox-image.json", image)
            a.record(root, f"{a.GATE}/execution-inputs.json", {"version": 1, "inputs": inputs})
            schedule = a.record(
                root,
                f"{a.GATE}/execution-schedule.json",
                {
                    "version": 1,
                    "requests": [
                        {"request_id": row["request_id"], "implementation_sha256s": identities}
                        for row in generations
                    ],
                },
            )
            pending = canonical(
                {"execution_authorized": False, "evidence_type": "synthetic pending preparation"}
            )
            original = a.publish(root, a.BASE + "/prepared.json", pending)
            evidence = a.publish(root, a.PREPARED_EVIDENCE, pending)
            authorization: dict[str, Any] = {
                "version": 1,
                "purpose": "pilot",
                "image_manifest_sha256": a.identity(image),
                "registry_sha256": a.identity(
                    (a.ROOT / "config/sandbox/implementation-registry.json").read_bytes()
                ),
                "research_sha256": a.identity((root / "config/research.json").read_bytes()),
                "schedule_sha256": schedule["sha256"],
                "evidence": [evidence, fixture.context["authorization"]],
            }
            # Only the record root is replaced. No prefix, registry, source/image
            # binding or BODY evidence checks are mocked.
            with (
                patch.object(backend, "ROOT", root),
                patch.object(backend, "verified_runtime", side_effect=AssertionError("runtime forbidden")),
                patch.object(
                    backend.subprocess, "Popen", side_effect=AssertionError("Docker/process forbidden")
                ),
            ):
                for row in generations:
                    sidecar = a.decode(a.bounded(root / row["admission"]["path"]))
                    body = a.bounded(root / sidecar["body"]["path"])
                    for implementation in implementations.values():
                        a_path = root / a.GATE / "execution-authorization.json"
                        a_path.write_bytes(canonical(authorization))
                        _, authority = backend.authorize(ExecutionRequest(body, implementation), "pilot")
                        self.assertEqual(authority["authorized_request_ids"], [row["request_id"]])
                authorization["evidence"][0] = original
                a_path.write_bytes(canonical(authorization))
                with self.assertRaisesRegex(ValueError, "outside record scopes"):
                    backend.authorize(ExecutionRequest(body, implementation), "pilot")
                authorization["evidence"][0] = evidence
                a_path.write_bytes(canonical(authorization))
                first = inputs[0]
                private_sidecar = a.publish(
                    root,
                    a.BASE + "/old-admission.json",
                    a.bounded(root / first["generation_receipt"]["path"]),
                )
                first["generation_receipt"] = private_sidecar
                (root / a.GATE / "execution-inputs.json").write_bytes(
                    canonical({"version": 1, "inputs": inputs})
                )
                with self.assertRaisesRegex(ValueError, "outside record scopes"):
                    backend.authorize(ExecutionRequest(body, implementation), "pilot")
                first["generation_receipt"] = generations[0]["admission"]
                (root / a.GATE / "execution-inputs.json").write_bytes(
                    canonical({"version": 1, "inputs": inputs})
                )
                with self.assertRaisesRegex(ValueError, "exact request bytes absent"):
                    backend.authorize(
                        ExecutionRequest(a.bounded(root / row["directory"] / "suite.py"), implementation),
                        "pilot",
                    )
                (root / a.PREPARED_EVIDENCE).write_bytes(pending + b" ")
                with self.assertRaisesRegex(ValueError, "evidence identity mismatch"):
                    backend.authorize(ExecutionRequest(body, implementation), "pilot")
