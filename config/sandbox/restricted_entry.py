"""Fixed image entrypoint; the outer command accepts no program or path override."""

import sys

sys.path.insert(0, "/opt/team18")

from src.test_anchoring.execution.restricted_runtime import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
