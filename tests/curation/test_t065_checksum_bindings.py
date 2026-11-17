"""Finite public checksum recognition; actual source and runtime bytes stay inert."""

import hashlib
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.curation import development_materials_batch02 as batch
from scripts.curation import validate_development_materials_batch02 as driver
from scripts.quality import verified_remaining_development_finding as verified


class T065ChecksumBindings(unittest.TestCase):
    def test_exact_fields_and_adversarial_findings(self):
        names = [
            f"{driver.RECORDS}/{name}"
            for name in (
                "execution-plan.json",
                "image.json",
                "runtime-host-binding.json",
                "continuation-plan.json",
                "continuation-image.json",
                "continuation-host-binding.json",
                "adoption-replay.json",
                "attempt-01-custody.json",
            )
        ]
        original = driver.original_attempt()
        names += [
            f"{driver.RECORDS}/attempt-01/{name}"
            for name in original["custody"]["files"]
            if name.endswith(".json")
        ]
        names.append(driver.DRIVER)
        accepted = 0
        representatives = []
        for name in names:
            first = None
            for number, text in enumerate(batch.read(name).decode().splitlines(), 1):
                for match in re.finditer(r"(?<![a-z0-9])([0-9a-f]{64}|[0-9a-f]{40})(?![a-z0-9])", text):
                    finding = {
                        "type": "Hex High Entropy String",
                        "line_number": number,
                        "hashed_secret": hashlib.sha1(match[1].encode()).hexdigest(),
                    }
                    if verified(name, finding):
                        accepted += 1
                        first = first or finding
            if first is not None:
                representatives.append((name, first))
        self.assertGreater(accepted, 400)
        self.assertGreaterEqual(len(representatives), 16)
        ordinary = batch.read
        for name, finding in representatives:
            for change in (
                {"type": "Secret Keyword"},
                {"line_number": True},
                {"line_number": 1},
                {"hashed_secret": hashlib.sha1(b"unknown").hexdigest()},
            ):
                self.assertFalse(verified(name, {**finding, **change}), (name, change))
            self.assertFalse(verified("unapproved/" + name, finding))
            if name == driver.DRIVER:
                continue
            raw = ordinary(name)
            for altered in (
                raw + b"\n",
                raw.replace(b'"profile_sha256"', b'"foreign_key"'),
                raw.replace(b'"source_commit"', b'"foreign_key"'),
            ):
                if altered == raw:
                    continue
                with patch.object(
                    batch,
                    "read",
                    side_effect=lambda selected, altered=altered, name=name: (
                        altered if selected == name else ordinary(selected)
                    ),
                ):
                    self.assertFalse(verified(name, finding), name)
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / name
                target.parent.mkdir(parents=True)
                other = root / "copy.json"
                other.write_bytes(raw)
                target.symlink_to(other)
                with patch.object(
                    batch,
                    "read",
                    side_effect=lambda selected, root=root, name=name: (
                        batch.previous.read(selected, root) if selected == name else ordinary(selected)
                    ),
                ):
                    self.assertFalse(verified(name, finding), name)
