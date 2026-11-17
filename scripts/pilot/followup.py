"""Prepare one separately approved amended-prompt development run; never submit locally."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import json
import re
import subprocess
import tarfile
from pathlib import Path
from typing import Any

from scripts.slurm import pilot
from src.test_anchoring.inference.adapter import read_record, write_once
from src.test_anchoring.inference.manifest import canonical

# The source inventory and owner decision bind the exact shared record from this commit.
PROMPT_SHA = hashlib.sha256(
    (Path(__file__).resolve().parents[2] / "prompts/standard-v1.json").read_bytes()
).hexdigest()
APPROVAL = "records/pilot/owner-run-approval.json"
SOURCE_MEMBERS = (
    "config/models.json",
    "config/research.json",
    "prompts/standard-v1.json",
    "requirements/inference.txt",
    "scripts/pilot/__init__.py",
    "scripts/pilot/followup.py",
    "scripts/pilot/one_task.py",
    "scripts/pilot/one_task.sbatch",
    "scripts/slurm/__init__.py",
    "scripts/slurm/pilot.py",
    "src/test_anchoring/inference/__init__.py",
    "src/test_anchoring/inference/adapter.py",
    "src/test_anchoring/inference/manifest.py",
    "src/test_anchoring/inference/secondary.py",
    "src/test_anchoring/inference/vllm_backend.py",
)
ENVELOPE_MEMBERS = (*SOURCE_MEMBERS, "src/test_anchoring/inference/response_envelope.py")
INFERENCE_PYTHON = "/home/hice1/fbrunner3/python-test-anchoring/setup-43838b0c-e985-46aa-a423-e0c4e4b83b94/inference/bin/python"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def response_policy() -> dict[str, str]:
    """The approved prospective rule; the actual manifest is frozen only on PACE."""
    from src.test_anchoring.inference.response_envelope import POLICY, PROPOSAL

    return {"policy_id": POLICY, "proposal_sha256": PROPOSAL}


def scope(root: Path, input_dir: Path) -> dict[str, Any]:
    """Validate actual prepared bytes; this establishes binding, not human authorship."""
    inputs, inputs_sha = read_record(input_dir, "inputs.json")
    from .one_task import scope_layout

    task_ids, pairs, expected_requests = scope_layout(inputs)
    if input_dir.resolve() != root.resolve() / "public-inputs":
        raise ValueError("Follow-up inputs must be in the bound source package")
    inventory, inventory_sha = read_record(root, "source-files.json")
    prospective = "response_policy" in inputs
    if prospective and inputs["response_policy"] != response_policy():
        raise ValueError("Unapproved prospective response policy")
    members = ENVELOPE_MEMBERS if prospective else SOURCE_MEMBERS
    if set(inventory) != set(members):
        raise ValueError("Incomplete follow-up source inventory")
    for name, expected in inventory.items():
        path = pilot.ordinary(root / name, root)
        if not path.is_file() or sha(path.read_bytes()) != expected:
            raise ValueError(f"Reviewed source changed: {name}")
    prompt, prompt_sha = read_record(root, "prompts/standard-v1.json")
    commit = (root / "SOURCE_COMMIT").read_text().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected reviewed source commit")
    if (
        prompt_sha != PROMPT_SHA
        or inputs["instructions"] != prompt
        or inputs["expected_requests"] != expected_requests
        or inputs["gpu_budget_seconds"] != 3600
        or not re.fullmatch(r"team18-pilot-[a-f0-9]{12}", inputs["run_id"])
        or [(b["condition"], b["bundle"]["task_id"]) for b in inputs["bundles"]] != pairs
    ):
        raise ValueError("Follow-up differs from the reviewed amended-prompt development scope")
    expected = {
        "version": 1,
        "purpose": "amended-prompt-development",
        "approved": False,
        "decision_source": "",
        "source_commit": commit,
        "source_inventory_sha256": inventory_sha,
        "inputs_sha256": inputs_sha,
        "run_id": inputs["run_id"],
        "prompt_sha256": PROMPT_SHA,
        "gpu_budget_seconds": 3600,
        "historical_gpu_seconds": 412,
        "task_ids": task_ids,
        "conditions": ["A", "B"],
        "seeds": [11, 22, 33],
        "expected_requests": expected_requests,
    }
    if prospective:
        expected.update(
            purpose="prospective-envelope-development",
            response_policy=response_policy(),
            response_policy_scope="all_requests_conditions_seeds_models",
            historical_gpu_seconds=705,
            historical_usage={"initial": 412, "job_7076654": 293},
            budget_basis="additional inclusive reservation; no refund or whole-project balance claim",
        )
    if inputs.get("material_batch") == "development-small-batch-01":
        if not prospective:
            raise ValueError("Fixed batch requires the prospective response policy")
        expected.update(
            purpose="fixed-small-batch-development",
            material_batch="development-small-batch-01",
            review_route="default_two_humans",
            budget_basis="One proposed additional inclusive 3600-GPU-second allocation; charge setup, idle time and failures in full. No owner budget approval or whole-project balance claim.",
        )
        expected.pop("historical_gpu_seconds", None)
        expected.pop("historical_usage", None)
    return expected


def approved_scope(root: Path, input_dir: Path) -> dict[str, Any]:
    expected = scope(root, input_dir)
    if expected.get("material_batch") == "development-small-batch-01":
        from .one_task import require_small_batch_reviews

        inputs, _ = read_record(input_dir, "inputs.json")
        require_small_batch_reviews(inputs)
    approval, _ = read_record(root, APPROVAL)
    source = approval.get("decision_source") if isinstance(approval, dict) else None
    if not isinstance(source, str) or not source.startswith(("https://github.com/", "codex://threads/")):
        raise ValueError("An explicit human decision source is required")
    expected.update(approved=True, decision_source=source)
    if approval != expected or approval.get("approved") is not True:
        raise ValueError("Missing affirmative exact-source/input human run approval")
    return approval


def state_directory(root: Path, input_dir: Path) -> Path:
    approved = approved_scope(root, input_dir)
    return pilot.ordinary(pilot.COURSE / "state" / ("development-" + approved["run_id"]), pilot.COURSE)


def prepare_package(
    root: Path,
    upstream: Path,
    environment: Path,
    output: Path,
    *,
    response_envelope: bool = False,
    run_id: str | None = None,
    fixed_small_batch: bool = False,
) -> dict[str, Any]:
    """Committed source and public bundles only; outputs contain no activation record."""
    from .one_task import prepare

    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=root):
        raise ValueError("Commit reviewed source before preparing a package")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    output.mkdir()
    staged = output / "source"
    staged.mkdir()
    inventory = {}
    for name in ENVELOPE_MEMBERS if response_envelope else SOURCE_MEMBERS:
        raw = subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=root)
        target = staged / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_once(target, raw)
        inventory[name] = sha(raw)
    write_once(staged / "SOURCE_COMMIT", (commit + "\n").encode())
    write_once(staged / "source-files.json", canonical(inventory))
    inputs = prepare(
        root,
        upstream,
        environment,
        staged / "public-inputs",
        response_envelope=response_envelope,
        run_id=run_id,
        fixed_small_batch=fixed_small_batch,
    )
    pending = scope(staged, staged / "public-inputs")
    write_once(output / "approval-template.json", canonical(pending))
    files = {str(p.relative_to(staged)): p.read_bytes() for p in staged.rglob("*") if p.is_file()}
    archive = io.BytesIO()
    with gzip.GzipFile(fileobj=archive, mode="wb", mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w") as tar:
            for name, raw in sorted(files.items()):
                item = tarfile.TarInfo(name)
                item.size = len(raw)
                item.mode = 0o600
                tar.addfile(item, io.BytesIO(raw))
    raw_archive = archive.getvalue()
    write_once(output / "source.tar.gz", raw_archive)
    manifest = {
        "status": "prepared inactive; six authentic material verdicts, exact owner run/budget approval and manual PACE preflight pending"
        if fixed_small_batch
        else "prepared; human run approval pending; no remote execution",
        "source_commit": commit,
        "run_id": inputs["run_id"],
        "archive_sha256": sha(raw_archive),
        "archive_bytes": len(raw_archive),
        "members": {name: sha(raw) for name, raw in files.items()},
        "scope": pending,
    }
    write_once(output / "package.json", canonical(manifest))
    script = manual_command(raw_archive, manifest)
    write_once(output / "paste-in-pace.sh", script.encode())
    return manifest


def manual_command(archive: bytes, manifest: dict[str, Any]) -> str:
    """A single ordinary manual submission. Activation is supplied separately after review."""
    run_id = manifest["run_id"]
    source = str(pilot.COURSE / ("development-" + run_id))
    encoded = base64.encodebytes(archive).decode()
    notice = (
        "Submitting six fresh Mbpp/4 requests; waiting for this same job. Keep this terminal open."
        if manifest["scope"]["task_ids"] == ["Mbpp/4"]
        else "Submitting 18 fixed three-task development requests in one allocation; waiting for this same job. Keep this terminal open."
    )
    return f"""bash -s -- "${{TEAM18_OWNER_APPROVAL_BASE64:?Set the exact lead-verified owner approval after the explicit source/input/policy and additional budget decision}}" <<'TEAM18_AMENDED_DEVELOPMENT'
set -euo pipefail
umask 077
[[ $(id -un) == fbrunner3 ]]
course='{pilot.COURSE}'
[[ -d "$course" && -O "$course" && ! -L "$course" && "$course" == "$(cd -- "$course" && pwd -P)" ]]
source='{source}'
inference_python='{INFERENCE_PYTHON}'
mkdir -- "$source"
printf '%s' "$1" | base64 --decode > "$source/owner-approval.transfer.json"
base64 --decode > "$source/source.tar.gz" <<'TEAM18_SOURCE'
{encoded}TEAM18_SOURCE
printf '%s  %s\\n' '{manifest["archive_sha256"]}' "$source/source.tar.gz" | sha256sum --check --status
tar -xzf "$source/source.tar.gz" -C "$source"
mkdir -- "$source/records" "$source/records/pilot"
mv -- "$source/owner-approval.transfer.json" "$source/records/pilot/owner-run-approval.json"
cd -- "$source"
# Approval and actual source/input bytes are checked before the immutable intent and sbatch.
env -i PATH=/usr/bin:/bin LC_ALL=C TZ=UTC "$inference_python" -s -m scripts.pilot.one_task intent --root "$source" --inputs "$source/public-inputs" --development > "$source/launch-intent.json"
printf '{notice}\\n'
if env -i PATH=/opt/slurm/current/bin:/usr/bin:/bin LC_ALL=C TZ=UTC \\
 /opt/slurm/current/bin/sbatch --clusters=ice-slurm --parsable --wait --chdir="$source" \\
 --job-name='{run_id}' --account=coc --qos=coc-ice --partition=coc-gpu \\
 --nodes=1 --ntasks=1 --cpus-per-task=8 --mem=32768M --gres=gpu:a100:1 \\
 --time=01:00:00 --no-requeue --export=NIL --output="$source/stdout" --error="$source/stderr" \\
 "$source/scripts/pilot/one_task.sbatch" "$source" "$source/public-inputs" "$inference_python" development \\
 2> "$source/submission.stderr" | tee "$source/submission.txt"; then result=0; else result=$?; fi
printf '%s\\n' "$result" > "$source/submission-exit.txt"
cat "$source/submission.txt" "$source/submission.stderr"
response=$(cat "$source/submission.txt")
if [[ $response =~ ^[0-9]+(\\;ice-slurm)?$ ]]; then
 job=${{response%%;*}}
 /opt/slurm/current/bin/sacct --clusters=ice-slurm --jobs="$job" --format=JobIDRaw,JobName,State,ExitCode,Elapsed,AllocTRES,Submit,Start,End -P > "$source/accounting.txt" 2> "$source/accounting.stderr" || true
 cat "$source/accounting.txt" "$source/accounting.stderr"
fi
for item in pilot-outcome.json job-start.json; do
 if [[ -f "$source/records/pilot/$item" ]]; then printf '\\n%s\\n' "$item"; cat "$source/records/pilot/$item"; fi
done
for item in stdout stderr; do
 if [[ -f "$source/$item" ]]; then printf '\\nLast 35 lines of %s\\n' "$item"; tail -n 35 "$source/$item"; fi
done
# Retain only this run's exact accounting records; historical state is untouched.
mkdir -- "$source/records/pilot/course-state"
for item in pilot-launch-intent.json pilot-allocation.json; do
 path="$course/state/development-{run_id}/$item"
 if [[ -f "$path" && ! -L "$path" ]]; then cp -- "$path" "$source/records/pilot/course-state/$item"; fi
done
# Return raw suites only as data. No parsing, importing or execution occurs here.
returned=()
for item in launch-intent.json submission.txt submission.stderr submission-exit.txt accounting.txt accounting.stderr stdout stderr; do
 if [[ -f "$source/$item" && ! -L "$source/$item" ]]; then returned+=("$item"); fi
done
tar -czf "$source/development-output.tar.gz" -C "$source" records/pilot public-inputs SOURCE_COMMIT source-files.json "${{returned[@]}}"
sha256sum "$source/development-output.tar.gz"
printf 'BEGIN_DEVELOPMENT_ARTIFACT_TAR_GZ_BASE64\\n'
base64 "$source/development-output.tar.gz"
printf 'END_DEVELOPMENT_ARTIFACT_TAR_GZ_BASE64\\n'
printf 'Keep this source directory and all logs. Reconcile the same submission after any uncertainty; do not repeat or regenerate.\\n'
printf 'Retained development directory: %s\\n' "$source"
TEAM18_AMENDED_DEVELOPMENT
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "upstream", "environment", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--response-envelope", action="store_true")
    parser.add_argument("--run-id")
    parser.add_argument("--fixed-small-batch", action="store_true")
    args = parser.parse_args()
    result = prepare_package(
        args.root.resolve(),
        args.upstream,
        args.environment,
        args.output,
        response_envelope=args.response_envelope,
        run_id=args.run_id,
        fixed_small_batch=args.fixed_small_batch,
    )
    print(json.dumps({k: result[k] for k in ("status", "run_id", "archive_sha256", "source_commit")}))


if __name__ == "__main__":
    main()
