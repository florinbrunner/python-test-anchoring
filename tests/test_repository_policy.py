import ast
import hashlib
import io
import itertools
import json
import runpy
import stat
import subprocess
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any, ClassVar
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from scripts.quality import (
    CURATION_TYPE_FIXTURES,
    ENVELOPE_RECORDS,
    HISTORICAL_SANDBOX_SOURCES,
    MBPP226_SOURCE,
    MBPP247_SOURCE,
    MBPP_ASSET_SHA256,
    MBPP_ASSET_URL,
    MBPP_ASSET_VERSION,
    historical_sandbox_digests,
    quality_paths,
    sandbox_fixture_digests,
    target_lock_pins,
    verified_envelope_package_finding,
    verified_source_input_finding,
)
from scripts.quality import main as quality_main
from scripts.repository_policy import check_branch, owner_for


class Mbpp429ScannerTests(unittest.TestCase):
    def test_exact_projection_and_scanner_fingerprints(self):
        from scripts.quality import (
            MBPP429_DRIVER,
            MBPP429_PREFLIGHT,
            MBPP429_REGISTRY,
            mbpp429_reference_findings,
            verified_mbpp429_reference_finding,
        )

        expected = mbpp429_reference_findings()
        self.assertEqual(
            {name: len(fingerprints) for name, fingerprints in expected.items()},
            {MBPP429_PREFLIGHT: 45, MBPP429_REGISTRY: 26, MBPP429_DRIVER: 1},
        )
        for name, fingerprints in expected.items():
            for line, fingerprint in fingerprints.items():
                entry = dict(
                    filename=name,
                    line_number=line,
                    type="Hex High Entropy String",
                    hashed_secret=fingerprint,
                )
                self.assertTrue(verified_mbpp429_reference_finding(name, entry, expected))
                for changes in (
                    {"filename": "unapproved-copy.json"},
                    {"line_number": 1},
                    {"line_number": True},
                    {"type": "Base64 High Entropy String"},
                    {"hashed_secret": hashlib.sha1(b"unknown").hexdigest()},
                ):
                    self.assertFalse(
                        verified_mbpp429_reference_finding(name, dict(entry, **changes), expected)
                    )
                self.assertFalse(verified_mbpp429_reference_finding("unapproved-copy.json", entry, expected))

    def test_changed_moved_and_extra_identifiers_fail_closed(self):
        from scripts.curation import reference_batch02_baseline as baseline
        from scripts.quality import (
            MBPP429_DRIVER,
            MBPP429_PREFLIGHT,
            MBPP429_REGISTRY,
            MBPP429_T036_SPLIT,
            ROOT,
            mbpp429_reference_findings,
        )
        from src.test_anchoring.execution.restricted_image import HOST_INPUTS, SOURCE_MAP

        master = json.loads((ROOT / baseline.RECORDS / "plan.json").read_bytes())
        names = (
            set(HOST_INPUTS)
            | set(SOURCE_MAP)
            | {
                f"{baseline.RECORDS}/plan.json",
                f"{baseline.RECORDS}/proposed-registry.json",
                MBPP429_T036_SPLIT,
                MBPP429_DRIVER,
                MBPP429_PREFLIGHT,
                MBPP429_REGISTRY,
                *(row[key] for row in master["schedule"][:13] for key in ("suite_path", "reference_path")),
            }
        )
        source_commit = json.loads((ROOT / MBPP429_PREFLIGHT).read_bytes())["source_commit"].encode()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in names:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((ROOT / name).read_bytes())
            expected = mbpp429_reference_findings(ROOT)
            self.assertEqual(mbpp429_reference_findings(root), expected)
            for name, original, replacement in (
                (MBPP429_PREFLIGHT, b'"source_commit"', b'"unapproved_label"'),
                (MBPP429_PREFLIGHT, source_commit, b"f" * 40),
                (MBPP429_REGISTRY, b'"implementation_sha256"', b'"unapproved_label"'),
                (MBPP429_DRIVER, b"SOURCE_COMMIT = ", b"UNREVIEWED_COMMIT = "),
            ):
                target = root / name
                raw = target.read_bytes()
                target.write_bytes(raw.replace(original, replacement, 1))
                self.assertEqual(mbpp429_reference_findings(root), {}, name)
                target.write_bytes(raw)
            driver = root / MBPP429_DRIVER
            raw = driver.read_bytes()
            for altered in (b"\n" + raw, raw + b'\nextra = "' + source_commit + b'"\n'):
                driver.write_bytes(altered)
                self.assertEqual(mbpp429_reference_findings(root), {})
            driver.write_bytes(raw)
            suite = root / master["schedule"][0]["suite_path"]
            suite.write_bytes(suite.read_bytes() + b" ")
            self.assertEqual(mbpp429_reference_findings(root), {})


class EnvelopePackageScannerTests(unittest.TestCase):
    def test_exact_fields_and_fail_closed_record_bindings(self):
        import re

        repository = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ENVELOPE_RECORDS:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                raw = (repository / name).read_bytes()
                target.write_bytes(raw)
                entries = []
                for number, line in enumerate(raw.decode().splitlines(), 1):
                    match = re.fullmatch(r' *"[^"\n]+": "([a-f0-9]{40}|[a-f0-9]{64})",?', line)
                    if match:
                        entry = {
                            "type": "Hex High Entropy String",
                            "line_number": number,
                            "hashed_secret": hashlib.sha1(match[1].encode()).hexdigest(),
                        }
                        self.assertTrue(verified_envelope_package_finding(name, entry, root), (name, number))
                        entries.append(entry)
                self.assertTrue(entries)
                entry = entries[0]
                for changes in (
                    {"type": "Base64 High Entropy String"},
                    {"line_number": 1},
                    {"line_number": True},
                    {"hashed_secret": hashlib.sha1(b"wrong").hexdigest()},
                ):
                    self.assertFalse(verified_envelope_package_finding(name, dict(entry, **changes), root))
                self.assertFalse(verified_envelope_package_finding("elsewhere/package.json", entry, root))
                for changed in (
                    raw + b"\n",
                    raw.replace(b'"version": 1', b'"version": 2'),
                    raw[:-2] + b', "extra_sha256": "' + b"a" * 64 + b'"}\n',
                    raw[:-2] + b', "version": 1}\n',
                ):
                    target.write_bytes(changed)
                    self.assertFalse(verified_envelope_package_finding(name, entry, root))
                target.write_bytes(raw)
                saved = root / "ordinary.json"
                saved.write_bytes(raw)
                target.unlink()
                target.symlink_to(saved)
                self.assertFalse(verified_envelope_package_finding(name, entry, root))
                target.unlink()
                target.write_bytes(raw)
                parent = target.parent
                moved = root / "moved"
                parent.rename(moved)
                parent.symlink_to(moved, target_is_directory=True)
                self.assertFalse(verified_envelope_package_finding(name, entry, root))
                parent.unlink()
                moved.rename(parent)


class QualityInventoryTests(unittest.TestCase):
    def test_curation_output_checksums_require_exact_receipt_field_and_recomputed_bytes(self):
        output = "inert output with Latin-1 bytes: \u00e9\u00ff\n"
        digest = hashlib.sha256(output.encode("latin-1")).hexdigest()
        record = {
            "raw_output": output,
            "raw_output_encoding": "latin-1",
            "output_sha256": digest,
        }
        cases = (
            "first-request",
            "last-request",
            "probe",
            "unlisted-request",
            "negative-request",
            "unpadded-request",
            "other-attempt",
            "wrong-detector",
            "wrong-fingerprint",
            "wrong-line",
            "bool-line",
            "changed-output",
            "declared-hash",
            "wrong-encoding",
            "non-latin-output",
            "non-string-output",
            "extra-occurrence",
            "misplaced-field",
            "duplicate-output-key",
            "duplicate-hash-key",
            "duplicate-nested-key",
            "compact-json",
            "nonfinite-value",
            "symlink",
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "records").mkdir()
            (root / "config").mkdir()
            (root / "records/source-hashes.json").write_text("{}")
            (root / "config/models.json").write_text('{"approved_models": {}}')
            for batch, case in itertools.product(range(3), cases):
                data: dict[str, Any] = dict(record)
                stem = {
                    "last-request": "request-23" if batch == 2 else "request-48",
                    "probe": "probe",
                    "unlisted-request": "request-24" if batch == 2 else "request-49",
                    "negative-request": "request-12" if batch == 1 else "request--1",
                    "unpadded-request": "request-0",
                }.get(case, "request-13" if batch == 1 else "request-00")
                attempt = "attempt-02" if case == "other-attempt" else "attempt-01"
                directory_name = (
                    "development-reference-validation",
                    "development-reference-batch-02-validation",
                    "development-reference-batch-03-validation",
                )[batch]
                name = f"records/curation/{directory_name}/{attempt}/{stem}.json"
                finding_digest = digest
                if case == "changed-output":
                    data["raw_output"] += "changed"
                elif case == "declared-hash":
                    finding_digest = hashlib.sha256(b"unverified declared hash").hexdigest()
                    data["output_sha256"] = finding_digest
                elif case == "wrong-encoding":
                    data["raw_output_encoding"] = "utf-8"
                elif case == "non-latin-output":
                    data["raw_output"] += "\u20ac"
                elif case == "non-string-output":
                    data["raw_output"] = [output]
                elif case == "extra-occurrence":
                    data["other"] = digest
                elif case == "misplaced-field":
                    data["nested"] = {"output_sha256": data.pop("output_sha256")}
                elif case == "duplicate-nested-key":
                    data["nested"] = {"other": 1}
                elif case == "nonfinite-value":
                    data["other"] = float("nan")
                text = json.dumps(data, indent=None if case == "compact-json" else 2) + "\n"
                if case == "duplicate-output-key":
                    text = text.replace("{\n", '{\n  "raw_output": "earlier hidden bytes",\n', 1)
                elif case == "duplicate-hash-key":
                    text = text.replace("{\n", '{\n  "output_sha256": "earlier hidden hash",\n', 1)
                elif case == "duplicate-nested-key":
                    text = text.replace('    "other": 1', '    "other": 0,\n    "other": 1')
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.exists() or path.is_symlink():
                    path.unlink()
                if case == "symlink":
                    target = root / "linked-receipt.json"
                    target.write_text(text)
                    path.symlink_to(target)
                else:
                    path.write_text(text)
                line = next(i for i, value in enumerate(text.splitlines(), 1) if '"output_sha256"' in value)
                if case == "wrong-fingerprint":
                    finding_digest = hashlib.sha256(b"unrelated secret").hexdigest()
                finding = {
                    "type": "Other Secret Type" if case == "wrong-detector" else "Hex High Entropy String",
                    "hashed_secret": hashlib.sha1(finding_digest.encode()).hexdigest(),
                    "line_number": True if case == "bool-line" else line + (case == "wrong-line"),
                }
                result = json.dumps({"results": {name: [finding]}}).encode()
                with (
                    self.subTest(batch=batch, case=case),
                    patch("scripts.quality.ROOT", root),
                    patch("scripts.quality.quality_paths", return_value=[name]),
                    patch("scripts.quality.run"),
                    patch("scripts.quality.subprocess.check_output", return_value=result),
                    patch("sys.argv", ["quality.py", "check"]),
                    patch("sys.stderr", new_callable=io.StringIO),
                ):
                    if case in {"first-request", "last-request", "probe"}:
                        quality_main()
                    else:
                        with self.assertRaises(SystemExit) as failure:
                            quality_main()
                        self.assertEqual(failure.exception.code, 1)

    def test_curation_archive_scanner_values_are_recomputed_from_finite_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            name = sorted(CURATION_TYPE_FIXTURES)[0]
            path = root / name
            path.parent.mkdir(parents=True)
            path.write_bytes(b"inert reviewed-source fixture")
            unknown = path.parent / "unreviewed.py.txt"
            unknown.write_bytes(b"unreviewed")
            self.assertEqual(
                sandbox_fixture_digests([name, str(unknown.relative_to(root))], root),
                {hashlib.sha256(path.read_bytes()).hexdigest()},
            )
            path.write_bytes(b"changed bytes must change the recomputed scanner value")
            self.assertEqual(
                sandbox_fixture_digests([name], root), {hashlib.sha256(path.read_bytes()).hexdigest()}
            )

    def test_historical_source_digests_require_exact_reviewed_archive(self):
        root = Path(__file__).resolve().parents[1]
        raw = (root / HISTORICAL_SANDBOX_SOURCES).read_bytes()
        sources = json.loads(raw)["sources"]
        expected = {hashlib.sha256(source.encode()).hexdigest() for source in sources.values()}
        self.assertEqual(historical_sandbox_digests(root), expected)
        with tempfile.TemporaryDirectory() as temporary:
            alternate = Path(temporary)
            destination = alternate / HISTORICAL_SANDBOX_SOURCES
            destination.parent.mkdir(parents=True)
            destination.write_bytes(raw)
            self.assertEqual(historical_sandbox_digests(alternate), expected)
            changed = json.loads(raw)
            changed["sources"][next(iter(sources))] = "arbitrary unverified input"
            destination.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "independently verified"):
                historical_sandbox_digests(alternate)
            destination.unlink()
            destination.symlink_to(root / HISTORICAL_SANDBOX_SOURCES)
            with self.assertRaisesRegex(ValueError, "regular file"):
                historical_sandbox_digests(alternate)

    def test_new_source_is_checked_before_staging_without_ignored_or_deleted_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / ".gitignore").write_text("ignored/\n")
            for name in ("tracked.py", "deleted.py"):
                (root / name).write_text("value = 1\n")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            (root / "deleted.py").unlink()
            new = ["new.py", "new.md", "new.yaml", "new.yml", "-option.py", "line\nbreak.py"]
            for name in new:
                (root / name).write_text("value = 1\n")
            (root / "ignored").mkdir()
            (root / "ignored" / "cache.py").write_text("ignored\n")
            self.assertEqual(quality_paths(root), sorted([".gitignore", "tracked.py", *new]))
            subprocess.run(["git", "add", "new.py"], cwd=root, check=True)
            self.assertEqual(quality_paths(root), sorted([".gitignore", "tracked.py", *new]))

    def test_new_symlink_cannot_make_checks_read_or_format_an_external_file(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "repo"
            root.mkdir()
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            outside = base / "outside.py"
            outside.write_text("value = 1\n")
            (root / "link.py").symlink_to(outside)
            with self.assertRaisesRegex(ValueError, "in-checkout regular file"):
                quality_paths(root)

    def test_only_direct_fixture_bytes_exempt_exact_hex_findings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            fixture_files = {
                "config/sandbox/retained.py.txt": b"exact inert input\r\n",
                "config/sandbox/nested/retained.py.txt": b"nested input\n",
                "config/sandbox/arbitrary.txt": b"other input\n",
                "records/curation/development-reference-validation/sources/mbpp-999-upstream.json": b"unlisted source\n",
            }
            build_files = {
                "config/sandbox/implementation-registry.json": b'{"implementations": []}\n',
                "src/test_anchoring/execution/implementation_registry.py": b"registry = {}\n",
                "src/test_anchoring/execution/request_backend.py": b"backend = None\n",
                "scripts/curation/prepare_development_references.py": b"bounded source 0\n",
                "scripts/curation/validate_development_references.py": b"execution input 0\n",
                "scripts/curation/build_supplement.py": b"execution input 1\n",
                "records/curation/development-reference-validation/registry-before.json": b"execution input 2\n",
                "records/curation/development-reference-validation/build-supplement-before.py.txt": b"execution input 3\n",
                "records/curation/development-reference-validation/proposed-registry.json": b"bounded source 1\n",
                "records/curation/development-reference-validation/sources/mbpp-555-reference-review.json": b"bounded source 2\n",
                "records/curation/development-reference-validation/sources/mbpp-555-upstream.json": b"bounded source 3\n",
                "records/curation/development-reference-validation/sources/mbpp-77-reference-review.json": b"bounded source 4\n",
                "records/curation/development-reference-validation/sources/mbpp-77-upstream.json": b"bounded source 5\n",
                "records/curation/development-reference-validation/sources/mbpp-100-reference-review.json": b"bounded source 6\n",
                "records/curation/development-reference-validation/sources/mbpp-100-upstream.json": b"bounded source 7\n",
                "records/curation/development-reference-validation/sources/mbpp-567-reference-review.json": b"bounded source 8\n",
                "records/curation/development-reference-validation/sources/mbpp-567-upstream.json": b"bounded source 9\n",
            }
            for name, raw in (fixture_files | build_files).items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            manifest_digest = hashlib.sha256(b"unverified manifest value").hexdigest()
            (root / "config/sandbox/manifest.json").write_text(json.dumps({"sha256": manifest_digest}))
            (root / "records").mkdir(exist_ok=True)
            (root / "records/source-hashes.json").write_text("{}")
            (root / "config/models.json").write_text('{"approved_models": {}}')
            paths = quality_paths(root)
            direct = hashlib.sha256(fixture_files["config/sandbox/retained.py.txt"]).hexdigest()
            self.assertEqual(sandbox_fixture_digests(paths, root), {direct})
            rejected = [
                hashlib.sha256(raw).hexdigest()
                for name, raw in fixture_files.items()
                if name != "config/sandbox/retained.py.txt"
            ] + [manifest_digest, hashlib.sha256(b"unknown secret candidate").hexdigest()]
            cases = [("Hex High Entropy String", direct, False)]
            cases += [
                ("Hex High Entropy String", hashlib.sha256(raw).hexdigest(), False)
                for raw in build_files.values()
            ]
            cases += [("Hex High Entropy String", value, True) for value in rejected]
            cases.append(("Other Secret Type", direct, True))
            for detector, value, must_fail in cases:
                finding = {
                    "type": detector,
                    "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
                    "line_number": 1,
                }
                result = json.dumps({"results": {"config/sandbox/retained.py.txt": [finding]}}).encode()
                with (
                    self.subTest(detector=detector, must_fail=must_fail),
                    patch("scripts.quality.ROOT", root),
                    patch("scripts.quality.quality_paths", return_value=paths),
                    patch("scripts.quality.run"),
                    patch("scripts.quality.subprocess.check_output", return_value=result) as scan,
                    patch("sys.argv", ["quality.py", "check"]),
                    patch("sys.stderr", new_callable=io.StringIO),
                ):
                    if must_fail:
                        with self.assertRaises(SystemExit) as failure:
                            quality_main()
                        self.assertEqual(failure.exception.code, 1)
                    else:
                        quality_main()
                    self.assertTrue(all(f"./{name}" in scan.call_args.args[0] for name in paths))

    def test_public_dataset_digest_is_bound_to_exact_provenance_and_finding(self):
        record = {
            "evaluator": {
                "provenance": {
                    "source_url": MBPP_ASSET_URL,
                    "version": MBPP_ASSET_VERSION,
                    "asset_sha256": MBPP_ASSET_SHA256,
                }
            }
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "records/curation").mkdir(parents=True)
            (root / "config").mkdir()
            (root / "records/source-hashes.json").write_text("{}")
            (root / "config/models.json").write_text('{"approved_models": {}}')
            cases = [
                "verified",
                "different-path",
                "different-detector",
                "different-digest",
                "different-url",
                "different-version",
                "different-field",
                "different-line",
                "duplicate-value",
                "compact-ambiguous-line",
            ]
            for case in cases:
                data: dict[str, Any] = deepcopy(record)
                provenance = data["evaluator"]["provenance"]
                name = "records/curation/mbpp-4-development.json"
                digest = MBPP_ASSET_SHA256
                detector = "Hex High Entropy String"
                if case == "different-path":
                    name = "records/curation/another-development.json"
                elif case == "different-detector":
                    detector = "Other Secret Type"
                elif case == "different-digest":
                    digest = hashlib.sha256(b"unverified declared dataset hash").hexdigest()
                    provenance["asset_sha256"] = digest
                elif case == "different-url":
                    provenance["source_url"] = "https://example.com/unverified"
                elif case == "different-version":
                    provenance["version"] = "unverified version"
                elif case == "different-field":
                    data["asset_sha256"] = provenance.pop("asset_sha256")
                elif case == "duplicate-value":
                    data["unrelated_field"] = digest
                text = json.dumps(data, indent=None if case == "compact-ambiguous-line" else 2)
                (root / name).write_text(text)
                line = next(i for i, value in enumerate(text.splitlines(), 1) if digest in value)
                finding = {
                    "type": detector,
                    "hashed_secret": hashlib.sha1(digest.encode()).hexdigest(),
                    "line_number": line + (case == "different-line"),
                }
                result = json.dumps({"results": {name: [finding]}}).encode()
                with (
                    self.subTest(case=case),
                    patch("scripts.quality.ROOT", root),
                    patch("scripts.quality.quality_paths", return_value=[name]),
                    patch("scripts.quality.run"),
                    patch("scripts.quality.subprocess.check_output", return_value=result),
                    patch("sys.argv", ["quality.py", "check"]),
                    patch("sys.stderr", new_callable=io.StringIO),
                ):
                    if case == "verified":
                        quality_main()
                    else:
                        with self.assertRaises(SystemExit) as failure:
                            quality_main()
                        self.assertEqual(failure.exception.code, 1)

    def test_public_aws_input_requires_verified_record_and_exact_substring_field(self):
        # Authored fixture only; the real source comparison is independent review evidence.
        token = "AKIA" + "Q" * 16
        value = "prefix " + token + " suffix"
        fingerprint = hashlib.sha1(token.encode()).hexdigest()
        record: dict[str, Any] = {
            "task_id": "Mbpp/247",
            "prompt": value,
            "entry_point": "inert_fixture",
            "canonical_solution": "inert source; never execute",
            "contract": "",
            "assertion": "",
            "base_input": [[value]],
            "atol": 0,
            "plus_input": [[value]] + [["inert"] for _ in range(51)] + [[value]],
        }
        identity = (
            "sha256:"
            + hashlib.sha256(
                (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()
            ).hexdigest()
        )
        original_lines = json.dumps(record, indent=2).splitlines()
        occurrence_lines = [i for i, line in enumerate(original_lines, 1) if json.dumps(value) in line]
        cases = (
            "verified",
            "production-pin",
            "wrong-path",
            "wrong-detector",
            "whole-input-hash",
            "wrong-fingerprint",
            "no-matching-substring",
            "wrong-line",
            "bool-line",
            "prompt-line",
            "base-input-line",
            "other-plus-input-line",
            "changed-record",
            "moved-input",
            "wrong-task",
            "wrong-url",
            "wrong-version",
            "wrong-asset",
            "duplicate-key",
            "compact-json",
            "source-symlink",
            "provenance-symlink",
            "source-parent-symlink",
            "provenance-parent-symlink",
        )
        # Unit tests and this boundary must work without development packages.
        with patch.dict("sys.modules", {"detect_secrets": None}):
            for case in cases:
                with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    data = deepcopy(record)
                    provenance = {
                        "source_url": MBPP_ASSET_URL,
                        "version": MBPP_ASSET_VERSION,
                        "asset_sha256": MBPP_ASSET_SHA256,
                    }
                    if case == "changed-record":
                        data["canonical_solution"] += " changed"
                    elif case == "moved-input":
                        data["plus_input"][52][0], data["plus_input"][51][0] = "inert", value
                    elif case == "wrong-task":
                        data["task_id"] = "Mbpp/226"
                    elif case in {"wrong-url", "wrong-version", "wrong-asset"}:
                        key = {
                            "wrong-url": "source_url",
                            "wrong-version": "version",
                            "wrong-asset": "asset_sha256",
                        }[case]
                        provenance[key] = "unverified"
                    name = MBPP247_SOURCE if case != "wrong-path" else "records/curation/copied.json"
                    path = root / name
                    path.parent.mkdir(parents=True)
                    provenance_path = root / "records/curation/mbpp-4-development.json"
                    provenance_path.write_text(
                        json.dumps({"evaluator": {"provenance": provenance}}, indent=2) + "\n"
                    )
                    text = json.dumps(data, indent=None if case == "compact-json" else 2) + "\n"
                    if case == "duplicate-key":
                        text = text.replace('  "task_id":', '  "task_id": "hidden",\n  "task_id":', 1)
                    path.write_text(text)
                    if case in {"source-symlink", "provenance-symlink"}:
                        linked = path if case == "source-symlink" else provenance_path
                        target = root / "linked.json"
                        linked.rename(target)
                        linked.symlink_to(target)
                    elif case in {"source-parent-symlink", "provenance-parent-symlink"}:
                        linked = path.parent if case == "source-parent-symlink" else provenance_path.parent
                        target = root / "linked-directory"
                        linked.rename(target)
                        linked.symlink_to(target, target_is_directory=True)
                    line = occurrence_lines[-1]
                    if case == "wrong-line":
                        line += 1
                    elif case in {"prompt-line", "base-input-line", "other-plus-input-line"}:
                        line = occurrence_lines[
                            {"prompt-line": 0, "base-input-line": 1, "other-plus-input-line": 2}[case]
                        ]
                    expected_fingerprint = (
                        hashlib.sha1(("AKIA" + "R" * 16).encode()).hexdigest()
                        if case == "no-matching-substring"
                        else fingerprint
                    )
                    entry = {
                        "type": "Base64 High Entropy String"
                        if case == "wrong-detector"
                        else "AWS Access Key",
                        "line_number": True if case == "bool-line" else line,
                        "hashed_secret": hashlib.sha1(value.encode()).hexdigest()
                        if case == "whole-input-hash"
                        else "unknown"
                        if case == "wrong-fingerprint"
                        else expected_fingerprint,
                    }
                    if case == "production-pin":
                        self.assertFalse(verified_source_input_finding(name, entry, root))
                        continue
                    with (
                        patch("scripts.quality.MBPP247_IDENTITY", identity),
                        patch("scripts.quality.MBPP247_INPUT_FINGERPRINT", expected_fingerprint),
                    ):
                        self.assertEqual(verified_source_input_finding(name, entry, root), case == "verified")

    def test_public_source_inputs_require_verified_identity_provenance_and_exact_fields(self):
        value = "".join(chr(code) for code in range(97, 123))
        record: dict[str, Any] = {
            "task_id": "Mbpp/226",
            "prompt": value,
            "entry_point": "inert_fixture",
            "canonical_solution": "inert source; never execute",
            "contract": "",
            "assertion": "",
            "base_input": [[value]],
            "atol": 0,
            "plus_input": [[value], ['escaped "string"\n']],
        }
        identity = (
            "sha256:"
            + hashlib.sha256(
                (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()
            ).hexdigest()
        )
        provenance_record = {
            "evaluator": {
                "provenance": {
                    "source_url": MBPP_ASSET_URL,
                    "version": MBPP_ASSET_VERSION,
                    "asset_sha256": MBPP_ASSET_SHA256,
                }
            }
        }
        cases = (
            "verified",
            "escaped-string",
            "production-pin",
            "wrong-path",
            "wrong-detector",
            "wrong-fingerprint",
            "wrong-line",
            "bool-line",
            "prompt-line",
            "base-input-line",
            "mutated-input",
            "mutated-source",
            "extra-field",
            "extra-occurrence",
            "moved-field",
            "duplicate-source-key",
            "duplicate-provenance-key",
            "compact-json",
            "missing-newline",
            "invalid-json",
            "nonfinite-value",
            "wrong-task",
            "wrong-shape",
            "unknown-identity",
            "wrong-url",
            "wrong-version",
            "wrong-asset",
            "missing-source",
            "missing-provenance",
            "large-source",
            "large-provenance",
            "source-directory",
            "source-symlink",
            "provenance-symlink",
            "source-parent-symlink",
            "provenance-parent-symlink",
            "outside-parent",
        )
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / "checkout"
                data: dict[str, Any] = deepcopy(record)
                provenance_data = deepcopy(provenance_record)
                provenance = provenance_data["evaluator"]["provenance"]
                name = "records/curation/moved.json" if case == "wrong-path" else MBPP226_SOURCE
                path = root / name
                provenance_path = root / "records/curation/mbpp-4-development.json"
                path.parent.mkdir(parents=True)
                if case == "mutated-input":
                    data["plus_input"][0][0] += "changed"
                elif case == "mutated-source":
                    data["canonical_solution"] += "changed"
                elif case == "extra-field":
                    data["extra"] = 1
                elif case == "extra-occurrence":
                    data["plus_input"].append([value])
                elif case == "moved-field":
                    data["other_input"] = data.pop("plus_input")
                elif case == "nonfinite-value":
                    data["atol"] = float("nan")
                elif case == "wrong-task":
                    data["task_id"] = "Mbpp/227"
                elif case == "wrong-shape":
                    data["plus_input"][0] = value
                elif case == "wrong-url":
                    provenance["source_url"] = "https://example.invalid/asset"
                elif case == "wrong-version":
                    provenance["version"] = "unverified"
                elif case == "wrong-asset":
                    provenance["asset_sha256"] = "unverified"
                text = json.dumps(data, indent=None if case == "compact-json" else 2) + "\n"
                provenance_text = json.dumps(provenance_data, indent=2) + "\n"
                if case == "duplicate-source-key":
                    text = text.replace("{\n", ' {\n  "task_id": "hidden",\n', 1)
                elif case == "duplicate-provenance-key":
                    provenance_text = provenance_text.replace(
                        '      "version":', '      "version": "hidden",\n      "version":', 1
                    )
                elif case == "missing-newline":
                    text = text.rstrip("\n")
                elif case == "invalid-json":
                    text = "{"
                elif case == "large-source":
                    text += " " * 1_000_001
                elif case == "large-provenance":
                    provenance_text += " " * 1_000_001
                path.write_text(text)
                provenance_path.write_text(provenance_text)
                original_lines = (json.dumps(record, indent=2) + "\n").splitlines()
                value_lines = [i for i, line in enumerate(original_lines, 1) if json.dumps(value) in line]
                line = value_lines[-1]
                finding_value = value
                if case == "escaped-string":
                    finding_value = record["plus_input"][1][0]
                    line = next(
                        i for i, line in enumerate(original_lines, 1) if json.dumps(finding_value) in line
                    )
                elif case == "wrong-line":
                    line += 1
                elif case == "prompt-line":
                    line = value_lines[0]
                elif case == "base-input-line":
                    line = value_lines[1]
                elif case == "wrong-fingerprint":
                    finding_value = "unknown string"
                entry = {
                    "type": "Other Detector" if case == "wrong-detector" else "Base64 High Entropy String",
                    "line_number": True if case == "bool-line" else line,
                    "hashed_secret": hashlib.sha1(finding_value.encode()).hexdigest(),
                }
                if case in {"missing-source", "source-directory", "source-symlink"}:
                    path.unlink()
                    if case == "source-directory":
                        path.mkdir()
                    elif case == "source-symlink":
                        target = root / "linked-source.json"
                        target.write_text(text)
                        path.symlink_to(target)
                elif case == "missing-provenance":
                    provenance_path.unlink()
                elif case == "provenance-symlink":
                    provenance_path.unlink()
                    target = root / "linked-provenance.json"
                    target.write_text(provenance_text)
                    provenance_path.symlink_to(target)
                elif case in {"source-parent-symlink", "provenance-parent-symlink"}:
                    linked = path.parent if case == "source-parent-symlink" else provenance_path.parent
                    target = root / "linked-directory"
                    linked.rename(target)
                    linked.symlink_to(target, target_is_directory=True)
                elif case == "outside-parent":
                    outside = Path(directory) / "outside"
                    path.parent.rename(outside)
                    path.parent.symlink_to(outside, target_is_directory=True)
                if case == "production-pin":
                    self.assertFalse(verified_source_input_finding(name, entry, root))
                    continue
                with patch(
                    "scripts.quality.MBPP226_IDENTITY",
                    identity if case != "unknown-identity" else "sha256:unknown",
                ):
                    self.assertEqual(
                        verified_source_input_finding(name, entry, root),
                        case in {"verified", "escaped-string"},
                    )
                    if case in {"verified", "wrong-fingerprint"}:
                        (root / "config").mkdir()
                        (root / "records/source-hashes.json").write_text("{}")
                        (root / "config/models.json").write_text('{"approved_models": {}}')
                        result = json.dumps({"results": {name: [entry]}}).encode()
                        with (
                            patch("scripts.quality.ROOT", root),
                            patch("scripts.quality.quality_paths", return_value=[name]),
                            patch("scripts.quality.run"),
                            patch("scripts.quality.subprocess.check_output", return_value=result),
                            patch("sys.argv", ["quality.py", "check"]),
                            patch("sys.stderr", new_callable=io.StringIO),
                        ):
                            if case == "verified":
                                quality_main()
                            else:
                                with self.assertRaises(SystemExit) as failure:
                                    quality_main()
                                self.assertEqual(failure.exception.code, 1)

    def test_review_digest_findings_require_recomputed_material_and_exact_review_lines(self):
        material = {
            "version": 1,
            "public": {"task_id": "Mbpp/4", "split": "development", "specification": "Retain répétitions."},
            "evaluator": {"reference": "inert source text", "witness": [5, 5]},
        }
        digest = hashlib.sha256(
            json.dumps(
                material, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
            ).encode()
        ).hexdigest()
        record = material | {
            "reviews": [
                {
                    "human": human,
                    "material_sha256": digest,
                    "specification": True,
                    "witness": True,
                    "evidence_url": "https://example.invalid/review",
                }
                for human in ["first", "second"]
            ]
        }
        cases = [
            "two-reviews",
            "wrong-path",
            "wrong-detector",
            "wrong-fingerprint",
            "wrong-line",
            "stale-public",
            "stale-evaluator",
            "unknown-digest",
            "extra-occurrence",
            "misplaced-field",
            "nested-review-key",
            "duplicate-root-key",
            "duplicate-review-key",
            "compact-json",
            "nonfinite-material",
            "wrong-task",
            "wrong-split",
            "bool-line",
            "bool-version",
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "records/curation").mkdir(parents=True)
            (root / "config").mkdir()
            (root / "records/source-hashes.json").write_text("{}")
            (root / "config/models.json").write_text('{"approved_models": {}}')
            for case in cases:
                data: dict[str, Any] = deepcopy(record)
                name = "records/curation/mbpp-4-development.json"
                detector = "Hex High Entropy String"
                finding_digest = digest
                if case == "wrong-path":
                    name = "records/curation/other.json"
                elif case == "wrong-detector":
                    detector = "Other Secret Type"
                elif case == "wrong-fingerprint":
                    finding_digest = hashlib.sha256(b"unrelated secret").hexdigest()
                elif case == "stale-public":
                    data["public"]["specification"] += " Changed."
                elif case == "stale-evaluator":
                    data["evaluator"]["witness"] = [5, 1]
                elif case == "unknown-digest":
                    finding_digest = hashlib.sha256(b"declared but not recomputed").hexdigest()
                    for review in data["reviews"]:
                        review["material_sha256"] = finding_digest
                elif case == "extra-occurrence":
                    data["reviews"][0]["evidence_url"] += "/" + digest
                elif case == "misplaced-field":
                    data["material_sha256"] = data["reviews"][0].pop("material_sha256")
                elif case == "nested-review-key":
                    data["reviews"][0] = {"nested": data["reviews"][0]}
                elif case == "nonfinite-material":
                    data["public"]["value"] = float("nan")
                elif case == "wrong-task":
                    data["public"]["task_id"] = "Mbpp/5"
                elif case == "wrong-split":
                    data["public"]["split"] = "evaluation"
                elif case == "bool-version":
                    data["version"] = True
                text = json.dumps(data, indent=None if case == "compact-json" else 2) + "\n"
                if case == "duplicate-root-key":
                    text = text.replace('  "version": 1,', '  "version": 0,\n  "version": 1,', 1)
                elif case == "duplicate-review-key":
                    field = f'      "material_sha256": "{digest}",'
                    text = text.replace(field, field + "\n" + field, 1)
                (root / name).write_text(text)
                lines = [i for i, line in enumerate(text.splitlines(), 1) if '"material_sha256"' in line]
                findings = [
                    {
                        "type": detector,
                        "hashed_secret": hashlib.sha1(finding_digest.encode()).hexdigest(),
                        "line_number": True if case == "bool-line" else line + (case == "wrong-line"),
                    }
                    for line in lines
                ]
                result = json.dumps({"results": {name: findings}}).encode()
                with (
                    self.subTest(case=case),
                    patch("scripts.quality.ROOT", root),
                    patch("scripts.quality.quality_paths", return_value=[name]),
                    patch("scripts.quality.run"),
                    patch("scripts.quality.subprocess.check_output", return_value=result),
                    patch("sys.argv", ["quality.py", "check"]),
                    patch("sys.stderr", new_callable=io.StringIO),
                ):
                    if case == "two-reviews":
                        quality_main()
                    else:
                        with self.assertRaises(SystemExit) as failure:
                            quality_main()
                        self.assertEqual(failure.exception.code, 1)


class OwnershipTests(unittest.TestCase):
    def test_uncovered_file_and_last_rule(self):
        rules = {
            "path_rules": [
                {"pattern": "src/**", "owner": "alice"},
                {"pattern": "src/data/**", "owner": "bob"},
            ]
        }
        self.assertIsNone(owner_for("unknown/file", rules))
        self.assertEqual(owner_for("src/data/tasks.py", rules), "bob")

    def test_worker_branch_binds_owner_task_epoch_and_session(self):
        pr: dict[str, Any] = {
            "user": {"login": "alice"},
            "head": {"ref": "work/alice/T001-e2-a1234567"},
            "title": "fix: preserve task ownership",
        }
        check_branch(pr, "T001", "a1234567-0000-0000-0000-000000000000", 2)
        for task, session, epoch in [
            ("T002", "a1234567", 2),
            ("T001", "b1234567", 2),
            ("T001", "a1234567", 3),
        ]:
            with self.assertRaises(AssertionError):
                check_branch(pr, task, session, epoch)
        pr["user"]["login"] = "bob"
        with self.assertRaises(AssertionError):
            check_branch(pr, "T001", "a1234567", 2)

    def test_admin_branch_and_squash_title(self):
        pr: dict[str, Any] = {
            "user": {"login": "alice"},
            "head": {"ref": "admin/alice/34-quality"},
            "title": "chore: maintain repository quality",
            "body": "Decision: #34\n",
        }
        check_branch(pr, "ADMIN", "a1234567")
        pr["body"] = "Decision: #35\n"
        with self.assertRaises(AssertionError):
            check_branch(pr, "ADMIN", "a1234567")
        pr["body"] = "Decision: #34\n"
        pr["title"] = "wip"
        with self.assertRaises(AssertionError):
            check_branch(pr, "ADMIN", "a1234567")


class TargetLockAuditTests(unittest.TestCase):
    def test_every_linux_dependency_remains_in_audit_without_host_markers(self):
        digest = "a" * 64
        lock = f"# resolved for Linux\nnvidia-cublas-cu13==13.1.0 \\\n    --hash=sha256:{digest}\ntorch==2.14.0 \\\n    --hash=sha256:{digest}\n"
        self.assertEqual(target_lock_pins(lock), {"nvidia-cublas-cu13": "13.1.0", "torch": "2.14.0"})

    def test_reject_marker_option_duplicate_missing_hash_and_unpinned(self):
        digest = "a" * 64
        good = f"package==1.0 \\\n    --hash=sha256:{digest}\n"
        for bad in [
            good.replace("package==1.0", 'package==1.0; sys_platform == "linux"'),
            "--index-url https://example.com\n" + good,
            good + good.replace("package", "PACKAGE"),
            "package==1.0\nother==2.0\n    --hash=sha256:" + digest,
            good.replace("==", ">="),
            "# empty\n",
            good.replace(digest, "a" * 63),
        ]:
            with self.subTest(lock=bad), self.assertRaises(ValueError):
                target_lock_pins(bad)

    def test_target_audit_checks_all_pins_and_rejects_markers_before_invocation(self):
        digest = "a" * 64
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            item = {
                "python": "3.11",
                "target": "linux-x86_64",
                "audit": "all-resolved-pins",
                "lock": "target.txt",
            }
            (root / "config/dependencies.json").write_text(json.dumps({"environments": [item]}))
            for marker in [False, True]:
                line = "linux-only==1.0" + ('; sys_platform == "linux"' if marker else "")
                (root / "target.txt").write_text(f"{line} \\\n    --hash=sha256:{digest}\n")
                with (
                    self.subTest(marker=marker),
                    patch("scripts.quality.ROOT", root),
                    patch("scripts.quality.quality_paths", return_value=[]),
                    patch("scripts.quality.run") as invoke,
                    patch("sys.argv", ["quality.py", "audit"]),
                    patch("sys.stdout", new_callable=io.StringIO),
                ):
                    if marker:
                        with self.assertRaisesRegex(ValueError, "marker-free"):
                            quality_main()
                        invoke.assert_not_called()
                    else:
                        quality_main()
                        command = invoke.call_args.args[0]
                        self.assertIn("--disable-pip", command)
                        self.assertIn("--require-hashes", command)
                        self.assertIn("--strict", command)
                        self.assertEqual(command[-2:], ["-r", "target.txt"])


class Batch02ScannerTests(unittest.TestCase):
    """Verified public values remain bound to exact artifacts and structured fields."""

    def test_subset_receipt_input_hashes_require_exact_master_material_and_outcome_fields(self):
        from scripts.curation import prepare_reference_batch02 as preparation
        from scripts.quality import (
            BATCH02_REQUEST_RECEIPTS,
            ROOT,
            batch02_expected_artifacts,
            verified_batch02_finding,
        )

        expected = batch02_expected_artifacts(ROOT)
        master = json.loads(expected[f"{preparation.RECORDS}/plan.json"])
        for name in BATCH02_REQUEST_RECEIPTS:
            record = json.loads((ROOT / name).read_bytes())
            for field in ("suite_sha256", "implementation_sha256"):
                value = record["outcome"][field]
                line = next(
                    i
                    for i, text in enumerate((ROOT / name).read_text().splitlines(), 1)
                    if text.startswith(f'    "{field}":')
                )
                finding = {
                    "type": "Hex High Entropy String",
                    "line_number": line,
                    "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
                }
                self.assertTrue(verified_batch02_finding(name, finding, ROOT, expected))
        name = next(iter(BATCH02_REQUEST_RECEIPTS))
        original = json.loads((ROOT / name).read_bytes())
        row = master["schedule"][13]
        cases = (
            "valid",
            "changed-suite",
            "changed-reference",
            "changed-hash",
            "wrong-line",
            "wrong-fingerprint",
            "wrong-detector",
            "misplaced-field",
            "duplicate-key",
            "compact-json",
            "outside-path",
            "deferred-request",
            "later-request",
            "other-attempt",
            "probe",
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for field in ("suite_sha256", "implementation_sha256"):
                for case in cases:
                    record = deepcopy(original)
                    value = record["outcome"][field]
                    target = name
                    for path_key in ("suite_path", "reference_path"):
                        path = root / row[path_key]
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(expected[row[path_key]])
                    if case in {"changed-suite", "changed-reference"}:
                        path_key = "suite_path" if case == "changed-suite" else "reference_path"
                        (root / row[path_key]).write_bytes(expected[row[path_key]] + b" ")
                    elif case == "changed-hash":
                        record["outcome"][field] = hashlib.sha256(b"unverified secret").hexdigest()
                        value = record["outcome"][field]
                    elif case == "misplaced-field":
                        record["other"] = {field: value}
                    elif case == "outside-path":
                        target = "unapproved.json"
                    elif case in {"deferred-request", "later-request", "probe"}:
                        target = name.replace(
                            "request-13",
                            {
                                "deferred-request": "request-12",
                                "later-request": "request-49",
                                "probe": "probe",
                            }[case],
                        )
                    elif case == "other-attempt":
                        target = name.replace("attempt-01", "attempt-02")
                    text = json.dumps(record, indent=None if case == "compact-json" else 2) + "\n"
                    if case == "duplicate-key":
                        text = text.replace('  "outcome": {', '  "outcome": {},\n  "outcome": {')
                    path = root / target
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text)
                    lines = [
                        i for i, line in enumerate(text.splitlines(), 1) if line.startswith(f'    "{field}":')
                    ]
                    line = lines[-1] if case == "misplaced-field" else lines[0] if lines else 1
                    finding = {
                        "type": "Other" if case == "wrong-detector" else "Hex High Entropy String",
                        "line_number": line + (case == "wrong-line"),
                        "hashed_secret": hashlib.sha1(
                            (value + ("extra" if case == "wrong-fingerprint" else "")).encode()
                        ).hexdigest(),
                    }
                    with self.subTest(field=field, case=case):
                        self.assertEqual(
                            verified_batch02_finding(target, finding, root, expected), case == "valid"
                        )
            invalid_records: list[Any] = [[], None, 3, "unrelated"]
            for invalid_record in invalid_records:
                (root / name).write_text(json.dumps(invalid_record, indent=2) + "\n")
                with self.subTest(invalid_record=invalid_record):
                    self.assertFalse(verified_batch02_finding(name, finding, root, expected))

    def test_historical_subset_registry_exempts_only_exact_verified_fields(self):
        from scripts.quality import (
            BATCH03_REGISTRY_BEFORE,
            ROOT,
            batch02_expected_artifacts,
            verified_batch02_finding,
        )

        name = "config/sandbox/implementation-registry.json"
        expected = batch02_expected_artifacts(ROOT)
        raw = expected[name]
        rows = raw.decode().splitlines()
        identity = json.loads(raw)["entries"][-3]["implementation_sha256"]
        line = next(index for index, value in enumerate(rows, 1) if identity in value)
        finding = {
            "type": "Hex High Entropy String",
            "line_number": line,
            "hashed_secret": hashlib.sha1(identity.encode()).hexdigest(),
        }
        self.assertEqual((ROOT / BATCH03_REGISTRY_BEFORE).read_bytes(), raw)
        self.assertFalse(verified_batch02_finding(name, finding, ROOT, expected))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / name
            path.parent.mkdir(parents=True)
            path.write_bytes(raw)
            self.assertTrue(verified_batch02_finding(name, finding, root, expected))
            path.write_bytes(raw.replace(b"find_Max_Num", b"unreviewed_interface"))
            self.assertFalse(verified_batch02_finding(name, finding, root, expected))
            path.write_bytes(raw + b" ")
            self.assertFalse(verified_batch02_finding(name, finding, root, expected))
            moved = root / "unapproved.json"
            moved.write_bytes(raw)
            self.assertFalse(verified_batch02_finding("unapproved.json", finding, root, expected))

    def test_retained_batch_findings_and_adversarial_placement(self):
        from scripts.curation import prepare_reference_batch02 as preparation
        from scripts.quality import ROOT, batch02_expected_artifacts, verified_batch02_finding

        expected = batch02_expected_artifacts(ROOT)
        admission_path = "src/test_anchoring/execution/curation_types.py"
        # The unit-test job has only the standard library. Retain actual detector
        # locations and derive their values from current artifact bytes; the
        # quality job still runs the real detector on every repository artifact.
        locations = json.loads((ROOT / "tests/curation/batch02-scanner-locations.json").read_text())
        self.assertEqual(locations["version"], 1)
        findings: dict[str, list[dict[str, Any]]] = {}
        for location in locations["findings"]:
            name, line = location["path"], location["line_number"]
            fragment = (ROOT / name).read_text().splitlines()[line - 1].strip().removesuffix(",")
            if name.endswith(".py.txt"):
                node = ast.parse(fragment).body[0]
                value = ast.literal_eval(
                    node.value if isinstance(node, ast.Assign) else node.test.comparators[0]
                )
            else:
                try:
                    value = json.loads(fragment)
                except json.JSONDecodeError:
                    fields = json.loads("{" + fragment + "}")
                    self.assertEqual(len(fields), 1)
                    value = next(iter(fields.values()))
            self.assertIs(type(value), str)
            findings.setdefault(name, []).append(
                {
                    "type": location["type"],
                    "line_number": line,
                    "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
                }
            )
        total = 0
        examples = []
        for name, entries in findings.items():
            for entry in entries:
                self.assertTrue(
                    verified_batch02_finding(name, entry, ROOT, expected), (name, entry["line_number"])
                )
                self.assertFalse(
                    verified_batch02_finding(name, dict(entry, line_number=True), ROOT, expected)
                )
                self.assertFalse(verified_batch02_finding(name, dict(entry, line_number=1), ROOT, expected))
                self.assertFalse(
                    verified_batch02_finding(
                        name,
                        dict(entry, hashed_secret=hashlib.sha1(b"unverified").hexdigest()),
                        ROOT,
                        expected,
                    )
                )
                self.assertFalse(
                    verified_batch02_finding(name, dict(entry, type="Secret Keyword"), ROOT, expected)
                )
                total += 1
            if entries:
                examples.append((name, entries[-1]))
        self.assertGreater(total, 100)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for source in preparation.SOURCE_DIGESTS:
                relative = f"{preparation.RECORDS}/sources/{source}"
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(expected[relative])
            for name, entry in examples:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                original = (ROOT / name).read_bytes()
                path.write_bytes(original)
                self.assertTrue(verified_batch02_finding(name, entry, root))
                shifted = "unapproved/" + name
                moved = root / shifted
                moved.parent.mkdir(parents=True, exist_ok=True)
                moved.write_bytes(original)
                self.assertFalse(verified_batch02_finding(shifted, entry, root))
                # A same-value field moved to a different record or suite is not public provenance.
                lines = original.decode().splitlines(keepends=True)
                lines[entry["line_number"] - 1] = (
                    lines[entry["line_number"] - 1]
                    .replace("argument_0", "unapproved")
                    .replace("implementation_sha256", "unapproved")
                )
                if name != admission_path:
                    path.write_bytes(original + b" ")
                    self.assertFalse(verified_batch02_finding(name, entry, root))
                if b"".join(line.encode() for line in lines) != original:
                    path.write_text("".join(lines))
                    self.assertFalse(verified_batch02_finding(name, entry, root))
                path.write_bytes(original)
                target = root / "linked-value"
                target.write_bytes(original)
                path.unlink()
                path.symlink_to(target)
                self.assertFalse(verified_batch02_finding(name, entry, root))
                path.unlink()
                path.write_bytes(original)
            name, entry = next((name, entry) for name, entry in examples if name.endswith("plan.json"))
            changed_source = root / f"{preparation.RECORDS}/sources/mbpp-226-upstream.json"
            changed_source.write_bytes(changed_source.read_bytes() + b" ")
            self.assertFalse(verified_batch02_finding(name, entry, root))

    def test_historical_source_fields_require_pinned_archive_record_and_location(self):
        from scripts.quality import (
            BATCH02_HISTORICAL_FILES,
            BATCH02_HISTORY,
            ROOT,
            verified_batch02_history_finding,
        )

        archive = (ROOT / BATCH02_HISTORY).read_bytes()
        sources = json.loads(archive)["sources"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive_path = root / BATCH02_HISTORY
            archive_path.parent.mkdir(parents=True, exist_ok=True)
            archive_path.write_bytes(archive)
            for name in BATCH02_HISTORICAL_FILES:
                raw = (ROOT / name).read_bytes()
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                for module, source in sources.items():
                    digest = hashlib.sha256(source.encode()).hexdigest()
                    line = next(
                        i
                        for i, text in enumerate(raw.decode().splitlines(), 1)
                        if f'"{module}": "{digest}"' in text
                    )
                    entry = {
                        "type": "Hex High Entropy String",
                        "line_number": line,
                        "hashed_secret": hashlib.sha1(digest.encode()).hexdigest(),
                    }
                    self.assertTrue(verified_batch02_history_finding(name, entry, root))
                    self.assertFalse(verified_batch02_history_finding(name, dict(entry, line_number=1), root))
                    self.assertFalse(
                        verified_batch02_history_finding(name, dict(entry, line_number=True), root)
                    )
                    self.assertFalse(verified_batch02_history_finding("unlisted.json", entry, root))
                    path.write_bytes(raw + b" ")
                    self.assertFalse(verified_batch02_history_finding(name, entry, root))
                    path.write_bytes(raw)
                    archive_path.write_bytes(archive + b" ")
                    self.assertFalse(verified_batch02_history_finding(name, entry, root))
                    archive_path.write_bytes(archive)


class Batch03ScannerTests(unittest.TestCase):
    def test_batch03_actual_hash_findings_bind_exact_fields_and_sources(self):
        from scripts.curation import prepare_reference_batch03 as preparation
        from scripts.quality import ROOT, batch03_expected_artifacts, verified_batch03_finding

        expected = batch03_expected_artifacts(ROOT)
        locations = json.loads((ROOT / "tests/curation/batch03-scanner-locations.json").read_text())
        self.assertEqual(locations["version"], 1)
        findings = []
        for location in locations["findings"]:
            if location["family"] != "preparation":
                continue
            name, line = location["path"], location["line_number"]
            fragment = (ROOT / name).read_text().splitlines()[line - 1].strip().removesuffix(",")
            value = json.loads("{" + fragment + "}") if ": " in fragment else json.loads(fragment)
            if type(value) is dict:
                self.assertEqual(list(value), ["implementation_sha256"])
                value = value["implementation_sha256"]
            self.assertIs(type(value), str)
            entry = {
                "type": location["type"],
                "line_number": line,
                "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
            }
            self.assertTrue(verified_batch03_finding(name, entry, ROOT, expected), location)
            for change in (
                {"type": "Base64 High Entropy String"},
                {"hashed_secret": hashlib.sha1(b"unknown").hexdigest()},
                {"line_number": 1},
                {"line_number": True},
            ):
                self.assertFalse(verified_batch03_finding(name, dict(entry, **change), ROOT, expected))
            self.assertFalse(verified_batch03_finding("unapproved/" + name, entry, ROOT, expected))
            findings.append((name, entry))
        self.assertEqual(len(findings), 39)
        self.assertEqual(sum(name.endswith("curation_types.py") for name, _ in findings), 26)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in preparation.SOURCE_DIGESTS:
                relative = f"{preparation.RECORDS}/sources/{name}"
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(expected[relative])
            examples = {name: entry for name, entry in findings}
            for name, entry in examples.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                original = (ROOT / name).read_bytes()
                path.write_bytes(original)
                self.assertTrue(verified_batch03_finding(name, entry, root))
                field = b"BATCH03_AUTHORIZATIONS" if name.endswith(".py") else b"implementation_sha256"
                path.write_bytes(original.replace(field, b"unapproved"))
                self.assertFalse(verified_batch03_finding(name, entry, root))
                # Unknown material in a correctly named table/field also fails closed.
                lines = original.decode().splitlines(keepends=True)
                line = entry["line_number"]
                lines[line - 1] = lines[line - 1].replace('"', '"0', 1)
                path.write_text("".join(lines))
                self.assertFalse(verified_batch03_finding(name, entry, root))
                path.write_bytes(original)
                linked = root / "linked-value"
                linked.write_bytes(original)
                path.unlink()
                path.symlink_to(linked)
                self.assertFalse(verified_batch03_finding(name, entry, root))
                path.unlink()
                path.write_bytes(original)
            name, entry = findings[-1]
            source = root / f"{preparation.RECORDS}/sources/mbpp-11-upstream.json"
            source.write_bytes(source.read_bytes() + b" ")
            self.assertFalse(verified_batch03_finding(name, entry, root))

    def test_batch03_historical_hash_findings_bind_archive_record_and_field(self):
        from scripts.quality import (
            BATCH03_HISTORICAL_FILES,
            BATCH03_HISTORY,
            BATCH03_REUSABLE_BEFORE,
            ROOT,
            verified_batch03_history_finding,
        )

        locations = json.loads((ROOT / "tests/curation/batch03-scanner-locations.json").read_text())
        # T038 preserves the old active-manifest bytes at an exact archive path.
        history = [
            dict(item, path=BATCH03_REUSABLE_BEFORE)
            if item["path"] == "config/sandbox/reusable-image.json"
            else item
            for item in locations["findings"]
            if item["family"] == "history"
        ]
        self.assertEqual({item["path"] for item in history}, set(BATCH03_HISTORICAL_FILES))
        self.assertEqual(len(history), 7)
        archive = (ROOT / BATCH03_HISTORY).read_bytes()
        module = "src/test_anchoring/execution/curation_types.py"
        digest = hashlib.sha256(json.loads(archive)["sources"][module].encode()).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive_path = root / BATCH03_HISTORY
            archive_path.parent.mkdir(parents=True, exist_ok=True)
            archive_path.write_bytes(archive)
            for location in history:
                name = location["path"]
                raw = (ROOT / name).read_bytes()
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                entry = {
                    "type": location["type"],
                    "line_number": location["line_number"],
                    "hashed_secret": hashlib.sha1(digest.encode()).hexdigest(),
                }
                self.assertTrue(verified_batch03_history_finding(name, entry, root))
                for change in (
                    {"type": "Base64 High Entropy String"},
                    {"line_number": True},
                    {"line_number": 1},
                    {"hashed_secret": hashlib.sha1(b"unverified").hexdigest()},
                ):
                    self.assertFalse(verified_batch03_history_finding(name, dict(entry, **change), root))
                self.assertFalse(verified_batch03_history_finding("unapproved/" + name, entry, root))
                path.write_bytes(raw.replace(module.encode(), b"unapproved"))
                self.assertFalse(verified_batch03_history_finding(name, entry, root))
                path.write_bytes(raw + b" ")
                self.assertFalse(verified_batch03_history_finding(name, entry, root))
                path.write_bytes(raw)
                archive_path.write_bytes(archive + b" ")
                self.assertFalse(verified_batch03_history_finding(name, entry, root))
                archive_path.write_bytes(archive)
                linked = root / "linked-history"
                linked.write_bytes(raw)
                path.unlink()
                path.symlink_to(linked)
                self.assertFalse(verified_batch03_history_finding(name, entry, root))
                path.unlink()
                path.write_bytes(raw)

    def test_batch03_enrolled_and_archived_registry_findings_bind_exact_preparation(self):
        from scripts.curation import prepare_reference_batch03 as preparation
        from scripts.quality import ROOT, batch03_expected_artifacts, verified_batch03_finding

        expected = batch03_expected_artifacts(ROOT)
        locations = json.loads(
            (ROOT / "tests/curation/batch03-validation-scanner-locations.json").read_text()
        )
        registry_locations = [item for item in locations["findings"] if item["family"] == "registry"]
        self.assertEqual(len(registry_locations), 8)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for source_name in preparation.SOURCE_DIGESTS:
                name = f"{preparation.RECORDS}/sources/{source_name}"
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(expected[name])
            findings = []
            for location in registry_locations:
                name = location["path"]
                raw = expected[name]
                line = location["line_number"]
                value = json.loads("{" + raw.decode().splitlines()[line - 1].strip().rstrip(",") + "}")[
                    "implementation_sha256"
                ]
                entry = {
                    "type": location["type"],
                    "line_number": line,
                    "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
                }
                self.assertEqual(
                    verified_batch03_finding(name, entry, ROOT, expected),
                    (ROOT / name).read_bytes() == raw,
                    location,
                )
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                self.assertTrue(verified_batch03_finding(name, entry, root), location)
                for change in (
                    {"type": "Base64 High Entropy String"},
                    {"line_number": line + 1},
                    {"line_number": True},
                    {"hashed_secret": hashlib.sha1(b"unverified").hexdigest()},
                ):
                    self.assertFalse(verified_batch03_finding(name, dict(entry, **change), root))
                moved = "unapproved/" + name
                moved_path = root / moved
                moved_path.parent.mkdir(parents=True, exist_ok=True)
                moved_path.write_bytes(raw)
                self.assertFalse(verified_batch03_finding(moved, entry, root))
                for altered in (
                    raw + b" ",
                    raw.replace(b"implementation_sha256", b"unapproved"),
                    raw.replace(b"public_functions", b"unapproved"),
                ):
                    path.write_bytes(altered)
                    self.assertFalse(verified_batch03_finding(name, entry, root))
                linked = root / "linked-registry"
                linked.write_bytes(raw)
                path.unlink()
                path.symlink_to(linked)
                self.assertFalse(verified_batch03_finding(name, entry, root))
                path.unlink()
                path.write_bytes(raw)
                findings.append((name, entry))
            for source_name in preparation.SOURCE_DIGESTS:
                source = root / f"{preparation.RECORDS}/sources/{source_name}"
                original = source.read_bytes()
                source.write_bytes(original + b" ")
                for name, entry in findings:
                    self.assertFalse(verified_batch03_finding(name, entry, root))
                source.write_bytes(original)
                linked = root / "linked-source"
                linked.write_bytes(original)
                source.unlink()
                source.symlink_to(linked)
                for name, entry in findings:
                    self.assertFalse(verified_batch03_finding(name, entry, root))
                source.unlink()
                source.write_bytes(original)

    def test_batch03_historical_registry_findings_bind_exact_archive_record_and_field(self):
        from scripts.quality import (
            BATCH03_HISTORICAL_FILES,
            BATCH03_REGISTRY_BEFORE,
            ROOT,
            verified_batch03_history_finding,
        )

        locations = json.loads(
            (ROOT / "tests/curation/batch03-validation-scanner-locations.json").read_text()
        )
        history = [item for item in locations["findings"] if item["family"] == "history"]
        self.assertEqual(len(history), 7)
        self.assertEqual({item["path"] for item in history}, set(BATCH03_HISTORICAL_FILES))
        archive = (ROOT / BATCH03_REGISTRY_BEFORE).read_bytes()
        module = "config/sandbox/implementation-registry.json"
        digest = hashlib.sha256(archive).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive_path = root / BATCH03_REGISTRY_BEFORE
            archive_path.parent.mkdir(parents=True, exist_ok=True)
            archive_path.write_bytes(archive)
            for location in history:
                name = location["path"]
                raw = (ROOT / name).read_bytes()
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                entry = {
                    "type": location["type"],
                    "line_number": location["line_number"],
                    "hashed_secret": hashlib.sha1(digest.encode()).hexdigest(),
                }
                self.assertTrue(verified_batch03_history_finding(name, entry, root), location)
                for change in (
                    {"type": "Base64 High Entropy String"},
                    {"line_number": entry["line_number"] + 1},
                    {"line_number": True},
                    {"hashed_secret": hashlib.sha1(b"unverified").hexdigest()},
                ):
                    self.assertFalse(verified_batch03_history_finding(name, dict(entry, **change), root))
                moved = "unapproved/" + name
                moved_path = root / moved
                moved_path.parent.mkdir(parents=True, exist_ok=True)
                moved_path.write_bytes(raw)
                self.assertFalse(verified_batch03_history_finding(moved, entry, root))
                for altered in (
                    raw + b" ",
                    raw.replace(module.encode(), b"unapproved"),
                    raw.replace(b"inputs_sha256", b"unapproved"),
                ):
                    path.write_bytes(altered)
                    self.assertFalse(verified_batch03_history_finding(name, entry, root))
                path.write_bytes(raw)
                for altered in (archive + b" ", archive.replace(b"public_functions", b"unapproved")):
                    archive_path.write_bytes(altered)
                    self.assertFalse(verified_batch03_history_finding(name, entry, root))
                archive_path.write_bytes(archive)
                for target, original in ((path, raw), (archive_path, archive)):
                    linked = root / "linked-history"
                    linked.write_bytes(original)
                    target.unlink()
                    target.symlink_to(linked)
                    self.assertFalse(verified_batch03_history_finding(name, entry, root))
                    target.unlink()
                    target.write_bytes(original)

    def test_batch03_actual_runtime_findings_bind_raw_output_and_fixed_request_sources(self):
        from scripts.curation import prepare_reference_batch03 as preparation
        from scripts.quality import (
            BATCH03_REQUEST_RECEIPTS,
            ROOT,
            batch03_expected_artifacts,
            verified_batch03_finding,
            verified_curation_output_finding,
        )

        expected = batch03_expected_artifacts(ROOT)
        master = json.loads((ROOT / f"{preparation.RECORDS}/plan.json").read_bytes())
        locations = json.loads(
            (ROOT / "tests/curation/batch03-validation-scanner-locations.json").read_text()
        )
        runtime = [item for item in locations["findings"] if item["family"] in {"output", "outcome"}]
        self.assertEqual(len(runtime), 73)
        self.assertEqual(sum(item["family"] == "output" for item in runtime), 25)
        self.assertEqual(
            {item["path"] for item in runtime if item["family"] == "outcome"}, set(BATCH03_REQUEST_RECEIPTS)
        )
        for location in runtime:
            name = location["path"]
            raw = (ROOT / name).read_bytes()
            record = json.loads(raw)
            line = location["line_number"]
            if location["family"] == "output":
                check = verified_curation_output_finding
                value = hashlib.sha256(record["raw_output"].encode("latin-1")).hexdigest()
                self.assertEqual(record["output_sha256"], value)
            else:
                check = verified_batch03_finding
                row = master["schedule"][BATCH03_REQUEST_RECEIPTS[name]]
                field = next(
                    iter(json.loads("{" + raw.decode().splitlines()[line - 1].strip().rstrip(",") + "}"))
                )
                path_key = {"suite_sha256": "suite_path", "implementation_sha256": "reference_path"}[field]
                value = hashlib.sha256(expected[row[path_key]]).hexdigest()
                self.assertEqual(record["outcome"][field], value)
                self.assertEqual(row[field], "sha256:" + value)
            entry = {
                "type": location["type"],
                "line_number": line,
                "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
            }
            self.assertTrue(check(name, entry, ROOT), location)
            for change in (
                {"type": "Base64 High Entropy String"},
                {"line_number": True},
                {"line_number": line + 1},
                {"hashed_secret": hashlib.sha1(b"unverified").hexdigest()},
            ):
                self.assertFalse(check(name, dict(entry, **change), ROOT), location)
            self.assertFalse(check("unapproved/" + name, entry, ROOT), location)

    def test_batch03_request_outcome_findings_reject_changed_or_misplaced_evidence(self):
        from scripts.curation import prepare_reference_batch03 as preparation
        from scripts.quality import ROOT, batch03_expected_artifacts, verified_batch03_finding

        expected = batch03_expected_artifacts(ROOT)
        master_name = f"{preparation.RECORDS}/plan.json"
        master_raw = (ROOT / master_name).read_bytes()
        row = json.loads(master_raw)["schedule"][0]
        name = "records/curation/development-reference-batch-03-validation/attempt-01/request-00.json"
        original = json.loads((ROOT / name).read_bytes())
        cases = (
            "valid",
            "changed-suite",
            "changed-reference",
            "changed-hash",
            "wrong-line",
            "bool-line",
            "wrong-fingerprint",
            "wrong-detector",
            "misplaced-field",
            "duplicate-outcome",
            "duplicate-field",
            "compact-json",
            "unknown-path",
            "later-request",
            "negative-request",
            "other-request",
            "unpadded-request",
            "other-attempt",
            "probe",
            "receipt-symlink",
            "suite-symlink",
            "reference-symlink",
            "master-symlink",
            "changed-master",
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for artifact, raw in expected.items():
                path = root / artifact
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            master_path = root / master_name
            for field, case in itertools.product(("suite_sha256", "implementation_sha256"), cases):
                record = deepcopy(original)
                value = record["outcome"][field]
                target = name
                for artifact, raw in (
                    (master_name, master_raw),
                    (row["suite_path"], expected[row["suite_path"]]),
                    (row["reference_path"], expected[row["reference_path"]]),
                ):
                    path = root / artifact
                    if path.exists() or path.is_symlink():
                        path.unlink()
                    path.write_bytes(raw)
                if case in {"changed-suite", "changed-reference"}:
                    path_key = "suite_path" if case == "changed-suite" else "reference_path"
                    (root / row[path_key]).write_bytes(expected[row[path_key]] + b" ")
                elif case == "changed-hash":
                    value = hashlib.sha256(b"unverified secret").hexdigest()
                    record["outcome"][field] = value
                elif case == "misplaced-field":
                    record["other"] = {field: record["outcome"].pop(field)}
                elif case == "unknown-path":
                    target = "unapproved.json"
                elif case in {
                    "later-request",
                    "negative-request",
                    "other-request",
                    "unpadded-request",
                    "probe",
                }:
                    target = name.replace(
                        "request-00",
                        {
                            "later-request": "request-24",
                            "negative-request": "request--1",
                            "other-request": "request-01",
                            "unpadded-request": "request-0",
                            "probe": "probe",
                        }[case],
                    )
                elif case == "other-attempt":
                    target = name.replace("attempt-01", "attempt-02")
                elif case == "changed-master":
                    master_path.write_bytes(master_raw + b" ")
                elif case in {"suite-symlink", "reference-symlink", "master-symlink"}:
                    path = (
                        root
                        / {
                            "suite-symlink": row["suite_path"],
                            "reference-symlink": row["reference_path"],
                            "master-symlink": master_name,
                        }[case]
                    )
                    linked = root / "linked-material"
                    linked.write_bytes(path.read_bytes())
                    path.unlink()
                    path.symlink_to(linked)
                text = json.dumps(record, indent=None if case == "compact-json" else 2) + "\n"
                if case == "duplicate-outcome":
                    text = text.replace('  "outcome": {', '  "outcome": {},\n  "outcome": {')
                elif case == "duplicate-field":
                    fragment = f'    "{field}": "{value}",'
                    text = text.replace(fragment, fragment + "\n" + fragment)
                path = root / target
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.exists() or path.is_symlink():
                    path.unlink()
                if case == "receipt-symlink":
                    linked = root / "linked-receipt"
                    linked.write_text(text)
                    path.symlink_to(linked)
                else:
                    path.write_text(text)
                line = next(
                    (
                        index
                        for index, item in enumerate(text.splitlines(), 1)
                        if item.startswith(f'    "{field}":')
                    ),
                    1,
                )
                entry = {
                    "type": "Other" if case == "wrong-detector" else "Hex High Entropy String",
                    "line_number": True if case == "bool-line" else line + (case == "wrong-line"),
                    "hashed_secret": hashlib.sha1(
                        (value + ("extra" if case == "wrong-fingerprint" else "")).encode()
                    ).hexdigest(),
                }
                with self.subTest(field=field, case=case):
                    self.assertEqual(verified_batch03_finding(target, entry, root, expected), case == "valid")
            master_path.write_bytes(master_raw)
            (root / name).write_text(json.dumps(original, indent=2) + "\n")
            self.assertTrue(verified_batch03_finding(name, entry, root, expected))
            invalid_records: list[Any] = [[], None, 3, "unrelated"]
            for invalid in invalid_records:
                (root / name).write_text(json.dumps(invalid, indent=2) + "\n")
                self.assertFalse(verified_batch03_finding(name, entry, root, expected))


class Batch04ScannerTests(unittest.TestCase):
    def test_fixed_plan_checksum_fields_without_external_tools(self):
        import re

        from scripts.curation import prepare_reference_batch04 as preparation
        from scripts.quality import batch04_expected_artifacts, verified_batch04_finding

        expected = batch04_expected_artifacts(preparation.ROOT)
        paths = [preparation.DRIVER] + [name for name in expected if name.endswith(".json")]
        # The mandatory quality job runs the actual detector. This standard-library
        # regression job intentionally has no development executables installed.
        # Exercise every structured checksum field, including those below the
        # detector's entropy threshold, rather than depending only on its heuristic.
        examples = []
        for name in paths:
            lines = preparation.read(name).decode().splitlines()
            for index, line in enumerate(lines, 1):
                match = re.fullmatch(
                    r'\s*"(?:sha256|git_blob|commit|candidate_commit|proposal_sha256|upstream_cases_sha256|reference_sha256|suite_sha256|plan_sha256)": "(?:sha256:)?([0-9a-f]{40}|[0-9a-f]{64})",?',
                    line,
                )
                if name == preparation.DRIVER and line.startswith("COMMIT = "):
                    value = preparation.COMMIT
                elif match:
                    value = match[1]
                else:
                    continue
                entry = {
                    "type": "Hex High Entropy String",
                    "line_number": index,
                    "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
                }
                self.assertTrue(
                    verified_batch04_finding(name, entry, preparation.ROOT, expected), (name, index)
                )
                for changes in (
                    {"line_number": 1},
                    {"line_number": True},
                    {"type": "Base64 High Entropy String"},
                    {"hashed_secret": hashlib.sha1(b"unknown").hexdigest()},
                ):
                    self.assertFalse(
                        verified_batch04_finding(name, dict(entry, **changes), preparation.ROOT, expected)
                    )
                self.assertFalse(
                    verified_batch04_finding("elsewhere/" + name, entry, preparation.ROOT, expected)
                )
                examples.append((name, entry, value))
        self.assertGreater(len(examples), 200)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for source_name in preparation.SOURCE_IDENTITIES:
                name = f"{preparation.RECORDS}/sources/{source_name}"
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(preparation.read(name))
            selected = {name: (entry, value) for name, entry, value in examples}
            for name, (entry, value) in selected.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                raw = preparation.read(name)
                path.write_bytes(raw)
                self.assertTrue(verified_batch04_finding(name, entry, root))
                for corrupted in (
                    raw.replace(b'"sha256":', b'"wrong_field":')
                    if name == preparation.DRIVER
                    else raw + b" ",
                    raw.replace(value.encode(), b"0" * len(value)),
                    raw + f"\n# extra occurrence {value}\n".encode(),
                ):
                    path.write_bytes(corrupted)
                    self.assertFalse(verified_batch04_finding(name, entry, root))
                path.write_bytes(raw)
                if name != preparation.DRIVER:
                    record = json.loads(raw)
                    record["unapproved_hash"] = value
                    path.write_bytes(preparation.encoded(record))
                    self.assertFalse(verified_batch04_finding(name, entry, root))
                    path.write_bytes(raw)
            # A valid plan alone never validates a damaged or substituted source.
            name = f"{preparation.RECORDS}/plans/mbpp-608.json"
            entry = selected[name][0]
            source = root / f"{preparation.RECORDS}/sources/mbpp-608-upstream.json"
            original = source.read_bytes()
            source.write_bytes(original + b" ")
            self.assertFalse(verified_batch04_finding(name, entry, root))
            source.write_bytes(original)
            path = root / name
            path.unlink()
            path.symlink_to(source)
            self.assertFalse(verified_batch04_finding(name, entry, root))


class SmallBatchRuntimeScannerTests(unittest.TestCase):
    def test_global_image_fields_require_exact_promoted_candidate_and_current_sources(self):
        from unittest.mock import patch

        from scripts.curation import development_small_batch01 as batch
        from scripts.quality import ROOT, verified_small_batch_runtime_finding

        name = "config/sandbox/reusable-image.json"
        raw = batch.read(name)

        def finding(body):
            lines = body.decode().splitlines()
            line = next(i for i, text in enumerate(lines, 1) if '"profile_sha256"' in text)
            value = json.loads(body)["profile_sha256"]
            return dict(
                type="Hex High Entropy String",
                line_number=line,
                hashed_secret=hashlib.sha1(value.encode()).hexdigest(),
            )

        entry = finding(raw)
        self.assertTrue(verified_small_batch_runtime_finding(name, entry))
        for changes in ({"line_number": True}, {"hashed_secret": "0" * 40}, {"type": "other"}):
            self.assertFalse(verified_small_batch_runtime_finding(name, dict(entry, **changes)))
        self.assertFalse(verified_small_batch_runtime_finding("records/unbound.json", entry))
        self.assertFalse(verified_small_batch_runtime_finding(name, entry, ROOT / "unbound"))
        changed = dict(json.loads(raw), profile_sha256="0" * 64)
        altered = (json.dumps(changed, indent=2, sort_keys=True) + "\n").encode()
        read = batch.read
        with patch.object(
            batch, "read", side_effect=lambda path, root=ROOT: altered if path == name else read(path, root)
        ):
            self.assertFalse(verified_small_batch_runtime_finding(name, finding(altered)))
        # A matching caller-provided fingerprint and two coherently altered image
        # records still cannot replace the independently recomputed profile.
        with patch.object(
            batch,
            "read",
            side_effect=lambda path, root=ROOT: (
                altered if path == name or path.endswith("/image.json") else read(path, root)
            ),
        ):
            self.assertFalse(verified_small_batch_runtime_finding(name, finding(altered)))


class Batch04AdmissionScannerTests(unittest.TestCase):
    def test_archived_qualification_replays_without_python_parsing_or_execution(self):
        from unittest.mock import patch

        from scripts.curation import qualify_reference_batch04 as q
        from scripts.quality import ROOT, batch04_qualification_expected

        with (
            patch("ast.parse", side_effect=AssertionError("research parsing forbidden")),
            patch("subprocess.run", side_effect=AssertionError("runtime forbidden")),
            patch("subprocess.Popen", side_effect=AssertionError("runtime forbidden")),
        ):
            expected = batch04_qualification_expected()
        self.assertEqual(len(expected), 5)
        for name, raw in expected.items():
            self.assertEqual((ROOT / name).read_bytes(), raw)
        result = json.loads(expected[f"{q.RECORDS}/result.json"])
        self.assertIs(result["complete"], True)
        self.assertIs(result["research_approval"], False)
        self.assertIs(result["full_validation_authorized"], False)
        self.assertEqual(result["qualification"]["expected_outcome"], ["passed", 1, 1, 0])

    def test_archived_qualification_rejects_receipt_tamper_and_symlinks(self):
        from scripts.curation import qualify_reference_batch04 as q
        from scripts.quality import ROOT, batch04_qualification_expected

        expected = batch04_qualification_expected()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, raw in expected.items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
            # Copy only inert suite/reference bytes needed for strict report replay.
            result = json.loads(expected[f"{q.RECORDS}/result.json"])
            for key in ("suite_path", "reference_path"):
                name = result["qualification"][key]
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / name).read_bytes())
            self.assertEqual(batch04_qualification_expected(root), expected)
            for name, raw in expected.items():
                if name.endswith("/result.json"):
                    continue
                target = root / name
                for altered in (
                    raw + b" ",
                    json.dumps(dict(json.loads(raw), unexpected=True)).encode(),
                    raw + b'\n{"extra": 1}\n',
                ):
                    target.write_bytes(altered)
                    with self.assertRaises(ValueError):
                        batch04_qualification_expected(root)
                target.unlink()
                target.symlink_to(ROOT / name)
                with self.assertRaises(ValueError):
                    batch04_qualification_expected(root)
                target.unlink()
                target.write_bytes(raw)
            parent = root / q.RECORDS / "attempt-01"
            retained = parent.with_name("retained")
            parent.rename(retained)
            parent.symlink_to(retained, target_is_directory=True)
            with self.assertRaises(ValueError):
                batch04_qualification_expected(root)

    def test_exact_empty_gpg_key_build_warning_finding_is_bound_to_literal_log(self):
        from scripts.curation import qualify_reference_batch04 as q
        from scripts.quality import ROOT, batch04_admission_expected, verified_batch04_admission_finding

        expected = batch04_admission_expected(ROOT)
        name = f"{q.RECORDS}/build-output.txt"
        raw = expected[name]
        line = next(
            index for index, text in enumerate(raw.decode().splitlines(), 1) if 'ENV "GPG_KEY"' in text
        )
        fragment = "Do not use ARG or ENV instructions for sensitive data (ENV " + "\\"
        entry = dict(
            type="Secret Keyword", line_number=line, hashed_secret=hashlib.sha1(fragment.encode()).hexdigest()
        )
        self.assertTrue(verified_batch04_admission_finding(name, entry, ROOT, expected))
        for changes in (
            {"line_number": line - 1},
            {"line_number": True},
            {"type": "Hex High Entropy String"},
            {"hashed_secret": hashlib.sha1(b"unknown").hexdigest()},
        ):
            self.assertFalse(verified_batch04_admission_finding(name, dict(entry, **changes), ROOT, expected))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative, material in expected.items():
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(material)
            self.assertTrue(verified_batch04_admission_finding(name, entry, root, expected))
            path = root / name
            for altered in (raw.replace(b"GPG_KEY", b"UNKNOWN_KEY"), raw + b"\nGPG_KEY=unexpected-value\n"):
                path.write_bytes(altered)
                self.assertFalse(verified_batch04_admission_finding(name, entry, root, expected))
            path.write_bytes(raw)
            self.assertFalse(
                verified_batch04_admission_finding("elsewhere/build-output.txt", entry, root, expected)
            )
            path.unlink()
            path.symlink_to(ROOT / name)
            self.assertFalse(verified_batch04_admission_finding(name, entry, root, expected))

    def test_finite_fields_and_adversarial_bindings(self):
        import re

        from scripts.curation import qualify_reference_batch04 as q
        from scripts.curation import reference_batch04_admission as a
        from scripts.quality import ROOT, batch04_admission_expected, verified_batch04_admission_finding

        expected = batch04_admission_expected(ROOT)
        selected = [
            "src/test_anchoring/execution/curation_types.py",
            "scripts/curation/reference_batch04_admission.py",
            q.DRIVER,
            # The current registry now belongs to the fixed three-task verifier;
            # this historical rule still binds its exact archived enrollment.
            f"{a.RECORDS}/plan.json",
            f"{q.RECORDS}/execution-plan.json",
            f"{q.RECORDS}/result.json",
            *(f"{q.RECORDS}/attempt-01/{name}" for name in ("probe.json", "request-45.json", "runtime.json")),
            *(
                f"{q.RECORDS}/{path}"
                for path in ("build-plan.json", "build-01.json", "build-output.txt", "image.json")
            ),
            f"{a.RECORDS}/curation-types-before.py.txt",
            f"{a.RECORDS}/registry-before.json",
            f"{a.RECORDS}/reusable-image-before.json",
            f"{a.RECORDS}/historical-records.json",
            "scripts/pilot/assess_amended.py",
            *(
                f"records/curation/development-reference-batch-03-validation/{path}"
                for path in (
                    "attempt-01/image.json",
                    "attempt-01/plan.json",
                    "attempt-01/runtime.json",
                    "build-plan.json",
                    "execution-plan.json",
                    "image.json",
                )
            ),
        ]
        representatives: list[tuple[str, dict[str, Any]]] = []
        accepted = 0
        for name in selected:
            for line, text in enumerate((ROOT / name).read_text().splitlines(), 1):
                for match in re.finditer(r"(?<![a-z0-9])([0-9a-f]{64}|[0-9a-f]{40})(?![a-z0-9])", text):
                    entry = dict(
                        type="Hex High Entropy String",
                        line_number=line,
                        hashed_secret=hashlib.sha1(match[1].encode()).hexdigest(),
                    )
                    if verified_batch04_admission_finding(name, entry, ROOT, expected):
                        accepted += 1
                        if not any(n == name for n, _ in representatives):
                            representatives.append((name, entry))
        self.assertGreater(accepted, 500)
        self.assertEqual(len(representatives), len(selected))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, raw in expected.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            for name in selected:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((ROOT / name).read_bytes())
            for name, entry in representatives:
                self.assertTrue(verified_batch04_admission_finding(name, entry, root, expected), name)
                for change in (
                    {"line_number": 1},
                    {"line_number": True},
                    {"type": "Secret Keyword"},
                    {"hashed_secret": hashlib.sha1(b"unknown").hexdigest()},
                ):
                    self.assertFalse(
                        verified_batch04_admission_finding(name, dict(entry, **change), root, expected)
                    )
                raw = (root / name).read_bytes()
                (root / name).write_bytes(
                    raw
                    + b"\n# unrelated additional occurrence 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef\n"
                )
                if name.endswith((".json", ".txt")):
                    self.assertFalse(verified_batch04_admission_finding(name, entry, root, expected))
                (root / name).write_bytes(raw)
                moved = root / "unapproved-copy.json"
                moved.write_bytes(raw)
                self.assertFalse(
                    verified_batch04_admission_finding("unapproved-copy.json", entry, root, expected)
                )
                (root / name).unlink()
                (root / name).symlink_to(moved)
                self.assertFalse(verified_batch04_admission_finding(name, entry, root, expected))
                (root / name).unlink()
                (root / name).write_bytes(raw)
            source_name = f"{a.preparation.RECORDS}/inert/mbpp-389-reference.py.txt"
            source = root / source_name
            original = source.read_bytes()
            source.write_bytes(original + b" ")
            for name, entry in representatives:
                self.assertFalse(verified_batch04_admission_finding(name, entry, root, expected))
            source.write_bytes(original)

    def test_extra_authorization_hash_occurrence_and_wrong_fields_refused(self):
        from scripts.curation import reference_batch04_admission as a
        from scripts.quality import ROOT, batch04_admission_expected, verified_batch04_admission_finding

        expected = batch04_admission_expected(ROOT)
        name = "src/test_anchoring/execution/curation_types.py"
        raw = (ROOT / name).read_bytes()
        value = a.authorizations()[0][0]
        line = next(index for index, text in enumerate(raw.decode().splitlines(), 1) if value in text)
        entry = dict(
            type="Hex High Entropy String",
            line_number=line,
            hashed_secret=hashlib.sha1(value.encode()).hexdigest(),
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative, material in expected.items():
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(material)
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw + f'\nextra = "{value}"\n'.encode())
            self.assertFalse(verified_batch04_admission_finding(name, entry, root, expected))
            path.write_bytes(raw.replace(value.encode(), b"f" * 64))
            self.assertFalse(verified_batch04_admission_finding(name, entry, root, expected))
            plan_name = f"{a.RECORDS}/plan.json"
            plan_raw = expected[plan_name]
            plan = json.loads(plan_raw)
            value = plan.pop("preparation_master_sha256")
            plan["unapproved_field"] = value
            path = root / plan_name
            path.write_bytes(a.preparation.encoded(plan))
            line = next(index for index, text in enumerate(path.read_text().splitlines(), 1) if value in text)
            entry.update(line_number=line, hashed_secret=hashlib.sha1(value[7:].encode()).hexdigest())
            self.assertFalse(verified_batch04_admission_finding(plan_name, entry, root, expected))


class Mbpp429WitnessScannerTests(unittest.TestCase):
    def test_binds_only_the_three_exact_structured_fields(self):
        from scripts.curation import prepare_mbpp429_witness as witness
        from scripts.quality import ROOT, verified_mbpp429_witness_finding

        _, projection, material, handoff = witness.verified_records()
        additions = {
            witness.MATERIAL: [("asset_sha256", material["evaluator"]["provenance"]["asset_sha256"])],
            witness.PROJECTION: [
                ("implementation_sha256", entry["implementation_sha256"])
                for entry in projection["registry"]["payload"]["entries"]
            ],
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            for name in [witness.MATERIAL, witness.PROJECTION, witness.HANDOFF] + [
                source["path"] for source in handoff["source_records"]
            ]:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((ROOT / name).read_bytes())
            for name, expected in additions.items():
                path = root / name
                original = path.read_bytes()
                lines = original.decode().splitlines()
                for field, value in expected:
                    (line,) = [
                        index
                        for index, raw in enumerate(lines, 1)
                        if raw.strip().rstrip(",") == f'"{field}": "{value}"'
                    ]
                    finding = {
                        "type": "Hex High Entropy String",
                        "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
                        "line_number": line,
                    }
                    self.assertTrue(verified_mbpp429_witness_finding(name, finding, root))
                    for replacement in (
                        {"line_number": 1},
                        {"line_number": True},
                        {"hashed_secret": "0" * 40},
                        {"type": "Secret Keyword"},
                    ):
                        self.assertFalse(verified_mbpp429_witness_finding(name, finding | replacement, root))
                    for tampered in (
                        original.replace(value.encode(), b"f" * 64, 1),
                        original.replace(f'"{field}":'.encode(), b'"unrelated":', 1),
                        original.replace(
                            f'"{field}": "{value}"'.encode(),
                            f'"{field}": "{value}", "{field}": "{value}"'.encode(),
                            1,
                        ),
                    ):
                        path.write_bytes(tampered)
                        self.assertFalse(verified_mbpp429_witness_finding(name, finding, root))
                    path.write_bytes(original)
                    self.assertFalse(verified_mbpp429_witness_finding("unaffiliated.json", finding, root))
                    retained = root / handoff["source_records"][0]["path"]
                    retained_raw = retained.read_bytes()
                    retained.write_bytes(retained_raw + b" ")
                    self.assertFalse(verified_mbpp429_witness_finding(name, finding, root))
                    retained.write_bytes(retained_raw)


class EvaluationPacketScannerTests(unittest.TestCase):
    def test_fixed_packet_findings_bind_path_line_value_and_detector(self):
        import re

        from scripts import quality

        root = Path(__file__).resolve().parents[1]
        expected = quality.evaluation_expected_findings(root)
        self.assertEqual(len(expected), 159)
        checked = 0
        for name, (_, fields) in expected.items():
            for number, line in enumerate((root / name).read_text().splitlines(), 1):
                match = re.fullmatch(r' *"([^"\n]+)": "([a-f0-9]{40}|[a-f0-9]{64})",?', line)
                if match is None or match[1] not in fields:
                    continue
                entry = {
                    "type": "Hex High Entropy String",
                    "line_number": number,
                    "hashed_secret": hashlib.sha1(match[2].encode()).hexdigest(),
                }
                self.assertTrue(quality.verified_evaluation_finding(name, entry, root, expected), name)
                for mutation in (
                    {"line_number": number + 1},
                    {"hashed_secret": "0" * 40},
                    {"type": "Other detector"},
                ):
                    self.assertFalse(
                        quality.verified_evaluation_finding(name, entry | mutation, root, expected)
                    )
                self.assertFalse(quality.verified_evaluation_finding("other.json", entry, root, expected))
                checked += 1
        self.assertGreaterEqual(checked, 160)

    def test_changed_record_and_duplicate_provenance_occurrence_refuse(self):
        from scripts import quality

        root = Path(__file__).resolve().parents[1]
        expected = quality.evaluation_expected_findings(root)
        name = "records/curation/evaluation-v1/candidates/mbpp-101-task.json"
        raw = (root / name).read_text()
        number = next(i for i, line in enumerate(raw.splitlines(), 1) if '"asset_sha256":' in line)
        entry = {
            "type": "Hex High Entropy String",
            "line_number": number,
            "hashed_secret": hashlib.sha1(quality.MBPP_ASSET_SHA256.encode()).hexdigest(),
        }
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            path = target / name
            path.parent.mkdir(parents=True)
            path.write_text(raw + " ")
            self.assertFalse(quality.verified_evaluation_finding(name, entry, target, expected))
            changed = json.loads(raw)
            changed["evaluator"]["provenance"]["extra"] = quality.MBPP_ASSET_SHA256
            path.write_text(json.dumps(changed, indent=2) + "\n")
            rebound = {name: ("sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(), {"asset_sha256"})}
            self.assertFalse(quality.verified_evaluation_finding(name, entry, target, rebound))

    def test_changed_inventory_disables_all_packet_exemptions(self):
        from scripts import quality

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "records/curation/evaluation-v1/materials-v1.json"
            path.parent.mkdir(parents=True)
            path.write_text('{"materials": []}')
            self.assertEqual(quality.evaluation_expected_findings(root), {})

    def test_packet_metadata_consumes_only_the_verified_first_read(self):
        from collections import Counter

        from scripts import quality
        from scripts.curation import evaluation_materials

        root = Path(__file__).resolve().parents[1]
        original = quality.evaluation_expected_findings(root)
        ordinary = evaluation_materials.read
        reads: Counter[str] = Counter()

        def changing_read(root, name):
            reads[name] += 1
            if reads[name] > 1:
                return b'{"changed_between_verification_and_consumption": true}'
            return ordinary(root, name)

        with patch.object(evaluation_materials, "read", side_effect=changing_read):
            actual = quality.evaluation_expected_findings(root)
        self.assertEqual(actual, original)
        self.assertEqual(set(reads.values()), {1})
        base = "records/curation/evaluation-v1/"
        for name in (
            "materials-v1.json",
            "preinspection-method.json",
            "exposure.json",
            "scientific-choices.json",
            "draft-corrections.json",
            "historical-data-sources.json",
        ):
            self.assertEqual(reads[base + name], 1)
        self.assertEqual(reads["records/curation/development-small-batch-01-validation/image.json"], 1)


class GraderReplayArchiveTests(unittest.TestCase):
    """Protect the exact grader runner and its offline archive boundaries."""

    runner_path = Path(__file__).resolve().parents[1] / "docs/operations/grader-replay.py.txt"
    runner: ClassVar[dict[str, Any]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        expected = (
            "b25aa2c0b9ba175ec41c3c1720419ddba68d43446fdd39ff8d46923db3b8df52"  # pragma: allowlist secret
        )
        if hashlib.sha256(cls.runner_path.read_bytes()).hexdigest() != expected:
            raise AssertionError("The committed replay runner differs from the grader ZIP")
        cls.runner = runpy.run_path(str(cls.runner_path))

    def test_changed_archive_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "evidence.zip"
            path.write_bytes(b"original evidence")
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            self.runner["verified_archive"](path, expected)
            path.write_bytes(b"changed evidence")
            with self.assertRaisesRegex(ValueError, "Wrong SHA-256"):
                self.runner["verified_archive"](path, expected)

    def test_unsafe_members_are_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for index, name in enumerate(("../escaped", "/absolute", "directory\\escaped", "link")):
                with self.subTest(name=name):
                    archive = root / f"{index}.zip"
                    member = ZipInfo(name)
                    if name == "link":
                        member.external_attr = (stat.S_IFLNK | 0o777) << 16
                    with ZipFile(archive, "w") as bundle:
                        bundle.writestr(member, b"inert evidence")
                    target = root / f"output-{index}"
                    with self.assertRaisesRegex(ValueError, "Unsafe ZIP member"):
                        self.runner["extract_archive"](archive, target)
                    self.assertFalse(target.exists())
            self.assertFalse((root / "escaped").exists())

    def test_extracts_inert_bytes_and_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / "evidence.zip"
            raw = b"raise RuntimeError('must never execute')\n"
            with ZipFile(archive, "w") as bundle:
                bundle.writestr("suite.py.txt", raw)
            target = root / "extracted"
            self.runner["extract_archive"](archive, target)
            self.assertEqual((target / "suite.py.txt").read_bytes(), raw)

            (target / "suite.py.txt").write_bytes(b"existing evidence")
            with self.assertRaises(FileExistsError):
                self.runner["extract_archive"](archive, target)
            self.assertEqual((target / "suite.py.txt").read_bytes(), b"existing evidence")
