"""Inspect retained evidence only; never launch generation or execution."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.test_anchoring.analysis.paired import IncompleteAnalysis
from src.test_anchoring.scoring.artifacts import collect, primary_estimate
from src.test_anchoring.scoring.batches import primary_batch_estimate


def main(*, estimate: bool = False) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan")
    parser.add_argument("--reviewed-plan-sha256")
    parser.add_argument("--snapshot")
    parser.add_argument("--reviewed-snapshot-sha256")
    if estimate:
        mode.add_argument("--campaign", help="Replay from the pinned index of original A/B allocations.")
        parser.add_argument("--reviewed-campaign-sha256")
    parser.add_argument(
        "--primary-ab-only",
        action="store_true",
        help="Read only A/B evidence from the full held-out Llama plan.",
    )
    args = parser.parse_args()
    single = (args.plan, args.reviewed_plan_sha256, args.snapshot, args.reviewed_snapshot_sha256)
    campaign = getattr(args, "campaign", None)
    campaign_sha = getattr(args, "reviewed_campaign_sha256", None)
    if campaign is not None:
        if not campaign_sha or any(part is not None for part in single):
            parser.error("campaign replay requires its reviewed hash and no single-allocation arguments")
    elif campaign_sha is not None or not all(single):
        parser.error("single-allocation replay requires a plan and a snapshot with both reviewed hashes")
    try:
        if campaign is not None:
            assert campaign_sha is not None
            result = primary_batch_estimate(args.root, campaign, campaign_sha)
        else:
            operation = primary_estimate if estimate else collect
            result = operation(args.root, *single, primary_ab_only=args.primary_ab_only)
    except IncompleteAnalysis as exc:
        parser.exit(2, json.dumps({"status": "blocked", "missing_or_unresolved": exc.missing}) + "\n")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        parser.exit(2, f"Invalid retained evidence: {exc}\n")
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
