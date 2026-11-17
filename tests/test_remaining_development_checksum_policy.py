"""The fixed fifteen-record and registry/plan bindings reject relocated or altered data."""

import ast
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import quality
from scripts.curation import development_materials_batch02 as batch
from scripts.curation import validate_development_materials_batch02 as driver

ROOT = Path(__file__).resolve().parents[1]


class RemainingChecksumPolicyTests(unittest.TestCase):
    def test_build_runtime_and_binding_findings_require_exact_finite_artifacts(self):
        ordinary = batch.read
        for artifact in (
            "build-plan.json",
            "build-image.json",
            "image.json",
            "runtime-host-binding.json",
            "execution-plan.json",
        ):
            name = f"{driver.RECORDS}/{artifact}"
            raw = ordinary(name)
            line, identity = next(
                (i, match[2])
                for i, text in enumerate(raw.decode().splitlines(), 1)
                if (match := quality.re.fullmatch(r' *"([^"\n]+)": "([a-f0-9]{64})",?', text))
            )
            finding = dict(
                type="Hex High Entropy String",
                line_number=line,
                hashed_secret=hashlib.sha1(identity.encode()).hexdigest(),
            )
            with patch.object(ast, "parse", side_effect=AssertionError("stored source stays inert")):
                self.assertTrue(quality.verified_remaining_development_finding(name, finding))
            for changed in (
                {"line_number": True},
                {"line_number": line + 1},
                {"type": "AWS Access Key"},
                {"hashed_secret": hashlib.sha1(b"unknown").hexdigest()},
            ):
                self.assertFalse(quality.verified_remaining_development_finding(name, {**finding, **changed}))
            self.assertFalse(quality.verified_remaining_development_finding(f"foreign/{artifact}", finding))
            with patch.object(
                batch,
                "read",
                side_effect=lambda selected, name=name, raw=raw: (
                    raw + b" " if selected == name else ordinary(selected)
                ),
            ):
                self.assertFalse(quality.verified_remaining_development_finding(name, finding))

    def test_official_provenance_is_bound_to_all_fifteen_records_and_copies(self):
        names = [f"{batch.RECORDS}/mbpp-{task.split('/')[1]}-development.json" for task in batch.TASKS]
        copies = [f"{batch.RECORDS}/image-materials/" + Path(name).name for name in names]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in [f"{batch.RECORDS}/materials.json", *names, *copies]:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((ROOT / name).read_bytes())
            name = names[0]
            line = next(
                i
                for i, text in enumerate((root / name).read_text().splitlines(), 1)
                if '"asset_sha256"' in text
            )
            finding = dict(
                type="Hex High Entropy String",
                hashed_secret=hashlib.sha1(quality.MBPP_ASSET_SHA256.encode()).hexdigest(),
                line_number=line,
            )
            with patch.object(ast, "parse", side_effect=AssertionError("stored source stays inert")):
                self.assertTrue(quality.verified_dataset_finding(name, finding, root))
            for changed in (
                {"line_number": line + 1},
                {"line_number": True},
                {"type": "AWS Access Key"},
                {"hashed_secret": hashlib.sha1(b"unknown").hexdigest()},
            ):
                self.assertFalse(quality.verified_dataset_finding(name, dict(finding, **changed), root))
            self.assertFalse(
                quality.verified_dataset_finding("foreign/mbpp-567-development.json", finding, root)
            )
            for target_name in (names[-1], copies[-1], f"{batch.RECORDS}/materials.json"):
                target = root / target_name
                raw = target.read_bytes()
                target.write_bytes(raw + b" ")
                self.assertFalse(quality.verified_dataset_finding(name, finding, root))
                target.write_bytes(raw)
            target = root / names[-1]
            saved = root / "saved.json"
            saved.write_bytes(target.read_bytes())
            target.unlink()
            target.symlink_to(saved)
            self.assertFalse(quality.verified_dataset_finding(name, finding, root))

    def test_registry_field_fingerprint_and_exact_reconstruction_are_required(self):
        name = f"{batch.RECORDS}/implementation-registry.json"
        raw = batch.read(name)
        line, identity = next(
            (i, json.loads("{" + text.strip().removesuffix(",") + "}")["implementation_sha256"])
            for i, text in enumerate(raw.decode().splitlines(), 1)
            if '"implementation_sha256"' in text
        )
        finding = dict(
            type="Hex High Entropy String",
            line_number=line,
            hashed_secret=hashlib.sha1(identity.encode()).hexdigest(),
        )
        with patch.object(ast, "parse", side_effect=AssertionError("stored source stays inert")):
            self.assertTrue(quality.verified_remaining_development_finding(name, finding))
        for changed in (
            {"line_number": line + 1},
            {"type": "AWS Access Key"},
            {"hashed_secret": hashlib.sha1(b"other fingerprint").hexdigest()},
        ):
            self.assertFalse(quality.verified_remaining_development_finding(name, dict(finding, **changed)))
        self.assertFalse(
            quality.verified_remaining_development_finding("foreign/implementation-registry.json", finding)
        )
        ordinary = batch.read
        for modified_bytes in (
            raw + b" ",
            raw.replace(b'"version": 1', b'"version": 2', 1),
            b'{"version":1,"version":1}\n',
        ):
            with patch.object(
                batch,
                "read",
                side_effect=lambda path, modified_bytes=modified_bytes: (
                    modified_bytes if path == name else ordinary(path)
                ),
            ):
                self.assertFalse(quality.verified_remaining_development_finding(name, finding))
