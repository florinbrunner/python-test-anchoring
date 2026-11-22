"""Inspect retained evidence only; never launch generation or execution."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.test_anchoring.analysis.paired import IncompleteAnalysis
from src.test_anchoring.scoring.artifacts import collect, primary_estimate


def main(*, estimate: bool = False) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--plan", required=True)
    parser.add_argument("--reviewed-plan-sha256", required=True)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--reviewed-snapshot-sha256", required=True)
    parser.add_argument(
        "--primary-ab-only",
        action="store_true",
        help="Read only A/B evidence from the full held-out Llama plan.",
    )
    args = parser.parse_args()
    try:
        operation = primary_estimate if estimate else collect
        result = operation(
            args.root,
            args.plan,
            args.reviewed_plan_sha256,
            args.snapshot,
            args.reviewed_snapshot_sha256,
            primary_ab_only=args.primary_ab_only,
        )
    except IncompleteAnalysis as exc:
        parser.exit(2, json.dumps({"status": "blocked", "missing_or_unresolved": exc.missing}) + "\n")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        parser.exit(2, f"Invalid retained evidence: {exc}\n")
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
