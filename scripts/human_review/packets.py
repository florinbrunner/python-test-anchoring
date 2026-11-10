"""Read pinned review material as data. Never import or execute a candidate."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

REVIEWERS = [
    {"id": "florinbrunner", "name": "Florin"},
    {"id": "AarnavSawant", "name": "Aarnav"},
    {"id": "clinder2", "name": "Christopher"},
]
F, A, C = (person["id"] for person in REVIEWERS)
ASSIGNMENTS = {
    "429": [F],
    "555": [F, A],
    "100": [F, A],
    "77": [F, C],
    "308": [F, C],
    "567": [A, C],
    "57": [A, C],
    "226": [A, C],
    "554": [F, A],
    "11": [F, C],
}
TITLES = {
    "429": "Elementwise AND · oracle",
    "555": "Sum of cubes minus sum",
    "77": "Divisibility by eleven",
    "100": "Next palindrome",
    "567": "Sorted sequence",
    "57": "Largest number from digits",
    "226": "Characters at even positions",
    "308": "Largest pairwise products",
    "554": "Keep odd integers",
    "11": "Remove first and last match",
}
FOCUS = {
    "429": (
        "Decide only whether the proposed expected-result calculation is suitable. "
        "Integer pairs use (x + y - (x ^ y)) // 2; the separately retained Boolean pairs "
        "use conjunction with Boolean outputs. This does not approve a task domain, "
        "a reference, a defect or any execution plan."
    ),
    "555": "Check the exact-integer domain and the separately retained upstream-only Boolean inputs.",
    "77": "Compare the proposed domain with the original contract, including upstream-only Boolean cases.",
    "100": (
        "Review the proposed 0 <= num < 10**100 bound explicitly. A palindrome must advance "
        "to the next palindrome; the result is strictly greater than the input."
    ),
    "567": "Review comparable elements, ascending non-strict ordering, empty inputs and non-mutation.",
    "57": (
        "Review the proposed nonempty input and 100-digit bound. Check repeated and zero digits; "
        "the proposal allows in-place reordering."
    ),
    "226": "Review positions as Unicode code points, rather than bytes or user-perceived graphemes.",
    "308": (
        "Review the size and magnitude bounds, multiplicity, retained Boolean factors and Boolean N. "
        "The oracle shares multiplication with the reference; signed-zero identity is not independently proved."
    ),
    "554": (
        "Explicitly decide whether to adopt the empty-input extension to the original nonempty domain. "
        "Check negative odd values, order, duplicates, a new output list and non-mutation. "
        "The Boolean original at position 32 remains upstream-only."
    ),
    "11": (
        "Check first and last matching occurrences, a single match removed once, and absent matches. "
        "The proposed domain uses a nonempty exact string and one exact Unicode code point; output may be empty."
    ),
}


def encoded(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def display(value: Any) -> str:
    """Format in Python before JSON transport so JavaScript never rounds large integers."""
    return json.dumps(value, ensure_ascii=False, indent=2)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def paths(number: str) -> tuple[str, str]:
    if number in {"555", "77", "100", "567"}:
        return "development-reference-validation", "development-reference-validation"
    if number in {"554", "11"}:
        return "development-reference-batch-03", "development-reference-batch-03-validation"
    return "development-reference-batch-02", "development-reference-batch-02-validation"


class Catalog:
    """A fixed ten-packet catalog; material IDs never become filesystem paths."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo.resolve()
        self.source_commit = subprocess.run(
            ["git", "-C", str(self.repo), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip()
        self.packets: dict[str, dict[str, Any]] = {}
        self.materials: dict[tuple[str, str], bytes] = {}
        self._cache: dict[str, bytes] = {}
        for number in ASSIGNMENTS:
            self.packets[number] = self._packet(number)

    def _read(self, name: str) -> bytes:
        if name not in self._cache:
            result = subprocess.run(
                ["git", "-C", str(self.repo), "show", f"{self.source_commit}:{name}"],
                check=True,
                capture_output=True,
                timeout=15,
            )
            if len(result.stdout) > 4_000_000:
                raise ValueError("Pinned material exceeds the review size bound")
            result.stdout.decode("utf-8")
            self._cache[name] = result.stdout
        return self._cache[name]

    def _packet(self, number: str) -> dict[str, Any]:
        preparation, validation = paths(number)
        directory = f"records/curation/{preparation}"
        proposal_path = f"{directory}/sources/mbpp-{number}-reference-review.json"
        upstream_path = f"{directory}/sources/mbpp-{number}-upstream.json"
        plan_path = f"{directory}/plan.json"
        proposal = json.loads(self._read(proposal_path))
        upstream = json.loads(self._read(upstream_path))
        plan = json.loads(self._read(plan_path))
        for source_path in (proposal_path, upstream_path):
            expected = plan["source_sha256"][Path(source_path).name]
            if expected != "sha256:" + digest(self._read(source_path)):
                raise ValueError(f"Prepared plan does not bind source {source_path}")
        task_id = f"Mbpp/{number}"
        schedule = [entry for entry in plan["schedule"] if entry["task_id"] == task_id]
        if not schedule:
            raise ValueError(f"No pinned prepared cases for {task_id}")
        material_info: list[dict[str, Any]] = []

        def material(key: str, label: str, path: str, raw: bytes | None = None) -> None:
            content = self._read(path) if raw is None else raw
            self.materials[(number, key)] = content
            material_info.append(
                {"id": key, "label": label, "path": path, "sha256": digest(content), "size": len(content)}
            )

        material("proposal", "Proposal and provenance", proposal_path)
        material("upstream", "Original task and reference", upstream_path)
        prepared = encoded({"source_plan": plan_path, "schedule": schedule})
        material("prepared", "Prepared cases · exact subset", f"{plan_path}#{task_id}", prepared)
        material("plan", "Full preparation plan", plan_path)
        cases: list[dict[str, Any]] = []
        for entry in schedule:
            for case in entry["cases"]:
                control = case["source"] == "control"
                case_id = f"C{case['source_index']}" if control else f"O{case['position']:03d}"
                runtime = case.get("runtime_arguments")
                arguments = case.get("original_args", case.get("args"))
                cases.append(
                    {
                        "id": case_id,
                        "source": case["source"],
                        "source_index": case["source_index"],
                        "request_index": entry["request_index"],
                        "classification": case["classification"],
                        "role": entry["role"],
                        "args_display": display(arguments),
                        "runtime_display": display(runtime) if runtime else display(arguments),
                        "expected_display": case.get("expected_literal", display(case["expected"])),
                        "return_type": case.get("return_type", "See original reference contract"),
                        "element_types_display": display(case.get("element_types", [])),
                        "mutation": case.get("mutation", "Inspect the source contract and proposal."),
                        "oracle_status": case.get(
                            "oracle_status", "Prepared expected value; human review pending."
                        ),
                    }
                )
        if len({case["id"] for case in cases}) != len(cases):
            raise ValueError(f"Duplicate case identity in {task_id}")
        is_oracle = number == "429"
        oracle_source = ""
        if is_oracle:
            source_path = "scripts/curation/prepare_reference_batch02.py"
            source = self._read(source_path).decode()
            if plan["driver_sha256"] != "sha256:" + digest(source.encode()):
                raise ValueError("Oracle builder differs from the prepared plan")
            start = source.index("def oracle(")
            end = source.index("    if task == 57:", start)
            oracle_source = source[start:end].rstrip()
            material(
                "oracle",
                "Oracle source · pinned excerpt",
                source_path + "#oracle-429",
                oracle_source.encode(),
            )
            material("oracle_full", "Full oracle builder · text only", source_path)
            evidence = {
                "available": False,
                "summary_display": "No execution result exists for this prepared Mbpp/429 packet.",
                "limitation": "This is an oracle proposal. Approval does not authorize execution or approve the task.",
            }
        else:
            evidence_path = f"records/curation/{validation}/attempt-01/summary.json"
            evidence_raw = self._read(evidence_path)
            material("evidence", "Isolated validation · batch summary", evidence_path)
            evidence = {
                "available": True,
                "summary_display": evidence_raw.decode(),
                "limitation": (
                    "This retained summary covers the batch, not just this packet. Isolated finite checks "
                    "are engineering evidence; they do not establish domain correctness or replace either human review."
                ),
            }
        ordinary_guide = [
            {
                "title": "Compare the specification",
                "body": "Read the proposed task and domain beside the original contract. State what inputs and outputs mean in your own words.",
            },
            {
                "title": "Inspect the reference",
                "body": "Read the reference source before revealing the optional AI-prepared reasoning. Trace ordinary and boundary examples yourself.",
            },
            {
                "title": "Check the cases",
                "body": "Select retained originals and separate controls. Keep upstream-only inputs distinct. Mark only the files and cases you actually inspect.",
            },
            {"title": "Check this packet's boundary", "body": FOCUS[number]},
            {
                "title": "Record your judgment",
                "body": "Decide specification, domain and reference separately. Explain your reasoning and disclose prior exposure and assistance; unresolved is a valid verdict.",
            },
        ]
        oracle_guide = [
            {
                "title": "Read the exact proposal",
                "body": "Compare the original elementwise AND task with the proposed expected-result calculation. Your decision here is limited to the oracle.",
            },
            {
                "title": "Inspect the arithmetic",
                "body": "Check all four one-bit input pairs, then consider carries and Python's negative-integer bitwise semantics. Work through examples yourself.",
            },
            {
                "title": "Inspect prepared cases",
                "body": "Start with O000 and negative-integer O005. Inspect O058 and O090 separately: Boolean values and Boolean result types must be retained. Include controls C0–C3.",
            },
            {
                "title": "Check reconstruction and types",
                "body": "JSON arrays become tuples only at the top level. Inspect exact output tuple and element types; integer equality alone does not establish Boolean type preservation.",
            },
            {
                "title": "Record an oracle-only verdict",
                "body": "Give your own reason, name the materials and cases you inspected, and disclose assistance. This does not approve the task, domain, reference, defects or an execution plan.",
            },
        ]
        packet: dict[str, Any] = {
            "id": number,
            "task_id": task_id,
            "title": TITLES[number],
            "kind": "oracle" if is_oracle else "reference",
            "assignments": ASSIGNMENTS[number],
            "assignment_basis": "proposed" if number in {"554", "11"} else "agreed",
            "case_count": len(cases),
            "summary": FOCUS[number],
            "scope": FOCUS[number]
            if is_oracle
            else "Specification, proposed domain and reference review. No designated defect or witness is being approved.",
            "source_commit": self.source_commit,
            "public_proposal": proposal["public_proposal"],
            "upstream": {
                "prompt": upstream["prompt"],
                "contract": upstream["contract"],
                "reference_code": upstream["canonical_solution"],
                "assertions": upstream["assertion"]
                if isinstance(upstream["assertion"], str)
                else display(upstream["assertion"]),
            },
            "guide": oracle_guide if is_oracle else ordinary_guide,
            "guide_provenance": "AI-prepared navigation and review prompts; these do not supply a human verdict.",
            "ai_reasoning": proposal["reference_reasoning"],
            "hand_checks_display": display(proposal["hand_derived_checks"]),
            "historical_exposure": proposal["exposure"],
            "attribution": proposal["attribution"]
            if isinstance(proposal["attribution"], str)
            else display(proposal["attribution"]),
            "oracle_source": oracle_source,
            "cases": cases,
            "materials": material_info,
            "evidence": evidence,
        }
        packet["packet_hash"] = digest(encoded({k: v for k, v in packet.items() if k != "source_commit"}))
        return packet
