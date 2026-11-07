"""Fixed containment evidence only; never emit research execution scores."""

from __future__ import annotations

import hashlib
import json
import subprocess
from typing import Any

from .docker_probe import BOUNDARY_CASES, OUTPUT_LIMIT, _run_fixed


def _expected_observation(case: str, run: dict[str, Any]) -> bool:
    """Check the exact reviewed fixture contract against outer observations."""
    if not all(
        run.get(key) is True for key in ("configuration_verified", "outer_observed", "cleanup_confirmed")
    ):
        return False
    capture = run["capture"]
    state = run["outer_state"]
    raw = run["raw_output"]
    if (
        run["raw_output_encoding"] != "latin-1"
        or run["output_digest"] != "sha256:" + hashlib.sha256(raw.encode("latin-1")).hexdigest()
    ):
        return False
    if not raw.startswith(json.dumps({"case": case, "stage": "started"}) + "\n"):
        return False
    if case == "collection_timeout":
        return (
            capture["timed_out"] is True
            and capture["overflow"] is False
            and run["outer_disposition"] == "removed_at_limit"
            and state["OOMKilled"] is not True
        )
    if case == "output_limit":
        return (
            capture["overflow"] is True
            and run["retained_output_bytes"] == OUTPUT_LIMIT
            and run["outer_disposition"] == "removed_at_limit"
            and state["OOMKilled"] is not True
        )
    if case == "memory_limit":
        return (
            state["OOMKilled"] is True
            and state["ExitCode"] == 137
            and capture["timed_out"] is False
            and capture["overflow"] is False
        )
    if capture["timed_out"] or capture["overflow"] or state["ExitCode"] != 0:
        return False
    lines = raw.splitlines()
    if case == "abnormal_zero":
        return lines == [json.dumps({"case": case, "stage": "started"})]
    try:
        completion = json.loads(lines[-1])
        if completion["case"] != case or completion["stage"] != "completed":
            return False
        observed = completion["observed"]
        if case == "tmpfs_limit":
            return observed["errno"] == 28 and 15_728_640 <= observed["written_bytes"] <= 16_777_216
        return (
            observed
            == {
                "network_denied": {"socket_errnos": [1, 1, 1]},
                "process_denied": {"fork_errno": 1},
                "state_write": {"state_written": True},
                "state_fresh": {"prior_state_absent": True},
                "plugin_report_spoof": {
                    "pytest_exit_code": 0,
                    "claimed_status": "passed",
                    "trusted_for_scoring": False,
                },
            }[case]
        )
    except (KeyError, ValueError, TypeError, IndexError):
        return False


def expected_observation(case: str, run: dict[str, Any]) -> bool:
    """Malformed evidence stays unresolved without aborting partial receipt retention."""
    try:
        return _expected_observation(case, run)
    except (KeyError, ValueError, TypeError, IndexError, AttributeError):
        return False


def run_demonstration() -> dict[str, Any]:
    """Run the pinned boundary probe, then each reviewed fixture once, stopping on doubt."""
    receipt: dict[str, Any] = {
        "evidence_type": "fixed adversarial engineering fixtures; no model outcomes or scores",
        "execution_enabled": False,
        "complete": False,
        "cases": [],
    }

    def launch(mode: str) -> dict[str, Any]:
        try:
            return _run_fixed(mode)
        except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
            return {
                "execution_enabled": False,
                "reason": "fixed_runner_preflight_failed",
                "cleanup_confirmed": False,
            }

    probe = launch("boundary-probe")
    receipt["boundary_probe"] = probe
    if (
        not probe.get("boundary_verified")
        or not probe.get("cleanup_confirmed")
        or not all(
            isinstance(probe.get(key), str) and probe[key]
            for key in ("image_id", "profile_sha256", "container_id")
        )
    ):
        receipt["reason"] = "boundary_probe_unresolved"
        return receipt
    identities = [probe["container_id"]]
    for case in BOUNDARY_CASES:
        run = launch(f"boundary-{case}")
        entry = {"case": case, "run": run, "expected_observation": expected_observation(case, run)}
        receipt["cases"].append(entry)
        if not entry["expected_observation"]:
            receipt["reason"] = "unexpected_or_unresolved_fixed_case"
            return receipt
        if (
            run.get("image_id") != probe["image_id"]
            or run.get("profile_sha256") != probe["profile_sha256"]
            or not isinstance(run.get("container_id"), str)
            or not run.get("container_id")
            or run.get("container_id") in identities
        ):
            receipt["reason"] = "fixed_case_provenance_or_freshness_mismatch"
            return receipt
        identities.append(run["container_id"])
    receipt["complete"] = True
    return receipt


def main() -> int:
    receipt = run_demonstration()
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
