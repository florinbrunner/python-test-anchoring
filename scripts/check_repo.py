"""Cheap deterministic repository checks; not a substitute for secret scanning or review."""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from coordination.core import initial
from scripts.reproduce.saved import ARCHIVES, SOURCE_ARCHIVE, verified_archive

ROOT = Path(__file__).resolve().parents[1]


def check() -> None:
    initial(json.loads((ROOT / "config/tasks.json").read_text()))
    policy = json.loads((ROOT / "config/coordination.json").read_text())
    assert set(policy["maintainers"]) <= set(policy["members"])
    assert policy["max_active"] <= 12 and policy["max_per_member"] <= 4
    assert policy["paid_api_usd_authorized"] == 0, "Paid inference needs a reviewed policy change"
    protocol = json.loads((ROOT / "config/research.json").read_text())
    assert protocol["primary"]["model"] == "meta-llama/Llama-3.1-8B-Instruct"
    assert protocol["secondary_model"] == "mistralai/Mistral-7B-Instruct-v0.3"
    assert protocol["primary"]["conditions"] == ["A", "B"]
    assert protocol["primary"]["seeds"] == [11, 22, 33]
    assert protocol["primary"]["decision_delta_pp"] == 5
    assert protocol["primary"]["bootstrap_resamples"] == 10000
    assert protocol["primary"]["bootstrap_seed"] == 42
    sources = json.loads((ROOT / "records/source-hashes.json").read_text())
    for name, digest in sources.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, f"Source changed: {name}"
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    patterns = [
        rb"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----",
        rb"gh[pousr]_[A-Za-z0-9]{30,}",
        rb"sk-[A-Za-z0-9_-]{35,}",
    ]
    for name in filter(None, paths):
        p = ROOT / name
        assert not any(x in p.parts for x in (".agent-state", "models", ".venv")), (
            f"Private path tracked: {name}"
        )
        assert not p.name.startswith(".env"), f"Environment file tracked: {name}"
        # User-requested, immutable reproduction evidence; all other artifacts
        # retain the default size limit. Changed bytes cannot inherit the exception.
        archives = {
            f"records/reproduction/saved-evidence/{filename}": digest
            for filename, digest in [*ARCHIVES.values(), SOURCE_ARCHIVE]
        }
        if name in archives:
            verified_archive(p, archives[name])
        else:
            assert p.stat().st_size < 5_000_000, f"Large artifact should be external: {name}"
        if p.suffix not in {".pdf", ".rtf"}:
            content = p.read_bytes()
            assert not any(re.search(pattern, content) for pattern in patterns), (
                f"Possible credential in {name}"
            )
    print("Repository contracts, source hashes, task DAG, artifact limits and credential patterns passed")


if __name__ == "__main__":
    check()
