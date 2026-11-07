"""Run pinned tools on tracked and non-ignored new files, locally and in CI."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.repository_policy import ROOT


def quality_paths(root: Path = ROOT) -> list[str]:
    """Include unstaged additions without scanning ignored caches or outside links."""
    root = root.resolve()
    output = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=root
    )
    paths = []
    for name in sorted({os.fsdecode(path) for path in output.split(b"\0") if path}):
        path = root / name
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError(f"Quality checks require an in-checkout regular file: {name}")
        if path.is_file():
            paths.append(name)
    return paths


def sandbox_fixture_digests(paths: list[str], root: Path = ROOT) -> set[str]:
    """Hash direct inert fixture files from the already checked quality inventory."""
    return {
        hashlib.sha256((root / name).read_bytes()).hexdigest()
        for name in paths
        if Path(name).parent == Path("config/sandbox") and name.endswith(".py.txt")
    }


def run(args: list[str]) -> None:
    subprocess.run(args, cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "format", "audit"])
    mode = parser.parse_args().mode
    bins = Path(sys.executable).parent
    paths = quality_paths()
    # Prefix paths so a new filename beginning with '-' cannot become a tool option.
    python = [f"./{p}" for p in paths if p.endswith(".py")]
    markdown = [f"./{p}" for p in paths if p.endswith(".md")]
    yaml = [f"./{p}" for p in paths if p.endswith((".yml", ".yaml"))]
    if mode == "audit":
        environments = json.loads((ROOT / "config/dependencies.json").read_text())["environments"]
        for item in environments:
            if item["python"] != f"{sys.version_info.major}.{sys.version_info.minor}":
                raise SystemExit(
                    f"Audit {item['lock']} with Python {item['python']}; extend the CI environment matrix before adding it"
                )
            run(
                [
                    str(bins / "pip-audit"),
                    "--require-hashes",
                    "--disable-pip",
                    "--strict",
                    "--cache-dir",
                    str(ROOT / ".cache/pip-audit"),
                    "-r",
                    item["lock"],
                ]
            )
        return
    if mode == "format":
        run([str(bins / "ruff"), "format", *python])
        run([str(bins / "ruff"), "check", "--fix", *python])
        run([str(bins / "ruff"), "format", *python])
        run([str(bins / "pymarkdown"), "--config", ".pymarkdown.json", "fix", *markdown])
        return
    run([str(bins / "ruff"), "check", *python])
    run([str(bins / "ruff"), "format", "--check", *python])
    run([str(bins / "mypy"), "--cache-dir", ".cache/mypy", *python])
    run([str(bins / "pymarkdown"), "--config", ".pymarkdown.json", "scan", *markdown])
    run([str(bins / "yamllint"), "--strict", *yaml])
    # Scanner output contains locations/types, never raw secrets. No blanket baseline.
    result = subprocess.check_output(
        [
            str(bins / "detect-secrets"),
            "scan",
            "--no-verify",
            "--exclude-files",
            r"(^requirements/.*\.txt$|\.(pdf|rtf)$)",
            *[f"./{path}" for path in paths],
        ],
        cwd=ROOT,
    )
    findings = json.loads(result)["results"]
    # Only exact public model revisions and recomputed source/build digests are allowed;
    # never ignore an entire config file or unknown high-entropy value.
    source_hashes = json.loads((ROOT / "records/source-hashes.json").read_text())
    public = {hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in source_hashes}
    public.update(sandbox_fixture_digests(paths, ROOT))
    # Recompute these tracked build inputs; never trust a digest supplied by a manifest.
    for name in (
        "config/sandbox/Dockerfile",
        "config/sandbox/boundary.Dockerfile",
        "config/sandbox/boundary_runner.py",
        "config/sandbox/probe.py",
        "config/sandbox/restricted.Dockerfile",
        "config/sandbox/restricted_entry.py",
        "config/sandbox/seccomp.json",
        "config/sandbox/toy_runner.py",
        "requirements/sandbox.txt",
        "src/test_anchoring/execution/__init__.py",
        "src/test_anchoring/execution/contract.py",
        "src/test_anchoring/execution/docker_probe.py",
        "src/test_anchoring/execution/framing.py",
        "src/test_anchoring/execution/permitted.py",
        "src/test_anchoring/execution/preflight.py",
        "src/test_anchoring/execution/preparation.py",
        "src/test_anchoring/execution/restricted_image.py",
        "src/test_anchoring/execution/restricted_launcher.py",
        "src/test_anchoring/execution/restricted_report.py",
        "src/test_anchoring/execution/restricted_runtime.py",
    ):
        if name in paths:
            public.add(hashlib.sha256((ROOT / name).read_bytes()).hexdigest())
    public.update(json.loads((ROOT / "config/models.json").read_text())["approved_models"].values())
    public_fingerprints = {hashlib.sha1(value.encode()).hexdigest() for value in public}
    findings = {
        name: [
            entry
            for entry in entries
            if not (
                entry["type"] == "Hex High Entropy String" and entry["hashed_secret"] in public_fingerprints
            )
        ]
        for name, entries in findings.items()
    }
    findings = {name: entries for name, entries in findings.items() if entries}
    if findings:
        print("Secret scanner findings (review, never blindly baseline):", file=sys.stderr)
        for name, entries in findings.items():
            for entry in entries:
                print(f"{name}:{entry['line_number']}: {entry['type']}", file=sys.stderr)
        raise SystemExit(1)
    run([sys.executable, "scripts/check_repo.py"])
    run([sys.executable, "scripts/repository_policy.py"])


if __name__ == "__main__":
    main()
