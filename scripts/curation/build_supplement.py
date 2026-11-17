"""One reviewed cached image build for supplementary curation; never run a candidate."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, BinaryIO

from src.test_anchoring.execution.docker_probe import LABEL, capture
from src.test_anchoring.execution.implementation_registry import unique_object
from src.test_anchoring.execution.preflight import assess
from src.test_anchoring.execution.restricted_image import (
    BASE_IMAGE,
    DEPENDENCY_BASE,
    host_hashes,
    prepare_context,
    verify_manifest,
)
from src.test_anchoring.execution.restricted_launcher import DockerControl

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/validation-mbpp4/supplement-01"
DEVELOPMENT_RECORDS = "records/curation/development-reference-validation"
BATCH02_RECORDS = "records/curation/development-reference-batch-02-validation"
BATCH03_RECORDS = "records/curation/development-reference-batch-03-validation"
BATCH04_RECORDS = "records/curation/development-reference-batch-04-qualification"
SMALL_BATCH_RECORDS = "records/curation/development-small-batch-01-validation"
SMALL_BATCH_PRIVATE_BUILD = Path(
    "/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/T063/build-01"
)
BATCH04_PRIVATE_BUILD = Path(
    "/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/T057/build-01"
)
TARGETS = (
    "mbpp4-supplement",
    "development-references",
    "reference-batch02-subset",
    "reference-batch03",
    "reference-batch04-qualification",
    "development-small-batch01",
    "development-materials-batch02",
)
DOCKER = "/usr/local/bin/docker"
ENDPOINT = "unix:///Users/florinbrunner/.docker/run/docker.sock"
PLUGIN_DIRECTORY = Path("/Applications/Docker.app/Contents/Resources/cli-plugins")
BUILD_COMMAND = [
    DOCKER,
    "--config",
    "$BUILD/client",
    "--host",
    ENDPOINT,
    "buildx",
    "build",
    "--builder",
    "default",
    "--load",
    "--pull=false",
    "--network=default",
    "--progress=plain",
    "--iidfile",
    "$BUILD/image-id",
    "$BUILD/context",
]
SMALL_BATCH_BUILD_COMMAND = [
    "--network=none" if part == "--network=default" else part for part in BUILD_COMMAND
]
SMALL_BATCH_TAG_COMMAND = [
    *BUILD_COMMAND[:5],
    "image",
    "tag",
    DEPENDENCY_BASE["image_id"],
    DEPENDENCY_BASE["local_tag"],
]
TID_FORMAT = (
    '{"name":{{json .Name}},"id":"docker-container:{{.Id}}",'
    '"image":{{json .Image}},"running":{{json .State.Running}},'
    '"started_at":{{json .State.StartedAt}},"restart_count":{{json .RestartCount}},'
    '"health":{{with index .State "Health"}}{{json .Status}}{{else}}null{{end}},'
    '"mounts":[{{range $i,$m := .Mounts}}{{if $i}},{{end}}'
    '{"type":{{json $m.Type}},"source":{{json $m.Source}},'
    '"destination":{{json $m.Destination}},"rw":{{json $m.RW}}}{{end}}],'
    '"ports":{{json .NetworkSettings.Ports}},"restart_policy":{{json .HostConfig.RestartPolicy}}}'
)
IMAGE_FORMAT = (
    '{"Id":{{json .Id}},"Architecture":{{json .Architecture}},"Size":{{json .Size}},'
    '"Config":{"Labels":{{json .Config.Labels}},"User":{{json .Config.User}},'
    '"WorkingDir":{{json .Config.WorkingDir}},"Entrypoint":{{json .Config.Entrypoint}}}}'
)


def digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def ordinary_bytes(path: Path, limit: int = 4 * 1024 * 1024) -> bytes:
    require(
        not path.is_symlink() and path.is_file() and path.resolve().is_relative_to(ROOT.resolve()),
        "ordinary in-checkout file required",
    )
    with path.open("rb") as source:
        raw = source.read(limit + 1)
    require(len(raw) <= limit, "file exceeds byte bound")
    return raw


def memory_bytes(value: str) -> float:
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(B|kB|MB|GB|KiB|MiB|GiB)", value.strip())
    require(match is not None, "unrecognized Docker memory statistic")
    assert match is not None
    scale = {"B": 1, "kB": 1000, "MB": 10**6, "GB": 10**9, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}
    return float(match[1]) * scale[match[2]]


def service_snapshot(
    control: DockerControl, write_raw: Callable[[bytes], None] | None = None
) -> list[dict[str, Any]]:
    """Read only approved noncredential fields; optional callback retains exact JSONL bytes."""
    names = control.command(["ps", "-a", "--filter", "name=tid-", "--format", "{{.Names}}"])
    actual = sorted(names.decode().splitlines())
    historical = json.loads(ordinary_bytes(ROOT / "config/sandbox/reusable-build-02.json"))
    expected = sorted(item["name"].lstrip("/") for item in historical["tid_after"])
    require(actual == expected and bool(actual), "T+ID container set changed; review current baseline")
    raw = control.command(["inspect", "--format", TID_FORMAT, *actual])
    if write_raw is not None:
        write_raw(raw)
    records = [json.loads(line, object_pairs_hook=unique_object) for line in raw.splitlines()]
    require(
        len(records) == len(actual) and sorted(row["name"].lstrip("/") for row in records) == actual,
        "T+ID inspection identities differ",
    )
    return sorted(records, key=lambda row: row["name"])


class Receipt:
    """Flush each event; a crash leaves a reserved, visibly incomplete attempt."""

    def __init__(self, stream: BinaryIO) -> None:
        self.stream = stream
        self.first = True
        stream.write(b'{"version":1,"evidence_type":"supplementary curation image build","events":[\n')
        self.flush()

    def flush(self) -> None:
        self.stream.flush()
        os.fsync(self.stream.fileno())

    def event(self, kind: str, **value: Any) -> None:
        self.stream.write(b"" if self.first else b",\n")
        self.stream.write(
            json.dumps({"at": datetime.now(UTC).isoformat(), "kind": kind, **value}, sort_keys=True).encode()
        )
        self.first = False
        self.flush()

    def finish(self, *, complete: bool, failure: str | None) -> None:
        result = {
            "complete": complete,
            "failure": failure,
            "finished_at": datetime.now(UTC).isoformat(),
            "automatic_retry": False,
            "manifest_advanced": False,
        }
        self.stream.write(b"\n]," + json.dumps(result)[1:].encode() + b"\n")
        self.flush()
        os.fchmod(self.stream.fileno(), 0o444)


class BuildControl(DockerControl):
    """Bounded local control retaining every command result before interpretation."""

    def __init__(self, client: Path, receipt: Receipt, records: Path) -> None:
        super().__init__(
            [DOCKER, "--config", str(client), "--host", ENDPOINT],
            {"PATH": os.defpath, "HOME": str(client)},
        )
        self.receipt = receipt
        self.records = records
        self.inspections = 0

    def command(self, arguments: list[str], *, seconds: float = 10) -> bytes:
        argv = [*self.base, *arguments]
        self.receipt.event("command_started", argv=argv)
        started = time.monotonic()
        result = capture(argv, env=self.env, seconds=seconds)
        flags = asdict(result)
        flags.pop("output")
        output: dict[str, Any] = {"raw_output_latin1": result.output.decode("latin-1")}
        if arguments[:3] == ["inspect", "--format", TID_FORMAT]:
            require(self.inspections < 2, "unexpected repeated service inspection")
            suffix = "before" if self.inspections == 0 else "after"
            path = self.records / f"build-01-tid-{suffix}.jsonl"
            with path.open("xb") as stream:
                stream.write(result.output)
                stream.flush()
                os.fsync(stream.fileno())
                os.fchmod(stream.fileno(), 0o444)
            self.inspections += 1
            output = {
                "raw_output_path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                "raw_output_encoding": "bytes",
            }
        self.receipt.event(
            "command_finished",
            argv=argv,
            capture=flags,
            elapsed_seconds=time.monotonic() - started,
            output_sha256=digest(result.output),
            **output,
        )
        require(
            result.returncode == 0
            and not result.timed_out
            and not result.overflow
            and result.client_reaped
            and result.input_error is None,
            "bounded Docker command failed or incomplete",
        )
        return result.output


def require_local_builder(raw: bytes) -> None:
    """Read the stable header of installed Buildx's bounded plain-text inspection."""
    header = raw.decode("utf-8").partition("\nNodes:")[0]
    names = re.findall(r"(?m)^Name:[ \t]*(\S+)[ \t]*$", header)
    drivers = re.findall(r"(?m)^Driver:[ \t]*(\S+)[ \t]*$", header)
    require(
        names == ["default"] and drivers == ["docker"],
        "only the existing default local image-store builder is permitted",
    )


def prepare_cached_dependency(control: DockerControl, plan: dict[str, Any]) -> None:
    """New fixed target only: verified installed dependencies, no installer or download path."""
    require(plan["dependency_base"] == DEPENDENCY_BASE, "reviewed cached dependency identity differs")
    require(
        plan["dependency_tag_command"] == SMALL_BATCH_TAG_COMMAND,
        "reviewed cached dependency tag command differs",
    )
    qualified_path = (
        "records/curation/development-small-batch-01-validation/image.json"
        if plan.get("build_target") == "development-materials-batch02"
        else "records/curation/development-reference-batch-04-qualification/image.json"
    )
    qualified_raw = ordinary_bytes(ROOT / qualified_path)
    require(
        digest(qualified_raw) == DEPENDENCY_BASE["qualification_manifest_sha256"],
        "qualified dependency manifest differs",
    )
    qualified = json.loads(qualified_raw, object_pairs_hook=unique_object)
    require(
        qualified["image_id"] == DEPENDENCY_BASE["image_id"]
        and plan["inputs_sha256"]["requirements/sandbox.txt"]
        == qualified["inputs_sha256"]["requirements/sandbox.txt"],
        "cached dependency lock differs; no install fallback",
    )
    identity, tag = DEPENDENCY_BASE["image_id"], DEPENDENCY_BASE["local_tag"]
    observed = control.metadata(["image", "inspect", "--format", IMAGE_FORMAT, identity])
    require(
        observed["Id"] == identity
        and observed["Architecture"] == "arm64"
        and observed["Config"]["Labels"].get("org.gatech.team18.task") == "T002"
        and observed["Config"]["User"] == "65532:65532"
        and observed["Config"]["WorkingDir"] == "/tmp"
        and observed["Config"]["Entrypoint"] == ["/usr/bin/env"],
        "qualified local dependency image missing or changed",
    )
    tags = control.command(["image", "ls", "--format", "{{.Repository}}:{{.Tag}}"]).decode().splitlines()
    if tag not in tags:
        control.command(["image", "tag", identity, tag])
    require(
        control.metadata(["image", "inspect", "--format", IMAGE_FORMAT, tag])["Id"] == identity,
        "owned dependency tag differs; never overwrite another image",
    )


def _build(
    reviewed_operator_sha256: str, reviewed_plan_sha256: str, *, target: str = "mbpp4-supplement"
) -> dict[str, Any]:
    """Build once from exact reviewed bytes; never update an image manifest or run Python in it."""
    require(target in TARGETS, "unknown fixed build target")
    records_name = {
        "mbpp4-supplement": RECORDS,
        "development-references": DEVELOPMENT_RECORDS,
        "reference-batch02-subset": BATCH02_RECORDS,
        "reference-batch03": BATCH03_RECORDS,
        "reference-batch04-qualification": BATCH04_RECORDS,
        "development-small-batch01": SMALL_BATCH_RECORDS,
        "development-materials-batch02": "records/curation/development-materials-batch-02-validation",
    }[target]
    plan_name = "plan.json" if target == "mbpp4-supplement" else "execution-plan.json"
    receipt_name = "build-02.json" if target == "development-materials-batch02" else "build-01.json"
    operator = ordinary_bytes(Path(__file__))
    require(digest(operator) == reviewed_operator_sha256, "operator differs from reviewed bytes")
    records = ROOT / records_name
    require(
        records.is_dir() and not records.is_symlink() and records.resolve().is_relative_to(ROOT.resolve()),
        "ordinary in-checkout records directory required",
    )
    plan_raw = ordinary_bytes(records / plan_name)
    require(digest(plan_raw) == reviewed_plan_sha256, "plan differs from reviewed bytes")
    plan = json.loads(plan_raw, object_pairs_hook=unique_object)
    if target != "mbpp4-supplement":
        require(plan["build_target"] == target, "reviewed build target differs")
        require(plan["build_authorized"] is True, "development reference build is not authorized")
    require(plan["build_operator_sha256"] == digest(operator), "plan pins a different operator")
    build_command = (
        SMALL_BATCH_BUILD_COMMAND
        if target in {"development-small-batch01", "development-materials-batch02"}
        else BUILD_COMMAND
    )
    require(plan["build_command"] == build_command, "build command differs from reviewed recipe")
    require(plan["base_image"] == BASE_IMAGE, "base differs from reviewed recipe")
    if target == "development-materials-batch02":
        from src.test_anchoring.execution.restricted_image import SOURCE_MAP

        require(plan["source_map"] == SOURCE_MAP, "fixed source destination map differs")
    minimal_env = {"PATH": os.defpath, "HOME": str(ROOT / ".agent-state")}
    located = capture(
        ["/usr/bin/git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        env=minimal_env,
    )
    require(
        located.returncode == 0 and not located.timed_out and not located.overflow and located.client_reaped,
        "cannot locate shared sandbox lock",
    )
    git_dir = Path(located.output.decode().strip())
    require(git_dir.is_absolute() and git_dir.is_dir(), "invalid common Git directory")
    with (git_dir / "team18-sandbox.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if target in {
            "reference-batch04-qualification",
            "development-small-batch01",
            "development-materials-batch02",
        }:
            private_build = (
                BATCH04_PRIVATE_BUILD
                if target == "reference-batch04-qualification"
                else SMALL_BATCH_PRIVATE_BUILD
            )
            if target == "development-materials-batch02":
                private_build = Path(
                    "/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/T065/build-02"
                )
            require(
                private_build.resolve() == private_build and private_build.parent.is_dir(),
                "ordinary fixed private evidence parent required",
            )
            private_build.mkdir(mode=0o700)
            records = private_build
        with (records / receipt_name).open("xb") as stream:
            receipt = Receipt(stream)
            receipt.event(
                "reservation",
                operator_sha256=reviewed_operator_sha256,
                operator_path="scripts/curation/build_supplement.py",
                plan_sha256=reviewed_plan_sha256,
                research_approval=False,
                build_target=target,
                automatic_retry=False,
                note="Exclusive attempt. Partial evidence remains reserved; no automatic retry.",
            )
            context_root: Path | None = None
            control: BuildControl | None = None
            before: list[dict[str, Any]] | None = None
            complete = launched = False
            failure: str | None = None
            try:
                for label, arguments in (
                    ("source_commit", ["log", "-1", "--format=git:%H"]),
                    ("checkout_status", ["status", "--porcelain", "--untracked-files=all"]),
                ):
                    result = capture(["/usr/bin/git", "-C", str(ROOT), *arguments], env=minimal_env)
                    flags = asdict(result)
                    flags.pop("output")
                    receipt.event(
                        label,
                        capture=flags,
                        raw_output_latin1=result.output.decode("latin-1"),
                        output_sha256=digest(result.output),
                    )
                    require(
                        result.returncode == 0
                        and not result.timed_out
                        and not result.overflow
                        and result.client_reaped,
                        "source identity check failed",
                    )
                    if label == "checkout_status":
                        allowed = {f"?? {records_name}/build-01.json"}
                        require(set(result.output.decode().splitlines()) <= allowed, "checkout has changes")
                require(host_hashes() == plan["host_inputs_sha256"], "host control inputs changed")
                require(
                    hashlib.sha256(ordinary_bytes(ROOT / "config/sandbox/seccomp.json")).hexdigest()
                    == plan["profile_sha256"],
                    "sandbox profile changed",
                )
                (ROOT / ".agent-state").mkdir(exist_ok=True)
                context_root = Path(tempfile.mkdtemp(prefix=f"{target}-build-01-", dir=ROOT / ".agent-state"))
                client = context_root / "client"
                client.mkdir(mode=0o700)
                plugin = PLUGIN_DIRECTORY / "docker-buildx"
                require(plugin.is_file(), "existing Docker Desktop Buildx plugin missing")
                config = {"cliPluginsExtraDirs": [str(PLUGIN_DIRECTORY)]}
                (client / "config.json").write_text(json.dumps(config))
                receipt.event(
                    "credential_free_client", config=config, plugin_sha256=digest(plugin.read_bytes())
                )
                context = context_root / "context"
                context.mkdir(mode=0o700)
                require(prepare_context(context) == plan["inputs_sha256"], "image inputs changed")
                control = BuildControl(client, receipt, records)
                before = service_snapshot(control)
                require(
                    all(row["running"] is True and row["health"] in (None, "healthy") for row in before),
                    "T+ID service already stopped or unhealthy",
                )
                require(
                    not control.command(["ps", "-aq", "--filter", f"label={LABEL}"]).strip(),
                    "another course container exists",
                )
                server = control.metadata(["version", "--format", "{{json .Server}}"])
                security = control.metadata(["info", "--format", "{{json .SecurityOptions}}"])
                require(
                    not assess(server, security)["runtime_blockers"], "current Docker platform is blocked"
                )
                daemon = control.metadata(["info", "--format", '{"memory":{{.MemTotal}},"cpus":{{.NCPU}}}'])
                stats = [
                    json.loads(line)
                    for line in control.command(
                        [
                            "stats",
                            "--no-stream",
                            "--format",
                            '{"name":{{json .Name}},"cpu":{{json .CPUPerc}},"memory":{{json .MemUsage}}}',
                        ]
                    ).splitlines()
                ]
                require(
                    {row["name"].lstrip("/") for row in before} <= {row["name"] for row in stats},
                    "capacity statistics omit a running T+ID service",
                )
                spare_memory = daemon["memory"] - sum(
                    memory_bytes(row["memory"].split("/")[0]) for row in stats
                )
                spare_cpus = daemon["cpus"] - sum(float(row["cpu"].removesuffix("%")) / 100 for row in stats)
                free_disk = shutil.disk_usage(ROOT).free
                receipt.event(
                    "capacity",
                    spare_memory_estimate=spare_memory,
                    spare_cpus_estimate=spare_cpus,
                    host_disk_free_bytes=free_disk,
                    minimums={
                        "spare_memory_bytes": 2 * 1024**3,
                        "spare_cpus": 2,
                        "host_disk_free_bytes": 5 * 1024**3,
                    },
                    limitation="Sampled container usage is not a reservation; host free disk does not establish Docker disk-image free space.",
                )
                require(
                    spare_memory >= 2 * 1024**3 and spare_cpus >= 2 and free_disk >= 5 * 1024**3,
                    "insufficient observed spare capacity for one small cached build",
                )
                control.command(["buildx", "version"])
                if target in {"development-small-batch01", "development-materials-batch02"}:
                    require_local_builder(control.command(["buildx", "inspect", "default"]))
                    prepare_cached_dependency(control, plan)
                else:
                    cache = [
                        json.loads(line)
                        for line in control.command(
                            ["buildx", "du", "--builder", "default", "--format", "json"]
                        ).splitlines()
                    ]
                    require(
                        any(
                            row.get("Description") == "pulled from docker.io/library/" + BASE_IMAGE
                            and row.get("Mutable") is False
                            for row in cache
                        ),
                        "exact pinned base absent from current BuildKit cache",
                    )
                arguments = [part.replace("$BUILD", str(context_root)) for part in build_command[5:]]
                receipt.event(
                    "build_intent",
                    command_template=build_command,
                    timeout_semantics="Client termination does not establish daemon cancellation; no automatic retry.",
                    build_network="None; COPY-only derivative of exact verified installed dependency image, no RUN/install/download path."
                    if target in {"development-small-batch01", "development-materials-batch02"}
                    else "Default only for unchanged hash-locked dependencies; no request runtime is launched.",
                )
                launched = True
                control.command(arguments)
                identity_file = context_root / "image-id"
                require(identity_file.is_file() and not identity_file.is_symlink(), "image identity absent")
                identity = identity_file.read_bytes()
                require(len(identity) <= 80, "image identity exceeds bound")
                image_id = identity.decode().strip()
                require(re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) is not None, "invalid image identity")
                image = control.metadata(["image", "inspect", "--format", IMAGE_FORMAT, image_id])
                manifest = {
                    key: plan[key]
                    for key in ("base_image", "inputs_sha256", "host_inputs_sha256", "profile_sha256")
                }
                if target in {"development-small-batch01", "development-materials-batch02"}:
                    require(
                        control.metadata(
                            ["image", "inspect", "--format", IMAGE_FORMAT, DEPENDENCY_BASE["local_tag"]]
                        )["Id"]
                        == DEPENDENCY_BASE["image_id"],
                        "dependency tag changed during build",
                    )
                    manifest["dependency_base"] = plan["dependency_base"]
                if target == "development-materials-batch02":
                    manifest["source_map"] = plan["source_map"]
                manifest["image_id"] = image_id
                verify_manifest(manifest, image)
                require(
                    image["Config"]["User"] == "65532:65532"
                    and image["Config"]["WorkingDir"] == "/tmp"
                    and image["Config"]["Entrypoint"] == ["/usr/bin/env"],
                    "built image runtime configuration differs",
                )
                receipt.event(
                    "image_verified", observed=image, candidate_manifest=manifest, runtime_verified=False
                )
                complete = True
            except BaseException as error:
                failure = f"{type(error).__name__}: {error}"
                receipt.event(
                    "failure",
                    error=failure,
                    build_started=launched,
                    daemon_build_state="unresolved; reconcile before retry" if launched else "not launched",
                )
            finally:
                if control is not None and before is not None:
                    try:
                        after = service_snapshot(control)
                        remaining = control.command(["ps", "-aq", "--no-trunc", "--filter", f"label={LABEL}"])
                        receipt.event(
                            "preservation",
                            tid_unchanged=after == before,
                            remaining_course_containers=[
                                "docker-container:" + line for line in remaining.decode().splitlines()
                            ],
                        )
                        require(
                            after == before and not remaining.strip(),
                            "services changed or course containers remain",
                        )
                    except BaseException as error:
                        complete = False
                        failure = failure or f"{type(error).__name__}: {error}"
                        receipt.event("postflight_failure", error=f"{type(error).__name__}: {error}")
                if context_root is not None:
                    if complete or not launched:
                        try:
                            shutil.rmtree(context_root)
                            receipt.event("owned_context_removed", path=str(context_root))
                        except OSError as error:
                            complete = False
                            failure = failure or f"owned context cleanup: {error}"
                            receipt.event("owned_context_retained", path=str(context_root), error=str(error))
                    else:
                        receipt.event(
                            "owned_context_retained",
                            path=str(context_root),
                            next_action="Lead reconciles daemon build state before removing this context or authorizing another attempt.",
                        )
                receipt.finish(complete=complete, failure=failure)
    return {
        "receipt": str(records / receipt_name)
        if target
        in {"reference-batch04-qualification", "development-small-batch01", "development-materials-batch02"}
        else f"{records_name}/build-01.json",
        "complete": complete,
        "failure": failure,
    }


def build(
    reviewed_operator_sha256: str, reviewed_plan_sha256: str, *, target: str = "mbpp4-supplement"
) -> dict[str, Any]:
    """Keep historical targets unchanged; use one fixed additional T065 profile."""
    if target == "development-materials-batch02":
        from scripts.curation import development_materials_batch02 as remaining

        with remaining.image_profile():
            return _build(reviewed_operator_sha256, reviewed_plan_sha256, target=target)
    return _build(reviewed_operator_sha256, reviewed_plan_sha256, target=target)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewed-operator-sha256", required=True)
    parser.add_argument("--reviewed-plan-sha256", required=True)
    parser.add_argument("--target", choices=TARGETS, default="mbpp4-supplement")
    args = parser.parse_args()
    result = build(args.reviewed_operator_sha256, args.reviewed_plan_sha256, target=args.target)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    from scripts.curation import build_supplement as canonical_builder

    raise SystemExit(canonical_builder.main())
