"""Render the inert T068 preflight from the reviewed T035 bytes."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from scripts.curation import build_supplement as cached_builder
from scripts.curation import reference_batch02_baseline as baseline
from scripts.curation import validate_mbpp4 as common
from src.test_anchoring.execution import (
    implementation_registry,
    restricted_image,
    restricted_launcher,
    restricted_report,
)
from src.test_anchoring.execution.curation_types import BATCH02_GRAMMAR_VERSION, batch02_public
from src.test_anchoring.execution.framing import frame_request
from src.test_anchoring.execution.implementation_registry import parse_registry
from src.test_anchoring.execution.preparation import ExecutionRequest
from src.test_anchoring.execution.restricted_image import (
    BASE_IMAGE,
    CACHED_DOCKERFILE,
    DEPENDENCY_BASE,
    SOURCE_MAP,
    host_hashes,
    source_snapshot,
)

RECORDS = "records/curation/development-reference-mbpp429-validation"
PLAN = f"{RECORDS}/preflight.json"
BUILD_CONTEXT_PLAN = f"{RECORDS}/build-context-plan.json"
DRIVER = "scripts/curation/validate_mbpp429_reference.py"
CACHED_BUILDER = "scripts/curation/build_supplement.py"
DEPENDENCY_QUALIFICATION = "records/curation/development-reference-batch-04-qualification/image.json"
COPY_ONLY_RECIPE = "sha256:152199ba6ec1b3f26909e5e8b222223a5edf5e5c474785c91264fca2a259a286"
PROSPECTIVE_REGISTRY = f"{RECORDS}/prospective-registry.json"
ACTIVE_REGISTRY = "config/sandbox/implementation-registry.json"
SOURCE_COMMIT = "e98b99fbf04144438420fba5119ffa9f8cc9e8b4"
ORACLE_BUILDER = "sha256:76b6376926299a7ef0a5c6343bd0be89dfd90023c3ae61a819f44b079943f5f5"
APPROVAL_RECEIPT = "sha256:f38f06c69199d77c88faa731641b19d29659f6f29573927cfbb1a16369e53fbd"


# A separate exact-head build authorization must change this disabled revision.
BUILD_AUTHORIZED = False
EXECUTION_AUTHORIZED = False
# The original execution-plan.json and reference-execution-01 describe the failed probe.
EXECUTION_PLAN = f"{RECORDS}/execution-plan-02.json"
# Independently matched to the signed official Docker Desktop 4.100.0 bundle.
EXECUTION_CLIENT_SHA256 = "sha256:68aaa6b7c2b1b163997e21a5f26998f8490fad829752f167e7b897df8bccfb94"
FAILED_BUILD_ROOT = Path("/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/T068/build-01")
BUILD_ROOT = FAILED_BUILD_ROOT.with_name("build-02")
PRIVATE_CONTEXT_MODE = 0o700
COPY_FILE_MODE = 0o644
COPY_DIRECTORY_MODE = 0o755


def prospective_registry(master: dict[str, Any], artifacts: dict[str, bytes]) -> bytes:
    """Add only the reviewed Mbpp/429 interface to a task-local copy."""
    reference_sha256 = master["schedule"][0]["implementation_sha256"].removeprefix("sha256:")
    proposal = common.json_value(artifacts[f"{baseline.RECORDS}/proposed-registry.json"])
    entries = [entry for entry in proposal["entries"] if entry["implementation_sha256"] == reference_sha256]
    if entries != [{"implementation_sha256": reference_sha256, "public_functions": ["and_tuples"]}]:
        raise ValueError("reviewed Mbpp/429 registry entry differs")
    active = common.json_value(baseline.read(ACTIVE_REGISTRY))
    active["entries"].extend(entries)
    registry_raw = common.encoded(active)
    parse_registry(registry_raw)
    return registry_raw


def preflight() -> tuple[dict[str, Any], bytes]:
    """Check byte-pair membership and counts without interpreting the Python inputs."""
    master, artifacts = baseline.verified_master()
    if master["driver_sha256"] != ORACLE_BUILDER or len(master["schedule"]) != 49:
        raise ValueError("reviewed master or oracle builder differs")
    schedule = []
    classifications: Counter[str] = Counter()
    for index, row in enumerate(master["schedule"][:13]):
        cases = row["cases"]
        if (
            row["request_index"] != index
            or row["task_id"] != "Mbpp/429"
            or row["admission"] != BATCH02_GRAMMAR_VERSION
            or row["proposed_expected_outcome"] != ["passed", len(cases), len(cases), 0]
            or not 0 < len(cases) <= 10
            or batch02_public(
                row["suite_sha256"].removeprefix("sha256:"),
                row["implementation_sha256"].removeprefix("sha256:"),
            )
            != ("and_tuples",)
        ):
            raise ValueError("reviewed request binding differs")
        classifications.update(case["classification"] for case in cases)
        schedule.append(
            {
                **{
                    key: row[key]
                    for key in (
                        "request_index",
                        "role",
                        "suite_path",
                        "suite_sha256",
                        "reference_path",
                        "implementation_sha256",
                        "admission",
                        "proposed_expected_outcome",
                    )
                },
                "case_count": len(cases),
            }
        )
    if classifications != {"proposed_domain": 114, "upstream_only": 2, "separate_control": 4}:
        raise ValueError("reviewed denominator differs")

    registry_raw = prospective_registry(master, artifacts)
    prospective_sources = source_snapshot()
    prospective_sources[ACTIVE_REGISTRY] = registry_raw
    plan = {
        "version": 1,
        "task": "T068",
        "evidence_type": "inert preflight",
        "oracle_only_approval_receipt_sha256": APPROVAL_RECEIPT,
        "source_commit": SOURCE_COMMIT,
        "oracle_builder_sha256": ORACLE_BUILDER,
        "master_plan_sha256": baseline.MASTER,
        "build_authorized": False,
        "execution_authorized": False,
        "build_command": None,
        "execution_command": None,
        "image_manifest_sha256": None,
        "prospective_registry_sha256": common.digest(registry_raw),
        "dependency_base": DEPENDENCY_BASE,
        "prospective_image_inputs_sha256": {
            path: hashlib.sha256(raw).hexdigest() for path, raw in prospective_sources.items()
        },
        "host_inputs_sha256": dict(sorted(host_hashes().items())),
        "seccomp_profile_sha256": common.digest(baseline.read("config/sandbox/seccomp.json")),
        "request_count": len(schedule),
        "case_counts": dict(classifications),
        "schedule": schedule,
    }
    return plan, registry_raw


def verified_preflight() -> tuple[dict[str, Any], bytes]:
    plan, registry = preflight()
    if baseline.read(PLAN) != common.encoded(plan) or baseline.read(PROSPECTIVE_REGISTRY) != registry:
        raise ValueError("retained preflight or prospective registry differs")
    return plan, registry


def build_context_plan() -> tuple[dict[str, Any], dict[str, bytes]]:
    """Bind a prospective owned COPY-only context and command; no Docker calls."""
    preflight_plan, registry_raw = verified_preflight()
    qualification_raw = baseline.read(DEPENDENCY_QUALIFICATION)
    if common.digest(qualification_raw) != DEPENDENCY_BASE["qualification_manifest_sha256"]:
        raise ValueError("cached dependency qualification differs")
    qualification = common.json_value(qualification_raw)
    sources = source_snapshot()
    sources[ACTIVE_REGISTRY] = registry_raw
    source_digests = {path: hashlib.sha256(raw).hexdigest() for path, raw in sources.items()}
    recipe = sources[CACHED_DOCKERFILE]
    if (
        source_digests != preflight_plan["prospective_image_inputs_sha256"]
        or qualification["image_id"] != DEPENDENCY_BASE["image_id"]
        or qualification["inputs_sha256"]["requirements/sandbox.txt"]
        != source_digests["requirements/sandbox.txt"]
        or common.digest(recipe) != COPY_ONLY_RECIPE
        or recipe.splitlines()[0] != f"FROM {DEPENDENCY_BASE['local_tag']}".encode()
    ):
        raise ValueError("COPY-only context or qualified cached base differs")
    files = {destination: sources[source] for source, destination in SOURCE_MAP.items()}
    if len(files) != len(sources) or any(
        not Path(name).parts
        or Path(name).is_absolute()
        or ".." in Path(name).parts
        or Path(name).as_posix() != name
        for name in files
    ):
        raise ValueError("projected context has a duplicate or invalid destination")
    return {
        "version": 1,
        "task": "T068",
        "evidence_type": "projected cached build plan",
        "build_authorized": BUILD_AUTHORIZED,
        "execution_authorized": False,
        "preflight_sha256": common.digest(common.encoded(preflight_plan)),
        "staging_driver_sha256": common.digest(baseline.read(DRIVER)),
        "cached_command_source_sha256": common.digest(baseline.read(CACHED_BUILDER)),
        "base_image": BASE_IMAGE,
        "cached_dependency": DEPENDENCY_BASE,
        "cached_dependency_qualification": DEPENDENCY_QUALIFICATION,
        "base_tag_policy": "The existing local dependency tag must already resolve to the qualified ID.",
        "copy_only_dockerfile_sha256": COPY_ONLY_RECIPE,
        "source_map": dict(SOURCE_MAP),
        "context_modes": {
            "private_root": f"{PRIVATE_CONTEXT_MODE:04o}",
            "copied_file": f"{COPY_FILE_MODE:04o}",
            "copied_child_directory": f"{COPY_DIRECTORY_MODE:04o}",
        },
        "context_sha256": {path: common.digest(raw) for path, raw in files.items()},
        "future_build_command": list(cached_builder.SMALL_BATCH_BUILD_COMMAND),
        "private_build_root": str(BUILD_ROOT),
        "private_build_paths": {
            "context": "$BUILD/context",
            "client": "$BUILD/client",
            "image_id": "$BUILD/image-id",
            "receipt": "$BUILD/build-receipt.json",
            "reviewed_build_plan": "$BUILD/build-plan.json",
            "service_before": "$BUILD/build-01-tid-before.jsonl",
            "service_after": "$BUILD/build-01-tid-after.jsonl",
            "image_manifest": "$BUILD/image-manifest.json",
        },
    }, files


def copied_directories(files: dict[str, bytes]) -> set[Path]:
    return {parent for name in files for parent in Path(name).parents if parent != Path(".")}


def verify_context(
    context: Path,
    files: dict[str, bytes],
    *,
    file_mode: int = COPY_FILE_MODE,
    directory_mode: int = COPY_DIRECTORY_MODE,
) -> None:
    """Check the private root, exact payload modes and context bytes."""
    if not context.is_dir() or context.is_symlink():
        raise ValueError("ordinary projected context directory required")
    if stat.S_IMODE(context.stat().st_mode) != PRIVATE_CONTEXT_MODE:
        raise ValueError("projected context root is not private")
    expected_directories = {parent.as_posix() for parent in copied_directories(files)}
    seen = set()
    for path in context.rglob("*"):
        name = path.relative_to(context).as_posix()
        if path.is_symlink():
            raise ValueError("projected context contains a symlink")
        if path.is_dir():
            if name not in expected_directories:
                raise ValueError("projected context contains an unexpected directory")
            if stat.S_IMODE(path.stat().st_mode) != directory_mode:
                raise ValueError("projected context child directory mode differs")
        elif name not in files or not path.is_file() or path.stat().st_size != len(files[name]):
            raise ValueError("projected context contains an unexpected file or size")
        else:
            if stat.S_IMODE(path.stat().st_mode) != file_mode:
                raise ValueError("projected context file mode differs")
            with path.open("rb") as source:
                if source.read(len(files[name]) + 1) != files[name]:
                    raise ValueError("projected context bytes differ")
            seen.add(name)
    if seen != files.keys():
        raise ValueError("projected context files are missing")


def verified_build_context() -> tuple[dict[str, Any], dict[str, bytes]]:
    plan, files = build_context_plan()
    if baseline.read(BUILD_CONTEXT_PLAN) != common.encoded(plan):
        raise ValueError("retained build context plan differs")
    return plan, files


def owned_directory(path: Path, *, private: bool = True) -> bool:
    mode_mask = 0o077 if private else 0o022
    return (
        path.is_absolute()
        and path == path.resolve()
        and path.is_dir()
        and path.stat().st_uid == os.getuid()
        and not path.stat().st_mode & mode_mask
    )


def write_context(build_root: Path, files: dict[str, bytes]) -> Path:
    context = build_root / "context"
    context.mkdir(mode=PRIVATE_CONTEXT_MODE)
    context.chmod(PRIVATE_CONTEXT_MODE)
    for relative in sorted(copied_directories(files), key=lambda path: (len(path.parts), path)):
        directory = context / relative
        directory.mkdir(mode=COPY_DIRECTORY_MODE)
        directory.chmod(COPY_DIRECTORY_MODE)
    for relative_file, raw in files.items():
        with (context / relative_file).open("xb") as file:
            file.write(raw)
            os.fchmod(file.fileno(), COPY_FILE_MODE)
    verify_context(context, files)
    return context


def stage_build_context(build_root: Path) -> Path:
    """Write only the verified context into a fresh, private caller-owned directory."""
    _, files = verified_build_context()
    if not owned_directory(build_root) or any(build_root.iterdir()):
        raise ValueError("empty private owned build root required")
    return write_context(build_root, files)


def build_argv(plan: dict[str, Any], root: Path) -> list[str]:
    """Expand the fixed template without a shell or an alternative build mode."""
    if plan["future_build_command"] != cached_builder.SMALL_BATCH_BUILD_COMMAND:
        raise ValueError("exact reviewed cached build command required")
    return [part.replace("$BUILD", str(root)) for part in plan["future_build_command"]]


def git_output(*args: str) -> str:
    result = cached_builder.capture(
        ["/usr/bin/git", "-C", str(baseline.ROOT), *args],
        env={"PATH": os.defpath, "HOME": "/var/empty", "GIT_OPTIONAL_LOCKS": "0"},
    )
    cached_builder.require(
        result.returncode == 0
        and not result.timed_out
        and not result.overflow
        and result.client_reaped
        and result.input_error is None,
        "bounded checkout verification failed",
    )
    return result.output.decode().strip()


def verify_checkout(reviewed_head: str) -> None:
    cached_builder.require(
        re.fullmatch(r"[0-9a-f]{40}", reviewed_head) is not None
        and git_output("rev-parse", "HEAD") == reviewed_head
        and not git_output("status", "--porcelain", "--untracked-files=all"),
        "clean exact reviewed checkout required",
    )


def verify_local_tool(path: Path, expected: str) -> None:
    cached_builder.require(path.is_file(), "reviewed local tool unavailable")
    with path.open("rb") as tool:
        observed = "sha256:" + hashlib.file_digest(tool, "sha256").hexdigest()
    cached_builder.require(observed == expected, "reviewed local tool differs")


def verify_tools(client_sha256: str, plugin_sha256: str) -> None:
    verify_local_tool(Path(cached_builder.DOCKER), client_sha256)
    verify_local_tool(cached_builder.PLUGIN_DIRECTORY / "docker-buildx", plugin_sha256)


def verify_image(control: cached_builder.BuildControl, selector: str, identity: str) -> dict[str, Any]:
    """Confirm exact local image identity and an inert inherited build configuration."""
    image = control.metadata(["image", "inspect", "--format", cached_builder.IMAGE_FORMAT, selector])
    config = image["Config"]
    cached_builder.require(
        image["Id"] == identity
        and image["Architecture"] == "arm64"
        and config["Labels"].get("org.gatech.team18.task") == "T002"
        and config["User"] == "65532:65532"
        and config["WorkingDir"] == "/tmp"
        and config["Entrypoint"] == ["/usr/bin/env"],
        "cached image identity or restricted configuration differs",
    )
    triggers = control.metadata(
        ["image", "inspect", "--format", '{{json (index .Config "OnBuild")}}', identity]
    )
    cached_builder.require(triggers in (None, []), "cached image has inherited build triggers")
    return image


def require_no_course_containers(control: restricted_launcher.DockerControl) -> None:
    remaining = control.command(["ps", "-aq", "--no-trunc", "--filter", f"label={cached_builder.LABEL}"])
    cached_builder.require(not remaining.strip(), "another course container exists")


def verified_capacity(
    control: restricted_launcher.DockerControl,
    before: list[dict[str, Any]],
    directory: Path,
) -> dict[str, Any]:
    cached_builder.require(
        all(row["running"] is True and row["health"] in (None, "healthy") for row in before),
        "existing service is stopped or unhealthy",
    )
    require_no_course_containers(control)
    server = control.metadata(["version", "--format", "{{json .Server}}"])
    security = control.metadata(["info", "--format", "{{json .SecurityOptions}}"])
    cached_builder.require(
        not cached_builder.assess(server, security)["runtime_blockers"], "local platform is blocked"
    )
    daemon = control.metadata(["info", "--format", '{"memory":{{.MemTotal}},"cpus":{{.NCPU}}}'])
    running = control.command(["ps", "--format", "{{.Names}}"]).decode().splitlines()
    stats_raw = control.command(
        [
            "stats",
            "--no-stream",
            "--format",
            '{"name":{{json .Name}},"cpu":{{json .CPUPerc}},"memory":{{json .MemUsage}}}',
        ]
    )
    stats = [json.loads(line) for line in stats_raw.splitlines()]
    cached_builder.require(
        type(daemon["memory"]) is int
        and 0 < daemon["memory"]
        and type(daemon["cpus"]) is int
        and 0 < daemon["cpus"]
        and len(stats) == len(running)
        and all(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?%", row["cpu"]) for row in stats)
        and {row["name"] for row in stats} == set(running)
        and {row["name"].lstrip("/") for row in before} <= set(running),
        "capacity statistics do not match the running containers",
    )
    memory = daemon["memory"] - sum(cached_builder.memory_bytes(row["memory"].split("/")[0]) for row in stats)
    cpus = daemon["cpus"] - sum(float(row["cpu"].removesuffix("%")) / 100 for row in stats)
    disk = shutil.disk_usage(directory).free
    cached_builder.require(
        memory >= 2 * 1024**3 and cpus >= 2 and disk >= 5 * 1024**3, "insufficient capacity"
    )
    return {"spare_memory_estimate": memory, "spare_cpus_estimate": cpus, "host_disk_free_bytes": disk}


def projected_image_manifest(
    plan: dict[str, Any],
    preflight: dict[str, Any],
    image_id: str,
) -> dict[str, Any]:
    return {
        "task": "T068",
        "inputs_sha256": preflight["prospective_image_inputs_sha256"],
        "host_inputs_sha256": preflight["host_inputs_sha256"],
        "profile_sha256": preflight["seccomp_profile_sha256"].removeprefix("sha256:"),
        "image_id": image_id,
        "base_image": plan["base_image"],
        "dependency_base": plan["cached_dependency"],
        "source_map": plan["source_map"],
        "context_sha256": plan["context_sha256"],
        "build_plan_sha256": common.digest(common.encoded(plan)),
        "runtime_verified": False,
    }


def verify_build_snapshot(
    head: str,
    plan_raw: bytes,
    preflight_raw: bytes,
    files: dict[str, bytes],
    context: Path,
) -> None:
    verify_checkout(head)
    current_plan, current_files = verified_build_context()
    current_preflight, _ = verified_preflight()
    cached_builder.require(
        common.encoded(current_plan) == plan_raw
        and common.encoded(current_preflight) == preflight_raw
        and current_files == files,
        "reviewed build snapshot changed",
    )
    verify_context(context, files)


def build_cached_image(
    reviewed_head: str,
    reviewed_operator_sha256: str,
    reviewed_plan_sha256: str,
    reviewed_client_sha256: str,
    reviewed_plugin_sha256: str,
) -> dict[str, Any]:
    """One explicitly activated build attempt, retaining all partial evidence."""
    if not BUILD_AUTHORIZED:
        raise ValueError("T068 cached build is not authorized")
    plan, files = verified_build_context()
    plan_raw = common.encoded(plan)
    preflight_raw = common.encoded(verified_preflight()[0])
    cached_builder.require(
        plan["preflight_sha256"] == common.digest(preflight_raw)
        and plan["build_authorized"] is True
        and plan["staging_driver_sha256"] == reviewed_operator_sha256
        and common.digest(plan_raw) == reviewed_plan_sha256,
        "reviewed build plan or operator differs",
    )
    plan = common.json_value(plan_raw)
    captured_preflight = common.json_value(preflight_raw)
    files = dict(files)
    verify_checkout(reviewed_head)
    verify_tools(reviewed_client_sha256, reviewed_plugin_sha256)
    git_dir = Path(git_output("rev-parse", "--path-format=absolute", "--git-common-dir"))
    cached_builder.require(owned_directory(git_dir, private=False), "invalid common Git directory")
    lock_path = git_dir / "team18-sandbox.lock"
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
    descriptor = os.open(lock_path, flags, 0o600)
    with os.fdopen(descriptor, "a") as lock:
        metadata = os.fstat(lock.fileno())
        cached_builder.require(
            stat.S_ISREG(metadata.st_mode) and metadata.st_uid == os.getuid() and metadata.st_nlink == 1,
            "unsafe common sandbox lock",
        )
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        cached_builder.require(
            owned_directory(BUILD_ROOT.parent.parent, private=False), "unsafe private root"
        )
        BUILD_ROOT.parent.mkdir(mode=0o700, exist_ok=True)
        cached_builder.require(owned_directory(BUILD_ROOT.parent), "unsafe private build parent")
        BUILD_ROOT.mkdir(mode=0o700)
        receipt_path = BUILD_ROOT / "build-receipt.json"
        with receipt_path.open("xb") as stream:
            receipt = cached_builder.Receipt(stream)
            receipt.event(
                "reservation",
                task="T068",
                head=reviewed_head,
                plan_sha256=reviewed_plan_sha256,
                operator_sha256=reviewed_operator_sha256,
                client_sha256=reviewed_client_sha256,
                plugin_sha256=reviewed_plugin_sha256,
                automatic_retry=False,
                runtime_verified=False,
            )
            control = None
            before = None
            observed = candidate = None
            launched = False
            failure = None
            try:
                with (BUILD_ROOT / "build-plan.json").open("xb") as output:
                    output.write(plan_raw)
                    output.flush()
                    os.fsync(output.fileno())
                context = write_context(BUILD_ROOT, files)
                client = BUILD_ROOT / "client"
                client.mkdir(mode=0o700)
                config = {"cliPluginsExtraDirs": [str(cached_builder.PLUGIN_DIRECTORY)]}
                with (client / "config.json").open("x") as output:
                    json.dump(config, output)
                control = cached_builder.BuildControl(client, receipt, BUILD_ROOT)
                argv = build_argv(plan, BUILD_ROOT)
                cached_builder.require(argv[:5] == control.base, "reviewed local build client differs")
                before = cached_builder.service_snapshot(control)
                receipt.event("capacity", **verified_capacity(control, before, BUILD_ROOT))
                cached_builder.require_local_builder(control.command(["buildx", "inspect", "default"]))
                identity = plan["cached_dependency"]["image_id"]
                tag = plan["cached_dependency"]["local_tag"]
                verify_tools(reviewed_client_sha256, reviewed_plugin_sha256)
                verify_build_snapshot(reviewed_head, plan_raw, preflight_raw, files, context)
                require_no_course_containers(control)
                verify_image(control, tag, identity)
                receipt.event("build_intent", argv=argv, daemon_state="retain on uncertain build completion")
                launched = True
                control.command(argv[5:])
                identity_path = BUILD_ROOT / "image-id"
                cached_builder.require(
                    not identity_path.is_symlink() and identity_path.is_file(), "missing image id"
                )
                with identity_path.open("rb") as output:
                    output_raw = output.read(81)
                if len(output_raw) > 80 or re.fullmatch(rb"sha256:[0-9a-f]{64}\n?", output_raw) is None:
                    raise ValueError("invalid image id")
                result_identity = output_raw.decode().strip()
                cached_builder.require(
                    result_identity != identity, "expected a distinct projected cached image"
                )
                verify_image(control, tag, identity)
                observed = verify_image(control, result_identity, result_identity)
                receipt.event("image_observed", image=observed)
            except BaseException as error:
                failure = f"{type(error).__name__}: {error}"
                receipt.event("failure", error=failure, build_started=launched, owned_attempt_retained=True)
            if control is not None and before is not None:
                try:
                    after = cached_builder.service_snapshot(control)
                    require_no_course_containers(control)
                    cached_builder.require(after == before, "existing service state changed")
                    receipt.event("preservation", unchanged=True)
                except BaseException as error:
                    failure = failure or f"{type(error).__name__}: {error}"
                    receipt.event("postflight_failure", error=f"{type(error).__name__}: {error}")
            if observed is not None and failure is None:
                try:
                    verify_build_snapshot(reviewed_head, plan_raw, preflight_raw, files, context)
                    candidate = projected_image_manifest(plan, captured_preflight, observed["Id"])
                    with (BUILD_ROOT / "image-manifest.json").open("xb") as output:
                        output.write(common.encoded(candidate))
                        output.flush()
                        os.fsync(output.fileno())
                    receipt.event("candidate_manifest", manifest=candidate)
                except BaseException as error:
                    failure = f"{type(error).__name__}: {error}"
                    receipt.event("postflight_identity_failure", error=failure)
            complete = candidate is not None and failure is None
            receipt.finish(complete=complete, failure=failure)
    return {"receipt": str(receipt_path), "complete": complete, "failure": failure}


_DEFAULT_SOURCE_MAP = dict(SOURCE_MAP)
_DEFAULT_HOST_INPUTS = set(restricted_image.HOST_INPUTS)
_DEFAULT_DEPENDENCY_BASE = dict(DEPENDENCY_BASE)
_DEFAULT_IMAGE_VERIFIERS = (restricted_image.verify_inputs, restricted_image.verify_manifest)
_DEFAULT_RUNTIME = (restricted_launcher.verified_runtime, restricted_launcher._run_one)
_DEFAULT_REPORT_VERIFIERS = (restricted_report.receipt_valid, restricted_report.report_evidence)
_DEFAULT_REGISTRY_LOADER = implementation_registry.load_registry
_DEFAULT_IMPLEMENTATION_ENTRY = implementation_registry.implementation_entry
_RUNTIME_PROFILE_ACTIVE = False


@contextmanager
def fixed_runtime_profile(
    candidate: dict[str, Any],
    reviewed_build_plan: bytes,
) -> Iterator[dict[str, Any]]:
    """Project the exact T068 bytes for the existing serial restricted runtime.

    This only verifies metadata and selects process-local inputs. The future
    execution operator must independently verify private build custody, including
    the exact retained plan bytes passed here, and obtain affirmative execution
    activation before calling verified_runtime or _run_one.
    """
    global _RUNTIME_PROFILE_ACTIVE
    default_registry = baseline.ROOT / ACTIVE_REGISTRY
    if (
        _RUNTIME_PROFILE_ACTIVE
        or threading.current_thread() is not threading.main_thread()
        or threading.active_count() != 1
        or restricted_image.SOURCE_MAP is not SOURCE_MAP
        or SOURCE_MAP != _DEFAULT_SOURCE_MAP
        or restricted_image.HOST_INPUTS != _DEFAULT_HOST_INPUTS
        or restricted_image.DEPENDENCY_BASE != _DEFAULT_DEPENDENCY_BASE
        or restricted_image.CACHED_DOCKERFILE != CACHED_DOCKERFILE
        or restricted_image.ROOT != baseline.ROOT
        or restricted_launcher.ROOT != baseline.ROOT
        or implementation_registry.REGISTRY_PATH != default_registry
        or implementation_registry.load_registry is not _DEFAULT_REGISTRY_LOADER
        or implementation_registry.implementation_entry is not _DEFAULT_IMPLEMENTATION_ENTRY
        or restricted_report.implementation_entry is not _DEFAULT_IMPLEMENTATION_ENTRY
        or restricted_launcher.verified_runtime is not _DEFAULT_RUNTIME[0]
        or restricted_launcher._run_one is not _DEFAULT_RUNTIME[1]
        or (restricted_image.verify_inputs, restricted_image.verify_manifest) != _DEFAULT_IMAGE_VERIFIERS
        or (restricted_launcher.verify_inputs, restricted_launcher.verify_manifest)
        != _DEFAULT_IMAGE_VERIFIERS
        or (restricted_report.receipt_valid, restricted_report.report_evidence) != _DEFAULT_REPORT_VERIFIERS
        or (restricted_launcher.receipt_valid, restricted_launcher.report_evidence)
        != _DEFAULT_REPORT_VERIFIERS
    ):
        raise ValueError("unexpected ambient or nested T068 runtime profile or verifier")

    if (
        type(candidate) is not dict
        or type(reviewed_build_plan) is not bytes
        or len(reviewed_build_plan) > 65536
    ):
        raise ValueError("bounded projected T068 build inputs required")
    expected, _ = build_context_plan()
    plan = common.json_value(reviewed_build_plan)
    if "context_modes" not in plan:
        raise ValueError("retained T068 image does not bind runtime-readable payload modes")
    staging_driver_sha256 = plan.get("staging_driver_sha256")
    preflight, registry = verified_preflight()
    image_id = candidate.get("image_id")
    # Execution has its own reviewed driver revision. Only the prior build
    # activation and its bound staging driver may differ between plans.
    per_phase = {"build_authorized", "staging_driver_sha256"}
    if (
        common.encoded(plan) != reviewed_build_plan
        or plan.get("build_authorized") is not True
        or plan.get("execution_authorized") is not False
        or not isinstance(staging_driver_sha256, str)
        or re.fullmatch(r"sha256:[0-9a-f]{64}", staging_driver_sha256) is None
        or {key: value for key, value in plan.items() if key not in per_phase}
        != {key: value for key, value in expected.items() if key not in per_phase}
        or plan["preflight_sha256"] != common.digest(common.encoded(preflight))
        or not isinstance(image_id, str)
        or re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) is None
        or image_id == plan["cached_dependency"]["image_id"]
        or candidate.get("runtime_verified") is not False
        or candidate != projected_image_manifest(plan, preflight, image_id)
    ):
        raise ValueError("exact projected T068 image manifest required")

    registry_path = baseline.ROOT / PROSPECTIVE_REGISTRY
    if registry_path.resolve() != registry_path:
        raise ValueError("ordinary fixed prospective registry required")
    mapping = {
        PROSPECTIVE_REGISTRY if source == ACTIVE_REGISTRY else source: destination
        for source, destination in plan["source_map"].items()
    }
    projected = {
        **candidate,
        "inputs_sha256": {
            PROSPECTIVE_REGISTRY if source == ACTIVE_REGISTRY else source: digest
            for source, digest in candidate["inputs_sha256"].items()
        },
        "source_map": mapping,
    }
    original_registry = implementation_registry.REGISTRY_PATH
    _RUNTIME_PROFILE_ACTIVE = True
    try:
        restricted_image.SOURCE_MAP = mapping
        implementation_registry.REGISTRY_PATH = registry_path
        if restricted_image.verify_inputs(
            projected
        ) != image_id or implementation_registry.load_registry() != parse_registry(registry):
            raise ValueError("projected runtime input or host registry binding differs")
        yield projected
    finally:
        implementation_registry.REGISTRY_PATH = original_registry
        restricted_image.SOURCE_MAP = SOURCE_MAP
        _RUNTIME_PROFILE_ACTIVE = False


BUILD_APPROVAL_ROOT = BUILD_ROOT.with_name("build-approval-02")
BUILD_CUSTODY = {
    "build-01-tid-after.jsonl": "sha256:6ef3934b7d831c933db2eb59a971c71879b8f34f28631f4189072ce4d260cf22",
    "build-01-tid-before.jsonl": "sha256:6ef3934b7d831c933db2eb59a971c71879b8f34f28631f4189072ce4d260cf22",
    "build-plan.json": "sha256:40c274bbc80cf0ac2d8e8a2e82637783da76db95d489b1feb1a070e5ac6d93a7",
    "build-receipt.json": "sha256:c2b265d923a2a13cf3db9d8b53ab299e28defa56e6e4968bb3303b53808ac996",
    "image-id": "sha256:48152056d45e2b86647421b118bc6f40b572a16ea1240f36567ddd7c18eddc0b",
    "image-manifest.json": "sha256:c451778389c3214a69cab69b095ffd7f11e12ea6cd4e24382bf18fd7ca541b39",
}
BUILD_APPROVAL = {
    "build-02-exact-activation.json": "sha256:8bc7eb2088a47511d6e117a40858f38f8fad29f34569d77e016b5d5c7420eeab",
    "build-02-exit.json": "sha256:556bd7782a477bf3f00406e93ef8c01ce35b799440a5e4c06b2d8c9cfdb09284",
    "build-02-image-inspect.json": "sha256:436ba804ba00c40ce2db09d9d8b8c7a35a04b3a33b9e4165a5a7f2eeb70e540e",
    "build-02-launch-authority.json": "sha256:093c20c7a2a614125ad45a75411a596e6aaa0f0262c33635c57588365f4ab1be",
    "build-02-launch.json": "sha256:bb8f4a6e1985fd8f5d5025ecc8d4c7e1e3f018dcf35625c672b8194b0ce8cf26",
    "build-02-lead-before-authority.json": "sha256:81a23ece7fb288b270cced4a80db9a848fa7a2656126a1b8867ac5b6a4ce8682",
    "build-02-lead-grant.json": "sha256:41b9ab07eed0ae1107efa16f891ed37a1db3fff99d6b3c3a8ad1050c4c75add3",
    "build-02-stdout.log": "sha256:5c12b029908e181460dff28674b82ed298ad7c00a952927caa4ee5f7e44877ca",
}
EXECUTION_ROOT = BUILD_ROOT.with_name("reference-execution-02")


def private_build_bytes(root: Path, expected: dict[str, str]) -> dict[str, bytes]:
    """Read only the bounded owner-private build evidence at its retained identity."""
    cached_builder.require(owned_directory(root), "private build custody directory unavailable")
    artifacts = {}
    for name, digest in expected.items():
        path = root / name
        cached_builder.require(
            path.resolve() == path and path.is_file() and path.stat().st_uid == os.getuid(),
            "private build custody file unavailable",
        )
        with path.open("rb") as source:
            raw = source.read(1_000_001)
        cached_builder.require(
            len(raw) <= 1_000_000 and common.digest(raw) == digest, "build custody identity differs"
        )
        artifacts[name] = raw
    return artifacts


def verify_build_authority(grant: dict[str, Any], material: dict[str, bytes]) -> None:
    initial = common.json_value(material["build-02-lead-before-authority.json"])
    fresh = common.json_value(material["build-02-launch-authority.json"])
    cached_builder.require(
        initial["ledger_head"] == grant["ledger_head"]
        and initial["server_time"] == grant["server_time"] <= fresh["server_time"]
        and grant["fresh_reviewer_session"] != grant["lease_session"],
        "replacement build reviewer or authority differs",
    )
    for status in (initial, fresh):
        (task,) = [row for row in status["tasks"] if row["id"] == "T068"]
        lease = task["lease"]
        cached_builder.require(
            task["state"] == "leased"
            and task["epoch"] == grant["lease_epoch"]
            and lease["actor"] == grant["lease_actor"]
            and lease["session"] == grant["lease_session"]
            and status["server_time"] < lease["expires_at"] == grant["lease_expires_at"],
            "replacement build did not retain exact live authority",
        )


def verify_replacement_image(
    manifest: dict[str, Any],
    observed: dict[str, Any],
    independently_inspected: dict[str, Any],
    image_identity: str,
    retired_identity: str,
) -> None:
    independent = dict(independently_inspected)
    on_build = independent.pop("OnBuild", False)
    cached_builder.require(
        (on_build is None or on_build == [])
        and independent == observed
        and image_identity == observed["Id"] == manifest["image_id"]
        and image_identity not in (retired_identity, manifest["dependency_base"]["image_id"])
        and observed["Architecture"] == "arm64"
        and observed["Config"]["User"] == "65532:65532"
        and manifest["runtime_verified"] is False,
        "replacement image identity, independent inspection, or runtime classification differs",
    )


def adopted_build() -> tuple[dict[str, Any], bytes, dict[str, Any]]:
    """Reconcile the reviewed replacement without reusing the failed image or running Docker."""
    custody = private_build_bytes(BUILD_ROOT, BUILD_CUSTODY)
    approval = private_build_bytes(BUILD_APPROVAL_ROOT, BUILD_APPROVAL)
    manifest = common.json_value(custody["image-manifest.json"])
    plan_raw = custody["build-plan.json"]
    receipt = common.json_value(custody["build-receipt.json"])
    grant = common.json_value(approval["build-02-lead-grant.json"])
    verify_build_authority(grant, approval)
    launch = common.json_value(approval["build-02-launch.json"])
    required = common.json_value(approval["build-02-exact-activation.json"])
    terminal = common.json_value(approval["build-02-exit.json"])
    operator_result = common.json_value(approval["build-02-stdout.log"])
    plan = common.json_value(plan_raw)
    events = receipt["events"]
    (reservation,) = [event for event in events if event["kind"] == "reservation"]
    (observed,) = [event["image"] for event in events if event["kind"] == "image_observed"]
    (sealed,) = [event["manifest"] for event in events if event["kind"] == "candidate_manifest"]
    (intent,) = [event for event in events if event["kind"] == "build_intent"]
    (start,) = [
        event
        for event in events
        if event["kind"] == "command_started" and event["argv"][5:7] == ["buildx", "build"]
    ]
    (finish,) = [
        event
        for event in events
        if event["kind"] == "command_finished" and event["argv"][5:7] == ["buildx", "build"]
    ]
    (preserved,) = [event for event in events if event["kind"] == "preservation"]
    capture = finish["capture"]
    cached_builder.require(
        receipt["complete"] is True
        and receipt["failure"] is None
        and receipt["automatic_retry"] is False
        and grant["task"] == "T068"
        and grant["authorized_attempts"] == 1
        and grant["build_launch_authorized"] is True
        and grant["execution_authorized"] is False
        and grant["retry_authorized"] is False
        and grant["publish_authorized"] is False
        and grant["private_build_root"] == str(BUILD_ROOT)
        and launch["automatic_retry"] is False
        and terminal["exit_code"] == 0
        and operator_result
        == {
            "receipt": str(BUILD_ROOT / "build-receipt.json"),
            "complete": True,
            "failure": None,
        }
        and all(
            launch[key] == required[key] == grant[key] for key in ("argv", "cwd", "env", "shell", "umask")
        )
        and launch["launch_grant_sha256"]
        == BUILD_APPROVAL["build-02-lead-grant.json"].removeprefix("sha256:")
        and launch["fresh_authority_sha256"]
        == BUILD_APPROVAL["build-02-launch-authority.json"].removeprefix("sha256:")
        and grant["authority_observation_sha256"]
        == BUILD_APPROVAL["build-02-lead-before-authority.json"].removeprefix("sha256:")
        and grant["activation_proposal_sha256"]
        == BUILD_APPROVAL["build-02-exact-activation.json"].removeprefix("sha256:")
        and launch["head"] == required["head"] == grant["head"] == reservation["head"]
        and intent["argv"]
        == start["argv"]
        == finish["argv"]
        == grant["docker_argv"]
        == build_argv(plan, BUILD_ROOT)
        and capture["returncode"] == 0
        and capture["client_reaped"] is True
        and capture["overflow"] is False
        and capture["timed_out"] is False
        and capture["input_error"] is None
        and preserved["unchanged"] is True
        and custody["build-01-tid-before.jsonl"] == custody["build-01-tid-after.jsonl"]
        and manifest == sealed
        and manifest["build_plan_sha256"] == common.digest(plan_raw) == reservation["plan_sha256"]
        and required["plan_sha256"]
        == grant["plan_sha256"]
        == reservation["plan_sha256"].removeprefix("sha256:")
        and required["driver_sha256"]
        == grant["driver_sha256"]
        == reservation["operator_sha256"].removeprefix("sha256:")
        and reservation["operator_sha256"] == plan["staging_driver_sha256"],
        "replacement build, custody, or private approval differs",
    )
    verify_replacement_image(
        manifest,
        observed,
        common.json_value(approval["build-02-image-inspect.json"]),
        custody["image-id"].decode().strip(),
        grant["retired_image"],
    )
    _, projected_files = build_context_plan()
    cached_builder.require(
        len(projected_files) == 22 and len(copied_directories(projected_files)) == 8,
        "replacement build context payload coverage differs",
    )
    verify_context(BUILD_ROOT / "context", projected_files)
    return manifest, plan_raw, grant


def execution_plan() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    preflight_plan, _ = verified_preflight()
    master, artifacts = baseline.verified_master()
    schedule = preflight_plan["schedule"]
    if len(schedule) != 13:
        raise ValueError("exact 13-pair schedule required")
    requests = []
    for index, row in enumerate(schedule):
        original = master["schedule"][index]
        suite = artifacts[original["suite_path"]]
        implementation = artifacts[original["reference_path"]]
        if (
            row["request_index"] != index
            or row["suite_sha256"] != common.digest(suite)
            or row["implementation_sha256"] != common.digest(implementation)
            or row["proposed_expected_outcome"] != original["proposed_expected_outcome"]
            or not 0 < row["case_count"] <= 10
        ):
            raise ValueError("T068 serial request binding differs")
        requests.append(ExecutionRequest(suite, implementation))
    manifest, build_plan, _ = adopted_build()
    with fixed_runtime_profile(manifest, build_plan):
        pass  # This verifies exact metadata and restores both selectors without Docker.
    return {
        "version": 1,
        "task": "T068",
        "evidence_type": "fixed serial curation reference validation",
        "build_authorized": False,
        "execution_authorized": EXECUTION_AUTHORIZED,
        "research_approval": False,
        "driver_sha256": common.digest(baseline.read(DRIVER)),
        "preflight_sha256": common.digest(common.encoded(preflight_plan)),
        "build_custody": BUILD_CUSTODY,
        "build_approval": BUILD_APPROVAL,
        "image_id": manifest["image_id"],
        "build_context_modes": common.json_value(build_plan)["context_modes"],
        "runtime_client_sha256": EXECUTION_CLIENT_SHA256,
        "case_counts": preflight_plan["case_counts"],
        "probe_count": 1,
        "request_count": 13,
        "limits": {
            "seconds": 10,
            "memory_bytes": 268435456,
            "cpus": 1,
            "pids": 32,
            "writable_bytes": 16777216,
            "output_bytes": 65536,
        },
        "private_destination": str(EXECUTION_ROOT),
        "schedule": schedule,
    }, requests


def verified_execution_plan() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    plan, requests = execution_plan()
    if common.encoded(plan) != baseline.read(EXECUTION_PLAN):
        raise ValueError("retained T068 execution plan differs")
    return plan, requests


def cleaned_runtime_receipt(item: dict[str, Any], image: str, seen: set[str]) -> str:
    container = item.get("container_id")
    capture = item.get("capture", {})
    raw = item.get("raw_output")
    cached_builder.require(
        isinstance(container, str)
        and re.fullmatch(r"[0-9a-f]{64}", container) is not None
        and container not in seen
        and item.get("image_id") == image
        and item.get("configuration_verified") is True
        and item.get("cleanup_confirmed") is True
        and item.get("boundary_verified") is True
        and item.get("removal_response_uncertain") is False
        and type(capture.get("returncode")) is int
        and capture["returncode"] == 0
        and capture.get("client_reaped") is True
        and capture.get("input_error") is None
        and capture.get("timed_out") is False
        and capture.get("overflow") is False
        and isinstance(raw, str)
        and len(raw) <= 65536
        and item.get("raw_output_encoding") == "latin-1"
        and hashlib.sha256(raw.encode("latin-1")).hexdigest() == item.get("output_sha256"),
        "unresolved runtime transport, boundary, or cleanup",
    )
    assert isinstance(container, str)
    return container


def reconcile_runtime_request(
    item: dict[str, Any],
    request: ExecutionRequest,
    expected: list[Any],
    image: str,
    profile_sha256: str,
    seen: set[str],
) -> str:
    container = cleaned_runtime_receipt(item, image, seen)
    outcome = item.get("outcome", {})
    provenance = outcome.get("runtime_provenance", {})
    capture = item["capture"]
    framed_length = len(frame_request(request))
    cached_builder.require(
        item.get("case") == "request"
        and item.get("execution_enabled") is True
        and type(capture.get("input_requested")) is int
        and type(capture.get("input_written")) is int
        and capture["input_requested"] == capture["input_written"] == framed_length
        and capture.get("input_complete") is True
        and all(type(outcome.get(key)) is int for key in ("collected", "passed", "failed", "skipped"))
        and outcome["skipped"] == 0
        and outcome.get("trusted_outer_completion") is True
        and provenance.get("image_id") == image
        and provenance.get("profile_sha256") == profile_sha256
        and provenance.get("container_id") == container
        and common.matched(item, request, expected, seen),
        "typed outcome or exact input reconciliation differs",
    )
    return container


def execute_references(
    reviewed_head: str,
    reviewed_operator_sha256: str,
    reviewed_plan_sha256: str,
    reviewed_client_sha256: str,
) -> dict[str, Any]:
    """One separately activated probe and serial run of the exact adopted image."""
    if not EXECUTION_AUTHORIZED:
        raise ValueError("T068 serial execution is not authorized")
    plan, requests = verified_execution_plan()
    plan_raw = common.encoded(plan)
    cached_builder.require(
        plan["execution_authorized"] is True
        and plan["build_authorized"] is False
        and plan["driver_sha256"] == reviewed_operator_sha256
        and common.digest(plan_raw) == reviewed_plan_sha256
        and plan["runtime_client_sha256"] == reviewed_client_sha256,
        "exact reviewed execution plan or operator differs",
    )
    verify_checkout(reviewed_head)
    manifest, build_plan, _ = adopted_build()
    client_sha256 = plan["runtime_client_sha256"]
    verify_local_tool(Path(cached_builder.DOCKER), client_sha256)
    cached_builder.require(
        shutil.which("docker") == cached_builder.DOCKER, "reviewed local Docker client required"
    )
    cached_builder.require(owned_directory(EXECUTION_ROOT.parent), "unsafe private execution parent")
    EXECUTION_ROOT.mkdir(mode=0o700)
    result = {
        "task": "T068",
        "complete": False,
        "research_approval": False,
        "automatic_retry": False,
        "planned_requests": 13,
        "planned_case_counts": plan["case_counts"],
        "probe_started": False,
        "probe_retained": False,
        "started_requests": 0,
        "retained_requests": 0,
        "matched_requests": 0,
        "unstarted_requests": 13,
        "unretained_requests": 13,
        "containers_cleaned": 0,
        "shared_services_unchanged": False,
        "remaining_course_containers": None,
        "reason": None,
    }

    def retain(name: str, value: Any) -> None:
        common.write_new(EXECUTION_ROOT, name, common.encoded(value))

    try:
        retain("plan.json", plan)
        retain("image.json", manifest)
        retain(
            "reservation.json",
            {
                "head": reviewed_head,
                "operator_sha256": reviewed_operator_sha256,
                "plan_sha256": reviewed_plan_sha256,
                "build_receipt_sha256": BUILD_CUSTODY["build-receipt.json"],
                "runtime_client_sha256": client_sha256,
            },
        )
        with fixed_runtime_profile(manifest, build_plan) as projected:
            if (
                restricted_launcher.verified_runtime is not _DEFAULT_RUNTIME[0]
                or restricted_launcher._run_one is not _DEFAULT_RUNTIME[1]
            ):
                raise ValueError("changed restricted runtime callable")
            runtime, run_one = _DEFAULT_RUNTIME
            with runtime(projected) as (control, image, profile, path, metadata):
                cached_builder.require(
                    control.base[0] == cached_builder.DOCKER
                    and control.base[-1] == cached_builder.ENDPOINT
                    and image == plan["image_id"],
                    "restricted environment binding differs",
                )
                retain("runtime.json", metadata)
                before = cached_builder.service_snapshot(
                    control, lambda raw: common.write_new(EXECUTION_ROOT, "services-before.jsonl", raw)
                )
                try:
                    retain("capacity.json", verified_capacity(control, before, EXECUTION_ROOT))
                    verify_checkout(reviewed_head)
                    verify_local_tool(Path(cached_builder.DOCKER), client_sha256)
                    retain("probe-intent.json", {"probe": True, "image_id": image})
                    result["probe_started"] = True
                    probe = run_one(control, image, profile, path, "probe", boundary_verified=False)
                    retain("probe.json", probe)
                    result["probe_retained"] = True
                    cached_builder.require(
                        probe.get("case") == "probe" and probe.get("execution_enabled") is False,
                        "missing fixed fresh probe",
                    )
                    seen = {cleaned_runtime_receipt(probe, image, set())}
                    result["containers_cleaned"] = 1
                    for request, row in zip(requests, plan["schedule"], strict=True):
                        index = row["request_index"]
                        retain(f"request-{index:02d}-intent.json", row)
                        result["started_requests"] += 1
                        result["unstarted_requests"] -= 1
                        item = run_one(
                            control, image, profile, path, "request", boundary_verified=True, request=request
                        )
                        retain(f"request-{index:02d}.json", item)
                        result["retained_requests"] += 1
                        result["unretained_requests"] -= 1
                        seen.add(
                            reconcile_runtime_request(
                                item,
                                request,
                                row["proposed_expected_outcome"],
                                image,
                                manifest["profile_sha256"],
                                seen,
                            )
                        )
                        result["matched_requests"] += 1
                        result["containers_cleaned"] = len(seen)
                finally:
                    after = cached_builder.service_snapshot(
                        control, lambda raw: common.write_new(EXECUTION_ROOT, "services-after.jsonl", raw)
                    )
                    result["shared_services_unchanged"] = before == after
                    require_no_course_containers(control)
                    result["remaining_course_containers"] = 0
                    cached_builder.require(
                        result["shared_services_unchanged"], "existing service state changed"
                    )
        verify_checkout(reviewed_head)
        current, current_requests = verified_execution_plan()
        cached_builder.require(
            common.encoded(current) == plan_raw and current_requests == requests, "execution inputs changed"
        )
        result["complete"] = result["matched_requests"] == 13 and result["containers_cleaned"] == 14
    except BaseException as error:
        result.update(complete=False, reason=result["reason"] or f"{type(error).__name__}: {error}")
    finally:
        retain("summary.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--execute", action="store_true")
    for argument in ("head", "operator-sha256", "plan-sha256", "client-sha256", "plugin-sha256"):
        parser.add_argument(f"--reviewed-{argument}", default="")
    args = parser.parse_args()
    if args.execute:
        result = execute_references(
            args.reviewed_head,
            args.reviewed_operator_sha256,
            args.reviewed_plan_sha256,
            args.reviewed_client_sha256,
        )
        print(json.dumps(result))
        return 0 if result["complete"] else 1
    if args.build:
        result = build_cached_image(
            args.reviewed_head,
            args.reviewed_operator_sha256,
            args.reviewed_plan_sha256,
            args.reviewed_client_sha256,
            args.reviewed_plugin_sha256,
        )
        print(json.dumps(result))
        return 0 if result["complete"] else 1
    plan, _ = verified_preflight()
    verified_build_context()
    print(json.dumps({"task": "T068", "requests": plan["request_count"], "cases": plan["case_counts"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
