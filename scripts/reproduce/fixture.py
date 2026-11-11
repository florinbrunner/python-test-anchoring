"""Write a new, explicitly synthetic artifact directory for inexpensive rehearsal."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tests.scoring.test_artifacts import ArtifactsFixture


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=False)
    fixture = ArtifactsFixture(args.directory)
    for ordinal in range(len(fixture.manifest["requests"])):
        fixture.add(ordinal, invalid="malformed" if ordinal == 1 else None)
    print(
        json.dumps(
            {"evidence_kind": "fixture", "plan_sha256": fixture.plan_sha, "snapshot_sha256": fixture.save()},
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
