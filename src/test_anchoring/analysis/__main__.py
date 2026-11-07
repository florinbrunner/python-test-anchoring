"""Read-only analysis CLI for a manifest and JSON list of retained scoring records."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from ..scoring import EvaluationRecord
from .paired import AnalysisManifest, IncompleteAnalysis, analyze_primary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("records", type=Path)
    args = parser.parse_args()
    try:
        manifest = AnalysisManifest.from_dict(json.loads(args.manifest.read_text()))
        records = [EvaluationRecord.from_dict(row) for row in json.loads(args.records.read_text())]
        result = analyze_primary(manifest, records)
    except IncompleteAnalysis as exc:
        print(
            json.dumps(
                {
                    "status": "blocked",
                    "missing": exc.missing,
                    "unresolved": [
                        {"cell": cell, "reason": reason} for cell, reason in sorted(exc.unresolved.items())
                    ],
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        raise SystemExit(2) from exc
    except (OSError, TypeError, ValueError, KeyError) as exc:
        parser.exit(2, f"Invalid analysis input: {exc}\n")
    print(json.dumps(asdict(result), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
