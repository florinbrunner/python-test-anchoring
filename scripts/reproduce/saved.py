"""Replay the final paper's retained results without model calls or suite execution."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path
from zipfile import ZipFile

# Exact SHA-256 values recomputed from the retained private release assets.
ARCHIVES = {
    "llama": (
        "team18-reproduction-packet-e37baae7.zip",
        "e37baae7a514a0ed4700884fc8033ccd623e7338a4e37a7083c8bd15fce20ae6",  # pragma: allowlist secret
    ),
    "nemotron": (
        "Nemotron-100-task-private-replay.zip",
        "bfff83c8cabf2bb174414744130fcc8ee85a7a9c86df5957fcc33fc2bb7d54be",  # pragma: allowlist secret
    ),
    "context7": (
        "Nemotron-context7-private-quarantined-replay.zip",
        "a866d7a01b42950452dfc0fe0980d985c88686c617e92c6edca103638a2cdb93",  # pragma: allowlist secret
    ),
}

SOURCE_ARCHIVE = (
    "Team-18-report-source-Nemotron-context7-v3.zip",
    "267f5a8df81e2dfb836ea1f7446347e58943ae5f70a55dea16b3bfabb9fa1347",  # pragma: allowlist secret
)


def verified_archive(path: Path, expected: str) -> None:
    """Refuse changed archives before opening or executing trusted replay tools."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing regular archive: {path}")
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"Wrong SHA-256 for {path.name}: {actual}")


def extract_archive(path: Path, target: Path) -> None:
    """Reject traversal, duplicate paths, symlinks and oversized ZIPs."""
    with ZipFile(path) as archive:
        seen: set[str] = set()
        total = 0
        for member in archive.infolist():
            relative = Path(member.filename)
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or "\\" in member.filename
                or member.filename in seen
                or stat.S_ISLNK(member.external_attr >> 16)
            ):
                raise ValueError(f"Unsafe ZIP member: {member.filename}")
            seen.add(member.filename)
            total += member.file_size
        if total > 1_000_000_000:
            raise ValueError("Archive exceeds the 1 GB extraction bound")
        target.mkdir(parents=True, exist_ok=False)
        archive.extractall(target)


def run_step(name: str, cwd: Path, args: list[str], logs: Path, timeout: int) -> Path:
    """Run only pinned, trusted replay code, retaining output and failures."""
    output = logs / f"{name}.json"
    print(f"Running {name} ...", flush=True)
    with output.open("wb") as stdout, (logs / f"{name}.stderr.txt").open("wb") as stderr:
        with subprocess.Popen(
            [sys.executable, "-I", "-B", "-S", *args],
            cwd=cwd,
            stdout=stdout,
            stderr=stderr,
            start_new_session=True,
        ) as process:
            try:
                code = process.wait(timeout=timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise
            if code:
                raise subprocess.CalledProcessError(code, process.args)
    return output


def same_bytes(actual: Path, expected: Path) -> None:
    if actual.read_bytes() != expected.read_bytes():
        raise ValueError(f"Replay differs from expected result: {actual}")


def replay_llama(root: Path, logs: Path, timeout: int, analyses_only: bool) -> list[str]:
    """Reproduce A/B, C/D, cap sensitivity and packaged exploratory analyses."""
    primary_zip = root / "team18-held-out-reproduction.zip"
    extract_archive(primary_zip, root / "primary")
    extract_archive(root / "team18-cap12-sensitivity.zip", root / "cap12")
    primary_name = "llama-audit-only" if analyses_only else "llama-primary-and-audit"
    primary_args = ["replay.py", "--only", "audit"] if analyses_only else ["replay.py"]
    run_step(primary_name, root / "primary", primary_args, logs, timeout)
    steps = [primary_name]
    jobs: list[tuple[str, Path, list[str], Path]] = [
        (
            "llama-cap12",
            root / "cap12",
            ["replay.py", "--primary-zip", str(primary_zip)],
            root / "cap12/expected-sensitivity.json",
        ),
        (
            "llama-critical",
            root / "cd",
            ["paired-critical-instruction.py", str(primary_zip), "cd-scoring.json"],
            root / "cd/paired-critical-instruction.json",
        ),
        (
            "llama-four-arms",
            root,
            [
                "cd/four-arm-outcomes.py",
                str(primary_zip),
                str(root.parent / ARCHIVES["llama"][0]),
                "cd/exploratory-failure-modes.py",
            ],
            root / "cd/four-arm-outcomes.json",
        ),
        (
            "llama-failure-modes",
            root / "primary",
            ["figure2/exploratory-failure-modes.py", str(primary_zip)],
            root / "primary/figure2/exploratory-failure-modes.json",
        ),
        (
            "llama-exception-and-omissions",
            root,
            ["replay-followups.py", "--primary-zip", str(primary_zip)],
            root / "expected-followups.json",
        ),
        (
            "llama-category-and-output-length",
            root / "ab-breakdowns",
            ["exploratory-ab-breakdowns.py", str(primary_zip)],
            root / "ab-breakdowns/exploratory-ab-breakdowns.json",
        ),
        (
            "llama-input-length",
            root,
            [
                "ab-breakdowns/exploratory-input-length.py",
                str(primary_zip),
                "ab-breakdowns/exploratory-failure-modes.py",
            ],
            root / "ab-breakdowns/exploratory-input-length.json",
        ),
        ("llama-one-task-context-pilot", root, ["mbpp135/replay.py"], root / "mbpp135/expected-result.json"),
        ("archived-other-nemotron", root, ["nemotron/replay.py"], root / "nemotron/expected-result.json"),
        (
            "archived-other-nemotron-retry",
            root,
            ["nemotron/retry/replay.py"],
            root / "nemotron/retry/expected-result.json",
        ),
    ]
    for name, cwd, command, expected in jobs:
        same_bytes(run_step(name, cwd, command, logs, timeout), expected)
        steps.append(name)
    source = root.parent / "paper-source"
    same_bytes(
        run_step(
            "llama-reference-complexity",
            source,
            ["exploratory-reference-complexity.py", str(primary_zip)],
            logs,
            timeout,
        ),
        source / "exploratory-reference-complexity.json",
    )
    steps.append("llama-reference-complexity")
    return steps


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True, help="A new directory; never overwritten")
    parser.add_argument("--experiment", choices=["all", *ARCHIVES], default="all")
    parser.add_argument("--timeout", type=int, default=1800, help="Maximum seconds per replay command")
    parser.add_argument(
        "--analyses-only",
        action="store_true",
        help="Skip the slow registered scorer; retain statistical replay of saved scores",
    )
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 12):
        parser.error("Use Python 3.12. No third-party Python packages are required.")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    names = list(ARCHIVES) if args.experiment == "all" else [args.experiment]
    archives_dir = args.archives_dir.resolve()
    for name in names:
        filename, expected = ARCHIVES[name]
        verified_archive(archives_dir / filename, expected)
    if "llama" in names:
        verified_archive(archives_dir / SOURCE_ARCHIVE[0], SOURCE_ARCHIVE[1])
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=False)
    logs = root / "results"
    logs.mkdir()
    started = time.monotonic()
    steps: list[str] = []
    report: dict[str, object] = {
        "status": "running",
        "experiments": names,
        "completed_steps": steps,
        "generated_code_executed": False,
        "new_model_responses": 0,
        "primary_scorer_included": "llama" in names and not args.analyses_only,
    }
    try:
        if "llama" in names:
            extract_archive(archives_dir / SOURCE_ARCHIVE[0], root / "paper-source")
        for name in names:
            filename, _ = ARCHIVES[name]
            # Keep the original outer ZIP beside its extracted files for scripts that bind it.
            shutil.copyfile(archives_dir / filename, root / filename)
            target = root / name
            extract_archive(root / filename, target)
            if name == "llama":
                steps.extend(replay_llama(target, logs, args.timeout, args.analyses_only))
            else:
                run_step(name, target, ["replay.py"], logs, args.timeout)
                steps.append(name)
        report["status"] = "pass"
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        raise
    finally:
        report["elapsed_seconds"] = round(time.monotonic() - started, 2)
        (root / "replay-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"All selected checks passed. Results: {root / 'replay-summary.json'}")


if __name__ == "__main__":
    main()
