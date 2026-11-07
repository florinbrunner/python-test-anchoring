"""Image-baked toy harness demonstration, explicitly separate from model evaluation."""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import asdict
from typing import Any

from ..scoring.records import EvaluationRecord, score_suite
from .contract import ExecutionEvidence, Observation, classify
from .docker_probe import CONFIG, _run_fixed

NODEIDS = ["test_suite.py::test_negative", "test_suite.py::test_zero", "test_suite.py::test_positive"]
IMAGE_FILES = ["implementation.py.txt", "probe.py", "requirements.txt", "test_suite.py.txt", "toy_runner.py"]


def fixture_evidence(run: dict[str, Any], variant: str) -> ExecutionEvidence:
    """Validate only the reviewed toy transcript; this does not authenticate arbitrary Python."""
    if variant not in {"reference", "bug"}:
        raise ValueError("unknown_trusted_variant")
    suite_hash = hashlib.sha256((CONFIG / "toy_suite.py.txt").read_bytes()).hexdigest()
    implementation_hash = hashlib.sha256((CONFIG / f"toy_{variant}.py.txt").read_bytes()).hexdigest()
    provenance = {
        "evidence_type": "trusted image-baked engineering fixture; no model generation",
        "image_id": str(run.get("image_id", "unavailable")),
        "profile_sha256": str(run.get("profile_sha256", "unavailable")),
        "container_id": str(run.get("container_id", "unavailable")),
        "server_engine": str(run.get("server_engine", "unavailable")),
    }

    def unresolved(reason: str) -> ExecutionEvidence:
        return ExecutionEvidence(
            "infrastructure_error", 0, 0, 0, 0, False, suite_hash, implementation_hash, provenance, reason
        )

    if not run.get("boundary_verified") or not run.get("cleanup_confirmed"):
        return unresolved("trusted_fixture_boundary_or_cleanup_failed")
    try:
        report = run["trusted_toy_report"]
        if (
            report["kind"] != "trusted_toy_pytest_v1"
            or report["suite_sha256"] != suite_hash
            or report["implementation_sha256"] != implementation_hash
            or report["pytest_version"] != "9.2.0"
            or report["image_files"] != IMAGE_FILES
            or report["nodeids"] != NODEIDS
            or report["collection_completed"] is not True
            or report["suite_completed"] is not True
            or report["pytest_transcript_digest"]
            != "sha256:" + hashlib.sha256(report["pytest_transcript"].encode()).hexdigest()
        ):
            return unresolved("trusted_fixture_report_mismatch")
        reports = report["reports"]
        if len(reports) != 9:
            return unresolved("trusted_fixture_phase_accounting")
        outcomes = {}
        for item in reports:
            key = (item["nodeid"], item["when"])
            if key in outcomes or item["outcome"] not in {"passed", "failed", "skipped"}:
                return unresolved("trusted_fixture_phase_accounting")
            outcomes[key] = item["outcome"]
        if set(outcomes) != {(node, phase) for node in NODEIDS for phase in ("setup", "call", "teardown")}:
            return unresolved("trusted_fixture_phase_accounting")
        if any(outcomes[node, phase] != "passed" for node in NODEIDS for phase in ("setup", "teardown")):
            return unresolved("trusted_fixture_setup_or_teardown_failed")
        counts = {
            outcome: sum(outcomes[node, "call"] == outcome for node in NODEIDS)
            for outcome in ("passed", "failed", "skipped")
        }
        provenance["pytest_transcript_digest"] = report["pytest_transcript_digest"]
        return classify(
            Observation(
                suite_sha256=suite_hash,
                implementation_sha256=implementation_hash,
                runtime_provenance=provenance,
                boundary_verified=True,
                fresh_environment=True,
                cleanup_confirmed=True,
                outer_observer_healthy=True,
                trusted_outer_completion=True,
                suite_completed=True,
                collection_completed=True,
                exit_code=report["pytest_exit_code"],
                collected=len(NODEIDS),
                passed=counts["passed"],
                failed=counts["failed"],
                skipped=counts["skipped"],
            )
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        return unresolved("trusted_fixture_report_unreadable")


def score_pair(reference: dict[str, Any], bug: dict[str, Any], replay: int) -> dict[str, Any]:
    """Exercise actual execution serialization and the existing scoring ingestion API."""
    ref = fixture_evidence(reference, "reference")
    defect = fixture_evidence(bug, "bug")
    data: dict[str, Any] = {
        "run_id": f"trusted-toy-engineering-replay-{replay}",
        "task_id": "trusted-toy-is-nonnegative",
        "condition": "engineering-fixture",
        "seed": 0,
        "suite_sha256": ref.suite_sha256,
        "generation_record": "hand-authored config/sandbox/toy_suite.py.txt; no model generation",
        "permitted": True,
        "reference": ref.to_dict(),
        "defect": defect.to_dict(),
    }
    failed_cases = [
        item["nodeid"]
        for item in bug.get("trusted_toy_report", {}).get("reports", [])
        if item.get("when") == "call" and item.get("outcome") == "failed"
    ]
    if defect.status == "failed" and failed_cases == ["test_suite.py::test_zero"]:
        data.update(
            {
                "attribution": "designated_valid_input",
                "attribution_evidence": "Known toy witness 0: reference uses >= 0; bug uses > 0. Engineering example, not human dataset validation.",
            }
        )
    record = EvaluationRecord.from_dict(json.loads(json.dumps(data)))
    return {"record": data, "score": asdict(score_suite(record))}


def run_demonstration() -> dict[str, Any]:
    """Probe both pinned images first, then run two fresh reference/bug pairs serially."""
    receipt: dict[str, Any] = {
        "evidence_type": "trusted engineering harness demonstration; not T006 or research",
        "execution_enabled": False,
        "expected_score": 1,
        "complete": False,
        "boundary_probes": [],
        "replays": [],
    }

    def launch(mode: str) -> dict[str, Any]:
        try:
            return _run_fixed(mode)
        except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
            return {
                "execution_enabled": False,
                "boundary_verified": False,
                "cleanup_confirmed": False,
                "reason": "fixed_runner_preflight_failed",
            }

    for mode in ("probe", "bug-probe"):
        probe = launch(mode)
        receipt["boundary_probes"].append(probe)
        if not probe.get("boundary_verified") or not probe.get("cleanup_confirmed"):
            receipt["reason"] = "boundary_probe_unresolved"
            return receipt
    semantic_results = []
    provenance_results = []
    for replay in (1, 2):
        entry: dict[str, Any] = {}
        receipt["replays"].append(entry)
        for variant in ("reference", "bug"):
            entry[variant] = launch(f"toy-{variant}")
            if fixture_evidence(entry[variant], variant).status == "infrastructure_error":
                receipt["reason"] = f"{variant}_execution_unresolved"
                return receipt
        reference, bug = entry["reference"], entry["bug"]
        scored = score_pair(reference, bug, replay)
        entry.update(scored)
        if scored["score"]["value"] is None:
            receipt["reason"] = "trusted_scoring_unresolved"
            return receipt
        record = scored["record"]
        provenance_results.append(
            {
                variant: {
                    "image_id": entry[variant]["image_id"],
                    "profile_sha256": entry[variant]["profile_sha256"],
                    "suite_sha256": record[key]["suite_sha256"],
                    "implementation_sha256": record[key]["implementation_sha256"],
                }
                for variant, key in (("reference", "reference"), ("bug", "defect"))
            }
        )
        semantic_results.append(
            {
                "reference": [
                    record["reference"][key] for key in ("status", "collected", "passed", "failed", "skipped")
                ],
                "bug": [
                    record["defect"][key] for key in ("status", "collected", "passed", "failed", "skipped")
                ],
                "score": scored["score"],
            }
        )
    expected = {
        "reference": ["passed", 3, 3, 0, 0],
        "bug": ["failed", 3, 2, 1, 0],
        "score": {"value": 1, "reason": "designated_defect_on_valid_input"},
    }
    identities = [
        item[variant].get("container_id") for item in receipt["replays"] for variant in ("reference", "bug")
    ]
    receipt["semantic_replay_equal"] = semantic_results[0] == semantic_results[1]
    receipt["provenance_replay_equal"] = provenance_results[0] == provenance_results[1]
    receipt["distinct_execution_containers"] = len(set(identities)) == 4 and None not in identities
    receipt["complete"] = (
        all(result == expected for result in semantic_results)
        and receipt["distinct_execution_containers"]
        and receipt["provenance_replay_equal"]
    )
    return receipt


def main() -> int:
    """Run the sole fixed demonstration; there are no command-line overrides."""
    receipt = run_demonstration()
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
