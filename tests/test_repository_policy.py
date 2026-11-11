import ast
import hashlib
import io
import itertools
import json
import re
import subprocess
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.quality import (
    ADMISSION_ARCHIVE,
    CURATION_TYPE_FIXTURES,
    DIRECTORY_ARCHIVE,
    FOLLOWUP_ARCHIVE,
    HISTORICAL_SANDBOX_SOURCES,
    HOME_ARCHIVE,
    MANUAL_STATUS_ARCHIVE,
    MBPP226_SOURCE,
    MBPP_ASSET_SHA256,
    MBPP_ASSET_URL,
    MBPP_ASSET_VERSION,
    STORAGE_ARCHIVE,
    historical_sandbox_digests,
    quality_paths,
    sandbox_fixture_digests,
    target_lock_pins,
    verified_admission_archive_finding,
    verified_directory_archive_finding,
    verified_followup_archive_finding,
    verified_home_archive_finding,
    verified_manual_status_finding,
    verified_source_input_finding,
    verified_storage_archive_finding,
)
from scripts.quality import main as quality_main
from scripts.repository_policy import check_branch, owner_for


class QualityInventoryTests(unittest.TestCase):
    def test_manual_status_digest_exemption_refuses_changed_bytes_and_misbindings(self):
        repo = Path(__file__).resolve().parents[1]
        for name in MANUAL_STATUS_ARCHIVE:
            raw = (repo / name).read_bytes()
            import re

            lines = raw.decode().splitlines()
            line, value = next(
                (i, m.group())
                for i, text in enumerate(lines, 1)
                if (m := re.search(r"(?<![0-9a-f])(?:[0-9a-f]{40}|[0-9a-f]{64})(?![0-9a-f])", text))
            )
            entry = {
                "type": "Hex High Entropy String",
                "line_number": line,
                "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
            }
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = root / name
                path.parent.mkdir(parents=True)
                path.write_bytes(raw)
                self.assertTrue(verified_manual_status_finding(name, entry, root))
                for field, changed in (
                    ("line_number", True),
                    ("line_number", len(lines) + 1),
                    ("type", "Secret Keyword"),
                    ("hashed_secret", "wrong"),
                ):
                    self.assertFalse(verified_manual_status_finding(name, {**entry, field: changed}, root))
                self.assertFalse(verified_manual_status_finding("other.txt", entry, root))
                path.write_bytes(raw + b"\n")
                self.assertFalse(verified_manual_status_finding(name, entry, root))
                path.unlink()
                path.symlink_to(repo / name)
                self.assertFalse(verified_manual_status_finding(name, entry, root))

    def test_home_archive_findings_bind_exact_artifacts_fields_and_types(self):
        repository = Path(__file__).resolve().parents[1]
        original = {
            str(path.relative_to(repository)): path.read_bytes()
            for path in (repository / HOME_ARCHIVE).iterdir()
            if path.name != "SHA256SUMS"
        }

        def candidates(text: str) -> list[dict[str, Any]]:
            entries = []
            for line_number, line in enumerate(text.splitlines(), 1):
                match = re.fullmatch(r'\s*"[^"\n]+": "([0-9a-f]{40}|[0-9a-f]{64})",?', line)
                if match:
                    entries.append(
                        {
                            "type": "Hex High Entropy String",
                            "hashed_secret": hashlib.sha1(match[1].encode()).hexdigest(),
                            "line_number": line_number,
                        }
                    )
            return entries

        for leaf, count in (("report.json", 27), ("observation.json", 14)):
            name = f"{HOME_ARCHIVE}/{leaf}"
            entries = candidates(original[name].decode())
            self.assertEqual(len(entries), count)
            for entry in entries:
                with self.subTest(leaf=leaf, line=entry["line_number"]):
                    self.assertTrue(verified_home_archive_finding(name, entry, repository))
                    for changed in (
                        {**entry, "type": "Base64 High Entropy String"},
                        {**entry, "hashed_secret": hashlib.sha1(b"unknown candidate").hexdigest()},
                        {**entry, "line_number": 1},
                        {**entry, "line_number": True},
                    ):
                        self.assertFalse(verified_home_archive_finding(name, changed, repository))
                    self.assertFalse(verified_home_archive_finding("elsewhere/" + leaf, entry, repository))
                    self.assertFalse(
                        verified_home_archive_finding(f"{HOME_ARCHIVE}/pace_home.py.txt", entry, repository)
                    )

        report_name = f"{HOME_ARCHIVE}/report.json"
        observation_name = f"{HOME_ARCHIVE}/observation.json"
        helpers = json.loads(original[report_name])["helper_sha256"]
        cases = [
            "report-tampered",
            "report-symlink",
            "observation-symlink",
            "parent-symlink",
            "oversized-observation",
            "wrong-report-size",
            "bool-report-size",
            "wrong-report-name",
            "wrong-report-hash",
            "wrong-commit",
            "wrong-helper-digest",
            "wrong-snapshot-size",
            "bool-snapshot-size",
            "wrong-git-path",
            "wrong-snapshot-path",
            "missing-helper",
            "extra-helper",
            "wrong-helper-hash",
            "misplaced-field",
            "extra-occurrence",
            "duplicate-key",
            "nonfinite-json",
            "compact-json",
            "unrelated-entropy",
        ]
        cases += [f"snapshot-tampered:{helper}" for helper in helpers]
        cases += [f"snapshot-symlink:{helper}" for helper in helpers]
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                for name, raw in original.items():
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(raw)
                path = root / observation_name
                record = json.loads(path.read_bytes())
                provenance = record["provenance"]
                if case == "report-tampered":
                    with (root / report_name).open("ab") as stream:
                        stream.write(b" ")
                elif case in {"report-symlink", "observation-symlink", "parent-symlink"} or case.startswith(
                    "snapshot-symlink:"
                ):
                    target = (
                        root / HOME_ARCHIVE
                        if case == "parent-symlink"
                        else root
                        / HOME_ARCHIVE
                        / (
                            "report.json"
                            if case == "report-symlink"
                            else "observation.json"
                            if case == "observation-symlink"
                            else case.split(":", 1)[1] + ".txt"
                        )
                    )
                    alternate = root / "retained-copy"
                    target.rename(alternate)
                    target.symlink_to(alternate, target_is_directory=case == "parent-symlink")
                elif case.startswith("snapshot-tampered:"):
                    with (root / HOME_ARCHIVE / (case.split(":", 1)[1] + ".txt")).open("ab") as stream:
                        stream.write(b" ")
                elif case in {"wrong-report-size", "bool-report-size"}:
                    provenance["report_bytes"] = True if case == "bool-report-size" else 1
                elif case == "wrong-report-name":
                    provenance["report_file"] = "other.json"
                elif case in {"wrong-report-hash", "wrong-commit", "wrong-helper-digest"}:
                    field = {
                        "wrong-report-hash": "report_sha256",
                        "wrong-commit": "helper_commit",
                        "wrong-helper-digest": "helper_digest_sha256",
                    }[case]
                    provenance[field] = hashlib.sha256(b"other").hexdigest()
                elif case in {"wrong-snapshot-size", "bool-snapshot-size"}:
                    provenance["helper_snapshots"]["__init__.py"]["bytes"] = (
                        True if case == "bool-snapshot-size" else 1
                    )
                elif case == "wrong-git-path":
                    provenance["helper_snapshots"]["__init__.py"]["git_path"] = "elsewhere.py"
                elif case == "wrong-snapshot-path":
                    provenance["helper_snapshots"]["__init__.py"]["snapshot"] = "elsewhere.txt"
                elif case == "missing-helper":
                    del provenance["helper_snapshots"]["__init__.py"]
                elif case == "extra-helper":
                    provenance["helper_snapshots"]["extra.py"] = {}
                elif case == "wrong-helper-hash":
                    provenance["helper_snapshots"]["__init__.py"]["sha256"] = hashlib.sha256(
                        b"other"
                    ).hexdigest()
                elif case == "misplaced-field":
                    record["report_sha256"] = provenance.pop("report_sha256")
                elif case == "extra-occurrence":
                    record["unrelated"] = provenance["report_sha256"]
                elif case == "nonfinite-json":
                    record["unrelated"] = float("nan")
                elif case == "unrelated-entropy":
                    record["unrelated"] = hashlib.sha256(b"unverified candidate").hexdigest()
                text = json.dumps(record, indent=None if case == "compact-json" else 2) + "\n"
                if case == "duplicate-key":
                    text = text.replace('  "version": 1,', '  "version": 0,\n  "version": 1,', 1)
                if case == "oversized-observation":
                    text += " " * 1_000_001
                path.write_text(text)
                entries = (
                    candidates(text)
                    if case != "compact-json"
                    else candidates(original[observation_name].decode())
                )
                entry = entries[-1] if case == "unrelated-entropy" else entries[0]
                self.assertFalse(verified_home_archive_finding(observation_name, entry, root))

    def test_directory_archive_findings_bind_exact_artifacts_fields_and_types(self):
        repository = Path(__file__).resolve().parents[1]
        original = {
            str(path.relative_to(repository)): path.read_bytes()
            for path in (repository / DIRECTORY_ARCHIVE).iterdir()
            if path.name != "SHA256SUMS"
        }

        def candidates(text: str, filenames: bool = False) -> list[dict[str, Any]]:
            entries = []
            for line_number, line in enumerate(text.splitlines(), 1):
                match = re.fullmatch(r'\s*"[^"\n]+": "([0-9a-f]{40}|[0-9a-f]{64})",?', line)
                if match:
                    value, kind = match[1], "Hex High Entropy String"
                elif filenames and line_number in (1671, 2504, 3323, 3329, 3335, 3350):
                    value = json.loads("{" + line.strip().rstrip(",") + "}")["path"]
                    kind = "Base64 High Entropy String"
                else:
                    continue
                entries.append(
                    {
                        "type": kind,
                        "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
                        "line_number": line_number,
                    }
                )
            return entries

        for leaf in ("report.json", "observation.json"):
            name = f"{DIRECTORY_ARCHIVE}/{leaf}"
            entries = candidates(original[name].decode(), leaf == "report.json")
            self.assertEqual(len(entries), 23 if leaf == "report.json" else 13)
            for entry in entries:
                with self.subTest(leaf=leaf, line=entry["line_number"]):
                    self.assertTrue(verified_directory_archive_finding(name, entry, repository))
                    for changed in (
                        {**entry, "type": "Other Secret Type"},
                        {
                            **entry,
                            "type": "Base64 High Entropy String"
                            if entry["type"] == "Hex High Entropy String"
                            else "Hex High Entropy String",
                        },
                        {**entry, "hashed_secret": hashlib.sha1(b"unknown candidate").hexdigest()},
                        {**entry, "line_number": entry["line_number"] + 1},
                        {**entry, "line_number": 1},
                        {**entry, "line_number": True},
                    ):
                        self.assertFalse(verified_directory_archive_finding(name, changed, repository))
                    self.assertFalse(
                        verified_directory_archive_finding("elsewhere/" + leaf, entry, repository)
                    )

        # Even benign paths in the pinned report have no general metadata exemption.
        report_name = f"{DIRECTORY_ARCHIVE}/report.json"
        lines = original[report_name].decode().splitlines()
        for line_number, line in enumerate(lines, 1):
            if '"path":' in line and line_number not in (1671, 2504, 3323, 3329, 3335, 3350):
                value = json.loads("{" + line.strip().rstrip(",") + "}")["path"]
                entry = {
                    "type": "Base64 High Entropy String",
                    "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
                    "line_number": line_number,
                }
                self.assertFalse(verified_directory_archive_finding(report_name, entry, repository))
                break

        cases = [
            "report-tampered",
            "metadata-path-changed",
            "metadata-path-moved",
            "metadata-path-repeated",
            "report-symlink",
            "observation-symlink",
            "parent-symlink",
            "oversized-observation",
            "wrong-report-size",
            "bool-report-size",
            "wrong-report-name",
            "wrong-report-hash",
            "wrong-commit",
            "wrong-snapshot-size",
            "bool-snapshot-size",
            "wrong-git-path",
            "wrong-snapshot-path",
            "missing-helper",
            "extra-helper",
            "wrong-helper-hash",
            "misplaced-field",
            "extra-occurrence",
            "duplicate-key",
            "nonfinite-json",
            "compact-json",
            "unrelated-entropy",
        ]
        helpers = json.loads(original[report_name])["helper_sha256"]
        cases += [f"snapshot-tampered:{helper}" for helper in helpers]
        cases += [f"snapshot-symlink:{helper}" for helper in helpers]
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                for name, raw in original.items():
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(raw)
                name = f"{DIRECTORY_ARCHIVE}/observation.json"
                path = root / name
                record = json.loads(path.read_bytes())
                provenance = record["provenance"]
                if case == "report-tampered":
                    with (root / report_name).open("ab") as stream:
                        stream.write(b" ")
                elif case.startswith("metadata-path-"):
                    report = json.loads(original[report_name])
                    selected = report["metadata"]["directories"][1]["examples"]["checkpoint"][1]
                    if case == "metadata-path-changed":
                        selected["path"] += "unverified"
                    elif case == "metadata-path-moved":
                        selected["unrelated"] = selected.pop("path")
                    else:
                        report["unrelated"] = selected["path"]
                    (root / report_name).write_text(json.dumps(report, indent=2) + "\n")
                elif case in {"report-symlink", "observation-symlink", "parent-symlink"} or case.startswith(
                    "snapshot-symlink:"
                ):
                    target = (
                        root / DIRECTORY_ARCHIVE
                        if case == "parent-symlink"
                        else root
                        / DIRECTORY_ARCHIVE
                        / (
                            "report.json"
                            if case == "report-symlink"
                            else "observation.json"
                            if case == "observation-symlink"
                            else case.split(":", 1)[1] + ".txt"
                        )
                    )
                    alternate = root / "retained-copy"
                    target.rename(alternate)
                    target.symlink_to(alternate, target_is_directory=case == "parent-symlink")
                elif case.startswith("snapshot-tampered:"):
                    with (root / DIRECTORY_ARCHIVE / (case.split(":", 1)[1] + ".txt")).open("ab") as stream:
                        stream.write(b" ")
                elif case in {"wrong-report-size", "bool-report-size"}:
                    provenance["report_bytes"] = True if case == "bool-report-size" else 1
                elif case == "wrong-report-name":
                    provenance["report_file"] = "other.json"
                elif case == "wrong-report-hash":
                    provenance["report_sha256"] = hashlib.sha256(b"other report").hexdigest()
                elif case == "wrong-commit":
                    provenance["helper_commit"] = hashlib.sha1(b"other commit").hexdigest()
                elif case in {"wrong-snapshot-size", "bool-snapshot-size"}:
                    provenance["helper_snapshots"]["__init__.py"]["bytes"] = (
                        True if case == "bool-snapshot-size" else 1
                    )
                elif case == "wrong-git-path":
                    provenance["helper_snapshots"]["__init__.py"]["git_path"] = "elsewhere.py"
                elif case == "wrong-snapshot-path":
                    provenance["helper_snapshots"]["__init__.py"]["snapshot"] = "elsewhere.txt"
                elif case == "missing-helper":
                    del provenance["helper_snapshots"]["__init__.py"]
                elif case == "extra-helper":
                    provenance["helper_snapshots"]["extra.py"] = {}
                elif case == "wrong-helper-hash":
                    provenance["helper_snapshots"]["__init__.py"]["sha256"] = hashlib.sha256(
                        b"other"
                    ).hexdigest()
                elif case == "misplaced-field":
                    record["report_sha256"] = provenance.pop("report_sha256")
                elif case == "extra-occurrence":
                    record["unrelated"] = provenance["report_sha256"]
                elif case == "nonfinite-json":
                    record["unrelated"] = float("nan")
                elif case == "unrelated-entropy":
                    record["unrelated"] = hashlib.sha256(b"unverified candidate").hexdigest()
                text = json.dumps(record, indent=None if case == "compact-json" else 2) + "\n"
                if case == "duplicate-key":
                    text = text.replace('  "version": 1,', '  "version": 0,\n  "version": 1,', 1)
                if case == "oversized-observation":
                    text += " " * 1_000_001
                path.write_text(text)
                entries = candidates(text) if case != "compact-json" else candidates(original[name].decode())
                entry = entries[-1] if case == "unrelated-entropy" else entries[0]
                self.assertFalse(verified_directory_archive_finding(name, entry, root))

    def test_storage_archive_checksums_are_bound_to_exact_fields_and_bytes(self):
        repository = Path(__file__).resolve().parents[1]
        original = {
            str(path.relative_to(repository)): path.read_bytes()
            for path in (repository / STORAGE_ARCHIVE).iterdir()
            if path.name != "SHA256SUMS"
        }

        def candidates(text: str) -> list[dict[str, Any]]:
            entries = []
            for line_number, line in enumerate(text.splitlines(), 1):
                match = re.fullmatch(r'\s*"[^"\n]+": "(?:sha256:)?([0-9a-f]{40}|[0-9a-f]{64})",?', line)
                if match:
                    entries.append(
                        {
                            "type": "Hex High Entropy String",
                            "hashed_secret": hashlib.sha1(match[1].encode()).hexdigest(),
                            "line_number": line_number,
                        }
                    )
            return entries

        for leaf in ("report.json", "observation.json"):
            name = f"{STORAGE_ARCHIVE}/{leaf}"
            entries = candidates(original[name].decode())
            self.assertEqual(len(entries), 16 if leaf == "report.json" else 11)
            for entry in entries:
                with self.subTest(leaf=leaf, line=entry["line_number"]):
                    self.assertTrue(verified_storage_archive_finding(name, entry, repository))
                    for changed in (
                        {**entry, "type": "Other Secret Type"},
                        {**entry, "hashed_secret": hashlib.sha1(b"not this digest").hexdigest()},
                        {**entry, "line_number": entry["line_number"] + 1},
                        {**entry, "line_number": 1},
                        {**entry, "line_number": True},
                    ):
                        self.assertFalse(verified_storage_archive_finding(name, changed, repository))
                    self.assertFalse(verified_storage_archive_finding("elsewhere/" + leaf, entry, repository))

        cases = [
            "report-tampered",
            "report-symlink",
            "observation-symlink",
            "oversized-observation",
            "wrong-report-size",
            "bool-report-size",
            "wrong-report-name",
            "wrong-report-hash",
            "wrong-commit",
            "wrong-snapshot-size",
            "bool-snapshot-size",
            "wrong-git-path",
            "wrong-snapshot-path",
            "missing-helper",
            "extra-helper",
            "wrong-helper-hash",
            "misplaced-field",
            "extra-occurrence",
            "duplicate-key",
            "compact-json",
            "parent-symlink",
        ]
        helpers = json.loads(original[f"{STORAGE_ARCHIVE}/report.json"])["helper_sha256"]
        cases += [f"snapshot-tampered:{helper}" for helper in helpers]
        cases += [f"snapshot-symlink:{helper}" for helper in helpers]
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                for name, raw in original.items():
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(raw)
                name = f"{STORAGE_ARCHIVE}/observation.json"
                path = root / name
                record = json.loads(path.read_bytes())
                provenance = record["provenance"]
                if case == "report-tampered":
                    with (root / STORAGE_ARCHIVE / "report.json").open("ab") as stream:
                        stream.write(b" ")
                elif case in {"report-symlink", "observation-symlink", "parent-symlink"} or case.startswith(
                    "snapshot-symlink:"
                ):
                    target = (
                        root / STORAGE_ARCHIVE
                        if case == "parent-symlink"
                        else root
                        / STORAGE_ARCHIVE
                        / (
                            "report.json"
                            if case == "report-symlink"
                            else "observation.json"
                            if case == "observation-symlink"
                            else case.split(":", 1)[1] + ".txt"
                        )
                    )
                    alternate = root / "retained-copy"
                    target.rename(alternate)
                    target.symlink_to(alternate, target_is_directory=case == "parent-symlink")
                elif case.startswith("snapshot-tampered:"):
                    with (root / STORAGE_ARCHIVE / (case.split(":", 1)[1] + ".txt")).open("ab") as stream:
                        stream.write(b" ")
                elif case in {"wrong-report-size", "bool-report-size"}:
                    provenance["report_bytes"] = True if case == "bool-report-size" else 1
                elif case == "wrong-report-name":
                    provenance["report_file"] = "other.json"
                elif case == "wrong-report-hash":
                    provenance["report_sha256"] = hashlib.sha256(b"other").hexdigest()
                elif case == "wrong-commit":
                    provenance["helper_commit"] = hashlib.sha1(b"other").hexdigest()
                elif case in {"wrong-snapshot-size", "bool-snapshot-size"}:
                    provenance["helper_snapshots"]["__init__.py"]["bytes"] = (
                        True if case == "bool-snapshot-size" else 1
                    )
                elif case == "wrong-git-path":
                    provenance["helper_snapshots"]["__init__.py"]["git_path"] = "elsewhere.py"
                elif case == "wrong-snapshot-path":
                    provenance["helper_snapshots"]["__init__.py"]["snapshot"] = "elsewhere.txt"
                elif case == "missing-helper":
                    del provenance["helper_snapshots"]["__init__.py"]
                elif case == "extra-helper":
                    provenance["helper_snapshots"]["extra.py"] = {}
                elif case == "wrong-helper-hash":
                    provenance["helper_snapshots"]["__init__.py"]["sha256"] = hashlib.sha256(
                        b"other"
                    ).hexdigest()
                elif case == "misplaced-field":
                    record["report_sha256"] = provenance.pop("report_sha256")
                elif case == "extra-occurrence":
                    record["unrelated"] = provenance["report_sha256"]
                text = json.dumps(record, indent=None if case == "compact-json" else 2) + "\n"
                if case == "duplicate-key":
                    text = text.replace('  "version": 1,', '  "version": 0,\n  "version": 1,', 1)
                if case == "oversized-observation":
                    text += " " * 1_000_001
                path.write_text(text)
                entry = (
                    candidates(text)[0] if case != "compact-json" else candidates(original[name].decode())[0]
                )
                self.assertFalse(verified_storage_archive_finding(name, entry, root))

    def test_followup_archive_checksums_are_bound_to_exact_fields_and_bytes(self):
        repository = Path(__file__).resolve().parents[1]
        original = {
            str(path.relative_to(repository)): path.read_bytes()
            for path in (repository / FOLLOWUP_ARCHIVE).iterdir()
            if path.name != "SHA256SUMS"
        }

        def candidates(text: str) -> list[dict[str, Any]]:
            entries = []
            for line_number, line in enumerate(text.splitlines(), 1):
                match = re.fullmatch(r'\s*"[^"\n]+": "(?:sha256:)?([0-9a-f]{40}|[0-9a-f]{64})",?', line)
                if match:
                    entries.append(
                        {
                            "type": "Hex High Entropy String",
                            "hashed_secret": hashlib.sha1(match[1].encode()).hexdigest(),
                            "line_number": line_number,
                        }
                    )
            return entries

        for leaf in ("report.json", "observation.json"):
            name = f"{FOLLOWUP_ARCHIVE}/{leaf}"
            entries = candidates(original[name].decode())
            self.assertEqual(len(entries), 16 if leaf == "report.json" else 10)
            for entry in entries:
                with self.subTest(leaf=leaf, line=entry["line_number"]):
                    self.assertTrue(verified_followup_archive_finding(name, entry, repository))
                    for changed in (
                        {**entry, "type": "Other Secret Type"},
                        {**entry, "hashed_secret": hashlib.sha1(b"not this digest").hexdigest()},
                        {**entry, "line_number": 1},
                        {**entry, "line_number": True},
                    ):
                        self.assertFalse(verified_followup_archive_finding(name, changed, repository))
                    self.assertFalse(
                        verified_followup_archive_finding("elsewhere/" + leaf, entry, repository)
                    )

        cases = [
            "report-tampered",
            "report-symlink",
            "wrong-report-size",
            "bool-report-size",
            "wrong-report-name",
            "wrong-report-hash",
            "wrong-commit",
            "wrong-transcript-hash",
            "wrong-transcript-size",
            "wrong-snapshot-size",
            "wrong-snapshot-path",
            "missing-helper",
            "extra-helper",
            "wrong-helper-hash",
            "misplaced-field",
            "extra-occurrence",
            "duplicate-key",
            "compact-json",
            "parent-symlink",
        ]
        helpers = json.loads(original[f"{FOLLOWUP_ARCHIVE}/report.json"])["helper_sha256"]
        cases += [f"snapshot-tampered:{helper}" for helper in helpers]
        cases += [f"snapshot-symlink:{helper}" for helper in helpers]
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                for name, raw in original.items():
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(raw)
                name = f"{FOLLOWUP_ARCHIVE}/observation.json"
                path = root / name
                record = json.loads(path.read_bytes())
                provenance = record["provenance"]
                if case == "report-tampered":
                    with (root / FOLLOWUP_ARCHIVE / "report.json").open("ab") as stream:
                        stream.write(b" ")
                elif case in {"report-symlink", "parent-symlink"} or case.startswith("snapshot-symlink:"):
                    target = (
                        root / FOLLOWUP_ARCHIVE
                        if case == "parent-symlink"
                        else root
                        / FOLLOWUP_ARCHIVE
                        / ("report.json" if case == "report-symlink" else case.split(":", 1)[1] + ".txt")
                    )
                    alternate = root / "retained-copy"
                    target.rename(alternate)
                    target.symlink_to(alternate, target_is_directory=case == "parent-symlink")
                elif case.startswith("snapshot-tampered:"):
                    with (root / FOLLOWUP_ARCHIVE / (case.split(":", 1)[1] + ".txt")).open("ab") as stream:
                        stream.write(b" ")
                elif case in {"wrong-report-size", "bool-report-size"}:
                    provenance["report_bytes"] = True if case == "bool-report-size" else 1
                elif case == "wrong-report-name":
                    provenance["report_file"] = "other.json"
                elif case == "wrong-report-hash":
                    provenance["report_sha256"] = hashlib.sha256(b"other").hexdigest()
                elif case == "wrong-commit":
                    provenance["helper_commit"] = hashlib.sha1(b"other").hexdigest()
                elif case == "wrong-transcript-hash":
                    provenance["terminal_transcript_sha256"] = hashlib.sha256(b"other transcript").hexdigest()
                elif case == "wrong-transcript-size":
                    provenance["terminal_transcript_bytes"] = 1
                elif case == "wrong-snapshot-size":
                    provenance["helper_snapshots"]["__init__.py"]["bytes"] = True
                elif case == "wrong-snapshot-path":
                    provenance["helper_snapshots"]["__init__.py"]["snapshot"] = "elsewhere.txt"
                elif case == "missing-helper":
                    del provenance["helper_snapshots"]["__init__.py"]
                elif case == "extra-helper":
                    provenance["helper_snapshots"]["extra.py"] = {}
                elif case == "wrong-helper-hash":
                    provenance["helper_snapshots"]["__init__.py"]["sha256"] = hashlib.sha256(
                        b"other"
                    ).hexdigest()
                elif case == "misplaced-field":
                    record["report_sha256"] = provenance.pop("report_sha256")
                elif case == "extra-occurrence":
                    record["unrelated"] = provenance["report_sha256"]
                text = json.dumps(record, indent=None if case == "compact-json" else 2) + "\n"
                if case == "duplicate-key":
                    text = text.replace('  "version": 1,', '  "version": 0,\n  "version": 1,', 1)
                path.write_text(text)
                entry = (
                    candidates(text)[0] if case != "compact-json" else candidates(original[name].decode())[0]
                )
                self.assertFalse(verified_followup_archive_finding(name, entry, root))

    def test_admission_archive_checksums_bind_exact_artifacts_fields_and_lines(self):
        repository = Path(__file__).resolve().parents[1]
        files = [
            f"{ADMISSION_ARCHIVE}/{leaf}"
            for leaf in (
                "report.json",
                "observation.json",
                "derivation.json",
                "pace_admission.py.txt",
                "pace_admission_validation.py.txt",
                "pace_preflight.py.txt",
            )
        ] + ["scripts/slurm/pace_admission.py", "scripts/slurm/pace_admission_validation.py"]
        original = {name: (repository / name).read_bytes() for name in files}

        def finding(text: str, key: str) -> dict[str, Any]:
            line, value = next(
                (index, json.loads("{" + content.strip().rstrip(",") + "}")[key])
                for index, content in enumerate(text.splitlines(), 1)
                if re.fullmatch(rf'\s*"{key}": "[0-9a-f]+",?', content)
            )
            return {
                "type": "Hex High Entropy String",
                "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
                "line_number": line,
            }

        cases = (
            "report",
            "observation",
            "derivation",
            "wrong-path",
            "wrong-detector",
            "wrong-fingerprint",
            "wrong-line",
            "bool-line",
            "tampered-report",
            "tampered-snapshot",
            "snapshot-symlink",
            "tampered-parser",
            "tampered-validator",
            "arbitrary-parser-path",
            "wrong-value",
            "wrong-commit",
            "misplaced-field",
            "extra-occurrence",
            "duplicate-key",
            "compact-json",
        )
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for relative, raw in original.items():
                    path = root / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(raw)
                leaf = "report.json" if case == "report" else "observation.json"
                if case in {"derivation", "tampered-parser", "tampered-validator", "arbitrary-parser-path"}:
                    leaf = "derivation.json"
                name = f"{ADMISSION_ARCHIVE}/{leaf}"
                path = root / name
                record = json.loads(path.read_bytes())
                key = (
                    "payload_sha256"
                    if leaf == "report.json"
                    else "sha256"
                    if leaf == "derivation.json"
                    else "report_sha256"
                )
                if case == "tampered-report":
                    with (root / ADMISSION_ARCHIVE / "report.json").open("ab") as stream:
                        stream.write(b" ")
                elif case == "tampered-snapshot":
                    with (root / ADMISSION_ARCHIVE / "pace_admission.py.txt").open("ab") as stream:
                        stream.write(b"changed")
                elif case == "snapshot-symlink":
                    snapshot = root / ADMISSION_ARCHIVE / "pace_admission.py.txt"
                    copy = root / "copy.txt"
                    copy.write_bytes(snapshot.read_bytes())
                    snapshot.unlink()
                    snapshot.symlink_to(copy)
                elif case in {"tampered-parser", "tampered-validator"}:
                    source = (
                        "pace_admission.py" if case == "tampered-parser" else "pace_admission_validation.py"
                    )
                    with (root / "scripts/slurm" / source).open("ab") as stream:
                        stream.write(b"changed")
                elif case == "arbitrary-parser-path":
                    record["parser"]["path"] = "scripts/slurm/elsewhere.py"
                elif case == "wrong-value":
                    record["provenance"]["report_sha256"] = hashlib.sha256(b"unverified bytes").hexdigest()
                elif case == "wrong-commit":
                    key = "helper_commit"
                    record["provenance"][key] = hashlib.sha1(b"unreviewed revision").hexdigest()
                elif case == "misplaced-field":
                    record["report_sha256"] = record["provenance"].pop("report_sha256")
                elif case == "extra-occurrence":
                    record["unrelated"] = record["provenance"]["report_sha256"]
                text = json.dumps(record, indent=None if case == "compact-json" else 2) + "\n"
                if case == "duplicate-key":
                    text = text.replace('  "version": 1,', '  "version": 0,\n  "version": 1,', 1)
                if case != "compact-json":
                    entry = finding(text, key)
                else:
                    entry = finding(original[name].decode(), key)
                path.write_text(text)
                if case == "wrong-path":
                    name = name.replace("2026-11-08-admission-report", "unreviewed-admission-report")
                elif case == "wrong-detector":
                    entry["type"] = "Other Secret Type"
                elif case == "wrong-fingerprint":
                    entry["hashed_secret"] = hashlib.sha1(b"unknown candidate").hexdigest()
                elif case == "wrong-line":
                    entry["line_number"] += 1
                elif case == "bool-line":
                    entry["line_number"] = True
                accepted = case in {"report", "observation", "derivation"}
                self.assertEqual(verified_admission_archive_finding(name, entry, root), accepted)
                if accepted:
                    for index, line in enumerate(text.splitlines(), 1):
                        match = re.fullmatch(
                            r'\s*"(?:[a-z_]*sha256|helper_commit)": "([0-9a-f]{40}|[0-9a-f]{64})",?', line
                        )
                        if match:
                            candidate = {
                                "type": "Hex High Entropy String",
                                "hashed_secret": hashlib.sha1(match[1].encode()).hexdigest(),
                                "line_number": index,
                            }
                            self.assertTrue(
                                verified_admission_archive_finding(name, candidate, root), (case, index)
                            )
                if case == "observation":
                    (root / "records/source-hashes.json").write_text("{}")
                    (root / "config").mkdir()
                    (root / "config/models.json").write_text('{"approved_models": {}}')
                    with (
                        patch("scripts.quality.ROOT", root),
                        patch("scripts.quality.quality_paths", return_value=[name]),
                        patch("scripts.quality.run"),
                        patch(
                            "scripts.quality.subprocess.check_output",
                            return_value=json.dumps({"results": {name: [entry]}}).encode(),
                        ),
                        patch("sys.argv", ["quality.py", "check"]),
                    ):
                        quality_main()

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
                self.assertTrue(verified_batch03_finding(name, entry, ROOT, expected), location)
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
