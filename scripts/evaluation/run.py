"""Prepared offline entry point; no submission, download or generated-code execution."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.test_anchoring.inference.evaluation_runtime import admitted_runtime, check_reservations, execute


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "check-reservations", "run"))
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "check":
        runtime, manifest, identity = admitted_runtime(args.root)
        print(
            json.dumps(
                {
                    "runtime_sha256": identity,
                    "route": runtime["route"],
                    "expected_cells": len(manifest["requests"]),
                    "status": "records admitted; no runtime compatibility test performed",
                }
            )
        )
    elif args.action == "check-reservations":
        print(json.dumps(check_reservations(args.root), indent=2))
    else:
        result = execute(args.root)
        print(json.dumps(result, indent=2))
        if result["missing_selected_cells"] or result["infrastructure_errors"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
