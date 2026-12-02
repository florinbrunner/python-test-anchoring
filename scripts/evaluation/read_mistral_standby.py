"""Write exact terminal standby evidence for independent release review."""

from __future__ import annotations

import argparse
import os
import pwd
import socket
from hashlib import sha256
from pathlib import Path
from typing import Any

from scripts.evaluation import mistral_release
from scripts.evaluation.run_mistral_standby import STAGE, accounting
from scripts.slurm.pilot import COURSE, ordinary
from src.test_anchoring.inference import mistral_replication as original
from src.test_anchoring.inference import mistral_standby as standby
from src.test_anchoring.inference.adapter import read_record, write_once
from src.test_anchoring.inference.evaluation_runtime import BINDING
from src.test_anchoring.inference.manifest import canonical

READBACK = "records/runs/mistral-held-out-ab/standby-readback"


def retain(root: Path, name: str, data: dict[str, Any]) -> dict[str, str]:
    """Allow interrupted readback to resume only with exact already-retained bytes."""
    path = ordinary(root / name, COURSE)
    digest = sha256(canonical(data)).hexdigest()
    if not path.exists():
        write_once(path, canonical(data))
    _, retained_sha = read_record(root, name)
    if retained_sha != digest:
        raise ValueError(f"retained standby readback differs for {name}")
    return {"path": name, "sha256": digest}


def candidate(root: Path) -> dict[str, str]:
    stage, _ = read_record(root, STAGE)
    job = stage["job"]
    standby.validate_job(job)
    row = accounting((job["id"],))[job["id"]]
    manifest, authority = original.authorize(root)
    if authority.get("mistral_standby", {}).get("job_id") != job["id"]:
        raise ValueError("terminal job differs from the cutover authorization")
    amendment = authority.get("mistral_deadline_amendment")
    expires_at = original.INCLUSION if amendment is None else amendment["expires_at"]
    mistral_release._terminal(row, job, stage["approved_go_at"], expires_at=expires_at)
    directory = ordinary(root / READBACK, COURSE)
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    state = ordinary(COURSE / "state", COURSE)
    reserve_name = standby.reservation_name(job["id"])
    result_name = f"mistral-standby-result-{job['id']}.json"
    result, _ = read_record(state, result_name)
    reservation, _ = read_record(state, reserve_name)
    items = {"accounting.json": row, "reservation.json": reservation, "result.json": result}
    refs = {}
    for name, data in items.items():
        path = f"{READBACK}/{name}"
        refs[name] = retain(root, path, data)
    _, binding_sha = read_record(root, BINDING)
    selected = authority["review_timing"]["shards"]
    identity = authority["manifest_sha256"]
    generations: list[dict[str, Any]] = []
    for request in manifest["requests"]:
        if request["shard"] not in selected:
            continue
        location = f"records/runs/{original.COLLECTION}/{identity}/{request['ordinal']:08d}"
        _, attempt_sha = read_record(root, f"{location}/attempt.json")
        _, receipt_sha = read_record(root, f"{location}/receipt.json")
        generations.append(
            {
                "request_id": request["request_id"],
                "directory": location,
                "attempt_sha256": attempt_sha,
                "receipt_sha256": receipt_sha,
            }
        )
    release = {
        "version": 1,
        "evidence_type": "reviewed_mistral_standby_allocation_output_release",
        "allocation": selected,
        "accounting": refs["accounting.json"],
        "reservation": refs["reservation.json"],
        "result": refs["result.json"],
        "binding": {"path": BINDING, "sha256": binding_sha},
        "generations": generations,
    }
    location = f"{READBACK}/candidate-release.json"
    ref = retain(root, location, release)
    mistral_release.verify(root, ref, manifest, authority)
    return ref


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    root = ordinary(p.parse_args().root, COURSE)
    if (
        pwd.getpwuid(os.getuid()).pw_name != "fbrunner3"
        or not socket.gethostname().startswith("login-ice-")
        or root != COURSE / "checkouts" / f"evaluation-{original.RUN_ID}-standby"
        or os.environ.get("SLURM_JOB_ID") is not None
    ):
        raise ValueError("standby readback requires the authenticated PACE owner login")
    ref = candidate(root)
    print(f"Candidate only; independent release review required. {ref['sha256']} {root / ref['path']}")


if __name__ == "__main__":
    main()
