"""Authored-inert byte/JSON fixtures; no source parsing or execution."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
import warnings
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from src.test_anchoring.inference import response_envelope as envelope
from src.test_anchoring.inference.adapter import _authorize_records
from src.test_anchoring.inference.manifest import digest, make_manifest, manifest_digest
from src.test_anchoring.inference.response_envelope import (
    POLICY,
    PROPOSAL,
    RAW_LIMIT,
    execution_input,
    extract,
    prepare,
    verify,
)
from src.test_anchoring.inference.secondary import make_secondary_manifest, secondary_manifest_digest
from tests.inference.test_inference import activate_fixture, fixtures, record
from tests.inference.test_secondary import panel_fixture


class EnvelopeFixture:
    def __init__(self, root, manifest=None, *, gate=None, activate=True):
        self.root = root
        self.manifest = manifest or make_manifest(**fixtures())
        self.gate = gate or ("records/pilot" if self.manifest["purpose"] == "pilot" else "config/freeze")
        if activate:
            activate_fixture(root, self.manifest)
        manifest_ref = record(root, f"{self.gate}/generation-manifest.json", self.manifest)
        self.policy = {
            "version": 1,
            "evidence_type": "response_policy_freeze",
            "policy_id": POLICY,
            "proposal_sha256": PROPOSAL,
            "manifest": manifest_ref,
            "scope": "all_requests_conditions_seeds_models",
        }
        policy_ref = record(root, f"{self.gate}/response-policy.json", self.policy)
        base = "records/pilot" if self.manifest["purpose"] == "pilot" else "config/freeze"
        approval = json.loads((root / base / "generation-authorization.json").read_text())
        approval["manifest_sha256"] = manifest_ref["sha256"]
        approval["evidence"] = [
            r for r in approval["evidence"] if not r["path"].endswith("response-policy.json")
        ] + [policy_ref]
        self.context = {
            "manifest": manifest_ref,
            "policy": policy_ref,
            "authorization": record(root, f"{self.gate}/generation-authorization.json", approval),
        }

    def generation(self, ordinal=0, raw=b"```python\r\nauthored inert bytes\n```\r\n", *, name="raw"):
        request = self.manifest["requests"][ordinal]
        identify = secondary_manifest_digest if "method_id" in self.manifest else manifest_digest
        _, authority = _authorize_records(self.root, self.manifest["purpose"], self.gate, identify)
        attempt = record(
            self.root,
            f"{name}/attempt.json",
            {"request": request, "authority": authority, "started_at_unix": 1},
        )
        output = record(
            self.root,
            f"{name}/backend-output.json",
            {"text": raw.decode(), "token_ids": [], "finish_reason": "stop", "stop_reason": None},
        )
        (self.root / name / "suite.py").write_bytes(raw)
        receipt = record(
            self.root,
            f"{name}/receipt.json",
            {
                "version": 1,
                "request_id": request["request_id"],
                "request_sha256": digest(request),
                "manifest_sha256": digest(self.manifest),
                "status": "completed",
                "suite_sha256": hashlib.sha256(raw).hexdigest(),
                "backend_output_sha256": output["sha256"],
                "elapsed_seconds": 0.1,
            },
        )
        return {"directory": name, "receipt_sha256": receipt["sha256"], "attempt_sha256": attempt["sha256"]}

    def prepare(self, generation, destination="derived", ordinal=0, **kwargs):
        return prepare(
            self.root,
            self.context,
            self.manifest["requests"][ordinal]["request_id"],
            generation,
            destination,
            **kwargs,
        )

    def verify(self, generation, ref, ordinal=0, **kwargs):
        return verify(
            self.root,
            self.context,
            self.manifest["requests"][ordinal]["request_id"],
            generation,
            ref,
            **kwargs,
        )


class ByteTests(unittest.TestCase):
    def test_exact_bytes_forms_line_endings_empty_and_raw_markers(self):
        cases = [
            (b"raw authored bytes\r\n", "raw", b"raw authored bytes\r\n"),
            (b'# ```python\ntext = "```"\n', "raw", b'# ```python\ntext = "```"\n'),
            (b"```python\nbody\n```", "python_fence", b"body\n"),
            (b"```\r\none\ntwo\r\n```\r\n", "unlabelled_fence", b"one\ntwo\r\n"),
            (b"```\n```\n", "unlabelled_fence", b""),
            (b"", "raw", b""),
            (b'"""\n```python\nmarker\n```\n"""', "raw", b'"""\n```python\nmarker\n```\n"""'),
            (b"Here is the test:\n```\nx\n```", "raw", b"Here is the test:\n```\nx\n```"),
            (b"x" * RAW_LIMIT, "raw", b"x" * RAW_LIMIT),
        ]
        for raw, form, body in cases:
            with self.subTest(raw=raw[:40]):
                result = extract(raw)
                self.assertEqual((result["form"], result["disposition"]), (form, "accepted"))
                self.assertEqual(raw[result["start"] : result["end"]], body)

    def test_rejected_candidates_and_limit_before_extraction(self):
        cases = [
            b" ```python\nx\n```",
            b"\xef\xbb\xbf```\nx\n```",
            b"```javascript\nx\n```",
            b"```python\nx\n```\n\n",
            b"```python\nx\n```\nprose",
            b"```\nx\n```\n```\nx\n```",
            b"```python\nx",
            b"```python\nbody\r```",
            b"```python\nx\n````",
            b"```\nx\n ```\n```",
            b"```\n" + b"x" * RAW_LIMIT + b"\n```",
        ]
        for raw in cases:
            with self.subTest(raw=raw[:40]):
                result = extract(raw)
                self.assertEqual(result["disposition"], "rejected")
                self.assertIsNone(result["start"])
        self.assertEqual(extract(cases[-1])["reason"], "over_limit")


class OriginalCampaignPolicyTests(unittest.TestCase):
    def test_indirect_policy_requires_the_exact_pre_output_chain(self):
        for change, message in (
            ("none", None),
            ("wrong_run", "policy absent"),
            ("other_owner", "exact original campaign approval"),
            ("other_proposal", "does not bind"),
            ("other_manifest", "does not bind"),
            ("corrupt_archive", "technical freeze changed"),
            ("missing_member", "missing or ambiguous"),
            ("duplicate_member", "missing or ambiguous"),
            ("changed_policy", "differs from pre-output"),
        ):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                fixture = EnvelopeFixture(root, make_manifest(**fixtures(purpose="evaluation")))
                context = fixture.context
                auth_path = context["authorization"]["path"]
                authority = json.loads((root / auth_path).read_bytes())
                authority["evidence"].remove(context["policy"])
                policy_bytes = (root / context["policy"]["path"]).read_bytes()
                run_id = fixture.manifest["run_id"]
                manifest_sha = context["manifest"]["sha256"]
                package = BytesIO()
                with ZipFile(package, "w") as archive, warnings.catch_warnings():
                    warnings.filterwarnings("ignore", "Duplicate name:", UserWarning)
                    if change != "missing_member":
                        archive.writestr(
                            context["policy"]["path"],
                            policy_bytes + (b" " if change == "changed_policy" else b""),
                        )
                    if change == "duplicate_member":
                        archive.writestr(context["policy"]["path"], policy_bytes)
                archive_bytes = package.getvalue()
                provenance = root / envelope.CAMPAIGN_PROVENANCE
                provenance.mkdir(parents=True)
                (provenance / "technical-freeze.zip").write_bytes(
                    b"changed" if change == "corrupt_archive" else archive_bytes
                )
                proposal = record(
                    root,
                    f"{envelope.CAMPAIGN_PROVENANCE}/approval-proposal.json",
                    {
                        "run_id": run_id,
                        "manifest": {"file_sha256": manifest_sha},
                        "technical_freeze_archive_sha256": hashlib.sha256(archive_bytes).hexdigest(),
                    },
                )
                owner = record(
                    root,
                    envelope.CAMPAIGN_OWNER,
                    {"approved": True, "proposal_sha256": proposal["sha256"], "run_id": run_id},
                )
                preflight = record(
                    root,
                    envelope.CAMPAIGN_PREFLIGHT,
                    {
                        "approval_proposal_sha256": digest("other")
                        if change == "other_proposal"
                        else proposal["sha256"],
                        "owner_approval_sha256": owner["sha256"],
                        "run_id": run_id,
                    },
                )
                authority["evidence"].extend([owner, preflight])
                context["authorization"] = record(root, auth_path, authority)
                original = (root / auth_path).read_bytes()
                with patch.multiple(
                    envelope,
                    PARENT_RUN_ID="other-run" if change == "wrong_run" else run_id,
                    PARENT_SCOPE_SHA256=proposal["sha256"],
                    PARENT_MANIFEST_FILE_SHA256=digest("other")
                    if change == "other_manifest"
                    else manifest_sha,
                    CAMPAIGN_OWNER_SHA256=digest("other") if change == "other_owner" else owner["sha256"],
                ):
                    if message:
                        with self.assertRaisesRegex(ValueError, message):
                            envelope._context(root, context)
                    else:
                        manifest, admitted = envelope._context(root, context)
                        self.assertEqual(manifest, fixture.manifest)
                        self.assertEqual(admitted["authorization_sha256"], context["authorization"]["sha256"])
                self.assertEqual(original, (root / auth_path).read_bytes())


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fixture = EnvelopeFixture(self.root)

    def test_write_once_derived_chain_and_raw_immutability(self):
        f = self.fixture
        generation = f.generation()
        original = {p.name: p.read_bytes() for p in (self.root / "raw").iterdir()}
        ref = f.prepare(generation)
        value = f.verify(generation, ref)
        self.assertEqual(value["evidence_type"], "DERIVED_response_admission")
        self.assertEqual((self.root / value["body"]["path"]).read_bytes(), b"authored inert bytes\n")
        self.assertNotEqual(value["suite_sha256"], value["raw_suite"]["sha256"])
        row = execution_input(value, ref)
        assert row is not None
        self.assertEqual(row["generation_receipt"], ref)
        self.assertEqual(original, {p.name: p.read_bytes() for p in (self.root / "raw").iterdir()})
        with self.assertRaises(FileExistsError):
            f.prepare(generation)
        (self.root / "partial").mkdir()
        with self.assertRaises(FileExistsError):
            f.prepare(generation, "partial")

    def test_policy_must_be_in_both_original_authorization_and_attempt(self):
        f = self.fixture
        generation = f.generation()
        original = json.loads((self.root / "raw/attempt.json").read_text())
        for change in ("missing", "extra", "authorization"):
            value = deepcopy(original)
            if change == "missing":
                value["authority"]["evidence"] = []
            elif change == "extra":
                value["authority"]["fake_policy"] = f.context["policy"]
            else:
                value["authority"]["authorization_sha256"] = digest("wrong")
            generation["attempt_sha256"] = record(self.root, "raw/attempt.json", value)["sha256"]
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "authority"):
                f.prepare(generation, change)
        approval = json.loads((self.root / f.context["authorization"]["path"]).read_text())
        approval["evidence"].remove(f.context["policy"])
        f.context["authorization"] = record(self.root, f.context["authorization"]["path"], approval)
        with self.assertRaisesRegex(ValueError, "policy absent"):
            f.prepare(generation)

    def test_tamper_symlinks_paths_hashes_and_duplicate_json_refused(self):
        f = self.fixture
        generation = f.generation()
        ref = f.prepare(generation)
        body = self.root / "derived/executable-body.py"
        body.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "body changed"):
            f.verify(generation, ref)
        body.unlink()
        body.symlink_to(self.root / "raw/suite.py")
        with self.assertRaisesRegex(ValueError, "symlink"):
            f.verify(generation, ref)
        for destination in ("../escape", "/escape", "raw/child", "a//b"):
            with self.subTest(destination=destination), self.assertRaises(ValueError):
                f.prepare(generation, destination)
        (self.root / "alias").symlink_to(self.root / "raw", target_is_directory=True)
        bad = dict(generation, directory="alias")
        with self.assertRaisesRegex(ValueError, "symlink"):
            f.prepare(bad, "other")
        raw = b'{"version":1,"version":1}'
        (self.root / "duplicate.json").write_bytes(raw)
        bad_context = dict(
            f.context, policy={"path": "duplicate.json", "sha256": hashlib.sha256(raw).hexdigest()}
        )
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            prepare(self.root, bad_context, f.manifest["requests"][0]["request_id"], generation, "other")

    def test_verifier_refuses_relocated_sidecar_inside_original_generation(self):
        f = self.fixture
        generation = f.generation()
        ref = f.prepare(generation)
        value = f.verify(generation, ref)
        relocated = self.root / "raw/relocated"
        relocated.mkdir()
        (relocated / "executable-body.py").write_bytes(
            (self.root / "derived/executable-body.py").read_bytes()
        )
        value["body"]["path"] = "raw/relocated/executable-body.py"
        ref = record(self.root, "raw/relocated/response-admission.json", value)
        with self.assertRaisesRegex(ValueError, "outside original"):
            f.verify(generation, ref)

    def test_original_evidence_configuration_and_attempt_hash_cannot_be_replaced(self):
        f = self.fixture
        generation = f.generation(raw=b"raw inert fixture")
        for name in (
            "config/research.json",
            "config/models.json",
            "records/compute/fixture.json",
            "raw/attempt.json",
            "raw/receipt.json",
        ):
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(b"{}")
            with self.subTest(name=name), self.assertRaises((ValueError, KeyError)):
                f.prepare(generation)
            self.assertFalse((self.root / "derived").exists())
            path.write_bytes(original)
        policy = deepcopy(f.policy)
        policy["scope"] = "condition_A_only"
        f.context["policy"] = record(self.root, f.context["policy"]["path"], policy)
        with self.assertRaisesRegex(ValueError, "run-global"):
            f.prepare(generation)

    def test_rejections_have_no_body_or_execution_input(self):
        f = self.fixture
        generation = f.generation(raw=b"```other\ninert\n```\n")
        ref = f.prepare(generation)
        value = f.verify(generation, ref)
        self.assertIsNone(value["body"])
        self.assertIsNone(execution_input(value, ref))
        self.assertFalse((self.root / "derived/executable-body.py").exists())
        value["start"] = 0
        ref = record(self.root, ref["path"], value)
        with self.assertRaisesRegex(ValueError, "differs"):
            f.verify(generation, ref)

    def test_secondary_reuse_requires_original_primary_opt_in_and_exact_mapping(self):
        primary, args = panel_fixture()
        primary_fixture = EnvelopeFixture(self.root, primary)
        secondary = make_secondary_manifest(**args)
        f = EnvelopeFixture(self.root, secondary, gate="config/freeze/secondary", activate=False)
        generation = primary_fixture.generation()
        ref = f.prepare(generation, source_context=primary_fixture.context)
        value = f.verify(generation, ref, source_context=primary_fixture.context)
        self.assertNotEqual(value["request_id"], value["raw_generation_request_id"])
        with self.assertRaisesRegex(ValueError, "primary prospective"):
            f.verify(generation, ref)
        bad = deepcopy(primary_fixture.context)
        bad["policy"]["sha256"] = digest("other policy")
        with self.assertRaises(ValueError):
            f.verify(generation, ref, source_context=bad)
