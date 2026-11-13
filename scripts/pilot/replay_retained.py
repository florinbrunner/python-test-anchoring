"""Replay reviewed T006 JSON and raw-byte evidence; never execute stored suites."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

from src.test_anchoring.scoring.artifacts import collect

BUNDLE = "records/pilot/retained-evidence-7003345.tar.gz"
INVENTORY = "records/pilot/retained-evidence-7003345.json"
MAX_BYTES = 8 * 1024 * 1024


def replay(root: Path, reviewed_bundle_sha256: str) -> dict[str, Any]:
    """Materialize exact inert bytes in a fresh directory and join retained records.

    The digest must come from the external exact-evidence review. Neither this
    wrapper nor the archive establishes runner provenance or scientific approval.
    No Python in the archive is imported, parsed, compiled, collected or executed.
    """
    if len(reviewed_bundle_sha256) != 64 or any(
        char not in "0123456789abcdef" for char in reviewed_bundle_sha256
    ):
        raise ValueError("reviewed bundle SHA256 required")
    root = root.resolve()
    for name in (BUNDLE, INVENTORY):
        path = root / name
        if path.is_symlink() or not path.is_file() or path.resolve() != path:
            raise ValueError("ordinary in-repository bundle and inventory required")
    with (root / BUNDLE).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != reviewed_bundle_sha256:
        raise ValueError("bundle size or reviewed identity mismatch")
    with (root / INVENTORY).open("rb") as inventory_stream:
        inventory_raw = inventory_stream.read(MAX_BYTES + 1)
    if len(inventory_raw) > MAX_BYTES:
        raise ValueError("inventory byte bound")
    inventory = json.loads(inventory_raw)
    if inventory["archive_sha256"] != "sha256:" + reviewed_bundle_sha256:
        raise ValueError("inventory refers to another archive")
    expected = inventory["files"]
    if type(expected) is not dict or not 1 <= len(expected) <= 512:
        raise ValueError("bounded inventory required")
    with tempfile.TemporaryDirectory(prefix="team18-pilot-replay-") as temporary:
        destination = Path(temporary)
        seen: set[str] = set()
        total = 0
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
            for member in archive:
                name = member.name
                member_path = PurePosixPath(name)
                if (
                    not member.isfile()
                    or member_path.is_absolute()
                    or member_path.as_posix() != name
                    or ".." in member_path.parts
                    or not name.startswith("records/pilot/")
                    or name in seen
                    or name not in expected
                    or not 0 <= member.size <= MAX_BYTES
                    or len(seen) >= 512
                ):
                    raise ValueError("unexpected, duplicate or nonregular archive member")
                seen.add(name)
                total += member.size
                if total > MAX_BYTES:
                    raise ValueError("expanded evidence byte bound")
                member_stream = archive.extractfile(member)
                if member_stream is None:
                    raise ValueError("missing regular member bytes")
                content = member_stream.read(member.size + 1)
                identity = expected[name]
                if (
                    len(content) != member.size
                    or identity["bytes"] != member.size
                    or identity["sha256"] != "sha256:" + hashlib.sha256(content).hexdigest()
                ):
                    raise ValueError("archive member identity mismatch")
                target = destination / member_path
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as output:
                    output.write(content)
        if seen != set(expected):
            raise ValueError("archive and inventory membership differ")
        return collect(
            destination,
            "records/pilot/scoring/plan.json",
            inventory["reviewed_plan_sha256"].removeprefix("sha256:"),
            "records/pilot/scoring/snapshot-01.json",
            inventory["reviewed_snapshot_sha256"].removeprefix("sha256:"),
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--reviewed-bundle-sha256", required=True)
    args = parser.parse_args()
    result = replay(args.root, args.reviewed_bundle_sha256)
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
