"""Owner-manual preparation, launch and reconciliation of one reviewed CPU attempt.

Preparation is local. Operational modes require the approved plan, exact engineering
review record and interactive owner terminal. No import/help action connects. The
three authority requests are fixed protocol stages, not remotely supplied commands.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import inspect
import json
import math
import os
import re
import selectors
import subprocess
import sys
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

from scripts.slurm import pace_export as export
from scripts.slurm import pace_launch as launch
from scripts.slurm import pace_provision as provision
from scripts.slurm import pace_runtime as runtime
from scripts.slurm import pace_wheels as wheels

REPO = "florinbrunner/python-test-anchoring"
MODES = ("launch", "reconcile", "cancel")
PHASES = ("root", "submit", "release")
MAX_REQUEST = 16_200_000
MAX_RESULT = 65_536
MAX_STATUS = launch.MAX_AUTHORITY_SOURCE
RUNNER_PATH = "scripts/slurm/pace_provision_runner.py"
SCHEDULER_PATH = "scripts/slurm/pace_cpu_scheduler.py"


def canonical(value: Any) -> bytes:
    return launch.canonical(value)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def decode(raw: bytes) -> dict[str, Any]:
    value = json.loads(raw, object_pairs_hook=launch._unique_object)
    if type(value) is not dict or canonical(value) != raw:
        raise ValueError("Noncanonical runner record")
    return value


def _write(path: Path, raw: bytes) -> None:
    if len(raw) > MAX_REQUEST:
        raise ValueError("Runner artifact exceeds bound")
    parent = wheels._directory(path.parent, private=True)
    try:
        fd = os.open(path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), 0o444)
        os.fsync(parent)
    finally:
        os.close(parent)


def _bounded(argv: list[str], cwd: Path, *, limit: int, deadline: float) -> bytes:
    """Bound trusted local CLI; clean its group on failure, discard stderr/auth text."""
    deadline = min(deadline, time.monotonic() + 25)
    if not math.isfinite(deadline) or deadline <= time.monotonic():
        raise TimeoutError("Local authority acquisition timed out")
    process = subprocess.Popen(
        argv,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    output = bytearray()
    reaped_normally = False
    assert process.stdout is not None
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Local authority acquisition timed out")
                if not selector.select(min(remaining, 0.2)):
                    continue
                data = os.read(process.stdout.fileno(), 8192)
                if not data:
                    selector.unregister(process.stdout)
                output.extend(data)
                if len(output) > limit:
                    raise ValueError("Local authority acquisition exceeds bound")
        # This is a trusted local CLI, not remote hostile-code supervision.
        # EOF may precede interpreter teardown: allow normal exit within the
        # same bound. Once reaped, never signal a potentially reused group ID.
        process.wait(timeout=max(0.001, deadline - time.monotonic()))
        reaped_normally = True
    except subprocess.TimeoutExpired:
        raise TimeoutError("Local authority acquisition timed out") from None
    finally:
        if not reaped_normally:
            signalled, reaped = runtime._stop(process)
            if not signalled or not reaped:
                raise ValueError("Local authority cleanup is incomplete")
        process.stdout.close()
    if process.returncode:
        raise ValueError("Local authority acquisition failed")
    if time.monotonic() >= deadline:
        raise TimeoutError("Local authority acquisition timed out")
    return bytes(output)


def actual_status(main: Path, *, deadline: float) -> bytes:
    """Acquire actual CLI bytes; all calls share the owner's session deadline."""
    if _bounded(["git", "branch", "--show-current"], main, limit=128, deadline=deadline).strip() != b"main":
        raise ValueError("Coordination checkout must be main")
    if _bounded(["git", "status", "--porcelain"], main, limit=8192, deadline=deadline).strip():
        raise ValueError("Coordination checkout is not clean")
    head = _bounded(["git", "rev-parse", "HEAD"], main, limit=128, deadline=deadline).strip()
    remote = _bounded(
        ["git", "ls-remote", "origin", "refs/heads/main"], main, limit=256, deadline=deadline
    ).split()
    if len(remote) != 2 or remote[0] != head or remote[1] != b"refs/heads/main":
        raise ValueError("Coordination main is not current")
    config = json.loads(wheels._read(main / "config/repository.json", 16_384))
    if config.get("repository") != REPO:
        raise ValueError("Unexpected coordination repository")
    return _bounded(
        [sys.executable, "-m", "coordination.cli", "status"], main, limit=MAX_STATUS, deadline=deadline
    )


def _plan_source(plan: bytes, *, approved: bool) -> str:
    value = json.loads(plan, object_pairs_hook=launch._unique_object)
    proposal = value.get("home_adoption_proposal", {})
    source = proposal.get("owner_decision")
    if value.get("task") != "T030" or value.get("course_root") != str(provision.COURSE):
        raise ValueError("Plan does not bind the fixed course scope")
    if approved and (
        proposal.get("authorized") is not True
        or not isinstance(source, str)
        or re.fullmatch(r"(?:https://|codex://)[^\s]+", source) is None
    ):
        raise ValueError("Reviewed home plan has no original-source-bound owner authorization")
    return source if isinstance(source, str) else "pending"


def _request(package: Path, mode: str) -> tuple[dict[str, Any], bytes]:
    if mode not in MODES:
        raise ValueError("Unknown runner mode")
    raw = wheels._read(package / f"request-{mode}.json", MAX_REQUEST)
    request = decode(raw)
    if request.get("version") != 1 or request.get("mode") != mode:
        raise ValueError("Prepared request mode differs")
    launch.validate_intent(request["intent"])
    if str(uuid.UUID(request["operation"])) != request["operation"]:
        raise ValueError("Invalid prepared operation")
    plan = base64.b64decode(request["plan"], validate=True)
    if digest(plan) != request["intent"]["reviewed_plan_sha256"]:
        raise ValueError("Prepared plan changed")
    return request, raw


def _loader_source() -> str:
    # All sources arrive through the independently length/hash-bound upload. The
    # loader then checks every fixed source against the independently bound intent.
    body = """
import base64,hashlib,importlib.abc,importlib.util,json,sys,types
request=json.loads(verified_payload)
intent=request['intent']
sources={name:base64.b64decode(raw,validate=True) for name,raw in request['modules'].items()}
expected={name for name in intent['input_files'] if name.endswith('.py')}
assert set(sources)==expected
for name,raw in sources.items():
 assert hashlib.sha256(raw).hexdigest()==intent['input_files'][name]
module_names={name[:-3].replace('/','.') if not name.endswith('/__init__.py') else name[:-12].replace('/','.') : name for name in sources}
class FixedLoader(importlib.abc.MetaPathFinder,importlib.abc.Loader):
 def find_spec(self,fullname,path=None,target=None):
  if fullname in module_names:
   return importlib.util.spec_from_loader(fullname,self,is_package=module_names[fullname].endswith('/__init__.py'))
  return None
 def create_module(self,spec): return None
 def exec_module(self,module):
  name=module_names[module.__name__]
  module.__file__=intent['course_root']+'/checkouts/pilot/'+name
  exec(compile(sources[name],module.__file__,'exec'),module.__dict__)
pkg=types.ModuleType('scripts');pkg.__path__=[];sys.modules['scripts']=pkg
sys.meta_path.insert(0,FixedLoader())
from scripts.slurm.pace_provision_runner import remote_main
remote_main(request,sources)
"""
    # Import/validation failures must not print an unframed traceback through the
    # merged SSH PTY. Only fixed fields are emitted; no exception text is retained.
    return (
        "\ntry:\n"
        + "\n".join(" " + line for line in body.splitlines())
        + """
except Exception:
 result={'version':1,'operation':request['operation'],'attempt_id':request['intent']['attempt_id'],'mode':request['mode'],'status':'needs_reconciliation','termination':'unverified','error_type':'LoaderError'}
 raw=(json.dumps(result,sort_keys=True,separators=(',',':'))+'\\n').encode()
 sys.stdout.buffer.write(('TEAM18-RESULT '+request['operation']+' '+hashlib.sha256(raw).hexdigest()+' ').encode()+base64.b64encode(raw)+b'\\n')
 sys.stdout.buffer.flush()
"""
    )


def prepared_command(raw: bytes, operation: str) -> tuple[str, list[str]]:
    from scripts.slurm import pace_manual_transport as transport

    spec = transport.TransferSpec(operation, len(raw), digest(raw))
    source = transport.bootstrap_source(spec) + _loader_source()
    # The gateway starts with its system Python. Validate the fixed executable
    # under that interpreter before handing off to the observed Python 3.11.
    trusted = inspect.getsource(provision.metadata.trusted_executable)
    wrapper = (
        "from __future__ import annotations\nimport os,stat\nfrom pathlib import Path\n"
        + trusted
        + "\np=Path("
        + repr(str(provision.metadata.KNOWN_PYTHON))
        + ")\n"
        + "assert trusted_executable(p)\nos.execv(str(p),[str(p),'-I','-S','-B','-c',"
        + repr(source)
        + "])\n"
    )
    return source, transport.upload_command(wrapper)


def prepare(
    source: Path,
    destination: Path,
    *,
    allocation_evidence: Path,
    allocation_evidence_sha256: str,
    allocation_justification: str,
) -> Path:
    """Create reviewable local artifacts, including a still-disabled proposal."""
    plan_path = source / "records/compute/pace-provisioning-plan.json"
    plan = wheels._read(plan_path, launch.MAX_AUTHORITY_SOURCE)
    _plan_source(plan, approved=False)
    committed_plan_blob = (
        export._git(
            source, ["rev-parse", "HEAD:records/compute/pace-provisioning-plan.json"], time.monotonic() + 20
        )
        .decode()
        .strip()
    )
    actual_plan_blob = hashlib.sha1(b"blob " + str(len(plan)).encode() + b"\0" + plan).hexdigest()
    if actual_plan_blob != committed_plan_blob:
        raise ValueError("Plan differs from the committed source")
    parent = wheels._directory(destination.parent, private=True)
    try:
        os.mkdir(destination.name, 0o700, dir_fd=parent)
    finally:
        os.close(parent)
    evidence = json.loads(wheels._read(allocation_evidence, export.MAX_EVIDENCE_BYTES))
    bundle = export.export_prepared(
        source,
        destination / "bundle",
        allocation_unit_upper_bound=evidence["allocation_unit_upper_bound"],
        allocation_evidence=allocation_evidence,
        allocation_evidence_sha256=allocation_evidence_sha256,
        allocation_justification=allocation_justification,
    )
    intent = launch.make_intent(
        bundle.bundle,
        manifest_sha256=bundle.manifest_sha256,
        authority_actor=launch.REVIEW_RESERVATION[0],
        session=launch.REVIEW_RESERVATION[1],
        epoch=launch.REVIEW_RESERVATION[2],
        attempt_id=str(uuid.uuid4()),
        reviewed_plan_sha256=digest(plan),
    )
    payload = launch.pack_transport(bundle.bundle, manifest_sha256=bundle.manifest_sha256, intent=intent)
    modules = {
        name: base64.b64encode(wheels._read(source / name)).decode()
        for name in provision.FILES
        if name.endswith(".py")
    }
    requests, commands = {}, {}
    for mode in MODES:
        request: dict[str, Any] = {
            "version": 1,
            "mode": mode,
            "operation": str(uuid.uuid4()),
            "intent": intent,
            "plan": base64.b64encode(plan).decode(),
            "transport": base64.b64encode(payload).decode(),
            "modules": modules,
        }
        raw = canonical(request)
        if len(raw) > MAX_REQUEST:
            raise ValueError("Prepared runner request exceeds bound")
        program, argv = prepared_command(raw, request["operation"])
        _write(destination / f"request-{mode}.json", raw)
        _write(
            destination / f"command-{mode}.json",
            canonical({"argv": argv, "source_sha256": digest(program.encode())}),
        )
        requests[mode], commands[mode] = digest(raw), digest(canonical(argv))
    manifest = {
        "version": 1,
        "task": "T030",
        "source_commit": bundle.source_commit,
        "plan_sha256": digest(plan),
        "intent_sha256": digest(canonical(intent)),
        "requests": requests,
        "commands": commands,
    }
    _write(destination / "manifest.json", canonical(manifest))
    _write(
        destination / "review-requirements.json",
        canonical(
            {
                "version": 1,
                "task": "T030",
                "manifest_sha256": digest(canonical(manifest)),
                "source_commit": bundle.source_commit,
                "verdict": "accept",
            }
        ),
    )
    return destination


def _verify_review(
    package: Path,
    review_path: Path,
    main: Path,
    *,
    deadline: float,
    excluded_sessions: tuple[str, ...] = (),
    requirements: dict[str, Any] | None = None,
) -> dict[str, Any]:
    review = decode(wheels._read(review_path, MAX_RESULT))
    required = (
        requirements
        if requirements is not None
        else decode(wheels._read(package / "review-requirements.json", MAX_RESULT))
    )
    if set(review) != set(required) | {"reviewer_session", "review_source"} or any(
        review.get(k) != v for k, v in required.items()
    ):
        raise ValueError("Engineering review does not bind prepared command set")
    reviewer = review["reviewer_session"]
    if str(uuid.UUID(reviewer)) != reviewer or reviewer in {
        launch.REVIEW_RESERVATION[1],
        "f792b533-74a2-4568-b332-e54c7ca96368",
        *excluded_sessions,
    }:
        raise ValueError("Engineering review requires a distinct reviewer session")
    match = re.fullmatch(
        r"https://github.com/florinbrunner/python-test-anchoring/pull/110#issuecomment-([1-9][0-9]*)",
        review["review_source"],
    )
    if match is None:
        raise ValueError("Engineering review source must be the existing PR110 comment")
    comment = json.loads(
        _bounded(
            ["gh", "api", f"repos/{REPO}/issues/comments/{match[1]}"],
            main,
            limit=MAX_STATUS,
            deadline=deadline,
        )
    )
    reviewed = {key: value for key, value in review.items() if key != "review_source"}
    marker = "T030 command review SHA256: " + digest(canonical(reviewed))
    if (
        comment.get("user", {}).get("login") != "florinbrunner"
        or marker not in comment.get("body", "").splitlines()
    ):
        raise ValueError("Original engineering review comment no longer matches")
    return review


def _status_frame(operation: str, phase: str, raw: bytes) -> bytes:
    if not 0 < len(raw) <= MAX_STATUS:
        raise ValueError("Authority snapshot exceeds bound")
    header = f"TEAM18-STATUS {operation} {phase} {len(raw)} {digest(raw)}\n".encode()
    body = b"\n".join(base64.b64encode(raw[start : start + 384]) for start in range(0, len(raw), 384))
    return header + body + f"\nTEAM18-STATUS-END {operation} {phase}\n".encode()


class AuthorityReplies:
    """Answer only ordered, exact operation-bound source requests after upload."""

    def __init__(self, request: dict[str, Any], acquire: Callable[[], bytes]) -> None:
        self.request, self.acquire = request, acquire
        self.pending = bytearray()
        self.phase = 0
        self.result: dict[str, Any] | None = None
        self.upload_verified = False
        self.diagnostics: list[str] = []

    def feed(self, raw: bytes) -> bytes:
        # The relay invokes this callback only after exact upload completion.
        self.upload_verified = True
        self.pending.extend(raw)
        if len(self.pending) > MAX_RESULT * 2:
            raise ValueError("Runner application output exceeds bound")
        replies = bytearray()
        while b"\n" in self.pending:
            line, _, rest = self.pending.partition(b"\n")
            self.pending = bytearray(rest)
            line = line.removesuffix(b"\r")
            if not line:
                continue
            if line.startswith(b"TEAM18-AUTH "):
                if self.result is not None or self.request["mode"] != "launch" or self.phase >= len(PHASES):
                    raise ValueError("Unexpected authority request")
                phase = PHASES[self.phase]
                expected = f"TEAM18-AUTH {self.request['operation']} {phase}".encode()
                if line != expected:
                    raise ValueError("Authority request is out of order or belongs to another operation")
                status = self.acquire()
                plan = base64.b64decode(self.request["plan"], validate=True)
                launch.ReviewAuthority(status, plan, _plan_source(plan, approved=True)).binding(
                    self.request["intent"]
                )
                replies.extend(_status_frame(self.request["operation"], phase, status))
                self.phase += 1
            elif line.startswith(b"TEAM18-RESULT "):
                if self.result is not None:
                    raise ValueError("Duplicate runner result")
                fields = line.split(b" ")
                if len(fields) != 4 or fields[1].decode() != self.request["operation"]:
                    raise ValueError("Runner result operation differs")
                body = base64.b64decode(fields[3], validate=True)
                if (
                    len(body) > MAX_RESULT
                    or digest(body) != fields[2].decode()
                    or base64.b64encode(body) != fields[3]
                ):
                    raise ValueError("Runner result digest differs")
                result = decode(body)
                if (
                    result.get("operation") != self.request["operation"]
                    or result.get("attempt_id") != self.request["intent"]["attempt_id"]
                    or type(result.get("version")) is not int
                    or result["version"] != 1
                    or result.get("mode") != self.request["mode"]
                ):
                    raise ValueError("Runner result binding differs")
                _validate_result(result, self.request)
                if result["status"] == "released" and self.phase != len(PHASES):
                    raise ValueError("Release result preceded launch authority phases")
                self.result = result
            elif (
                line
                in (
                    b"Connection to factcheck-hetzner closed.",
                    b"Connection to factcheck-hetzner closed.\r",
                )
                and self.result is not None
            ):
                # An SSH CRLF traversing OPOST/ONLCR becomes CRCRLF. The
                # ordinary CR above removes only one; accept the extra CR
                # exclusively on this fixed diagnostic, never arbitrary output.
                if self.diagnostics:
                    raise ValueError("Duplicate SSH close diagnostic")
                self.diagnostics.append("ssh_connection_closed")
            else:
                raise ValueError("Unexpected runner application output")
        return bytes(replies)


def _validate_result(result: dict[str, Any], request: dict[str, Any]) -> None:
    """Validate the fixed application schema before retaining independent evidence."""
    from scripts.slurm import pace_cpu_scheduler as scheduler

    common = {"version", "operation", "attempt_id", "mode", "status"}
    status = result.get("status")
    if status == "needs_reconciliation":
        if set(result) != common | {"termination", "error_type"} or result["termination"] != "unverified":
            raise ValueError("Invalid refusal result")
        if result["error_type"] not in {
            "ValueError",
            "OSError",
            "TimeoutError",
            "FileNotFoundError",
            "PermissionError",
            "RuntimeError",
            "KeyError",
            "TypeError",
            "AssertionError",
            "LoaderError",
            "Exception",
        }:
            raise ValueError("Invalid refusal category")
        return
    if status == "released":
        if (
            request["mode"] != "launch"
            or set(result) != common | {"job", "termination"}
            or result["termination"] != "unverified"
        ):
            raise ValueError("Invalid release result")
    elif status in {"unknown", "active", "terminal"} and request["mode"] in {"reconcile", "cancel"}:
        allowed = common | {"job", "scheduler_stopped", "evidence"}
        allowed.add({"unknown": "reason", "active": "state", "terminal": "allocation"}[status])
        if request["mode"] == "cancel":
            allowed.add("cancel_request")
            if result.get("cancel_request") not in {"requested", "uncertain"}:
                raise ValueError("Invalid cancellation result")
        if set(result) != allowed:
            raise ValueError("Invalid scheduler result fields")
        if result["scheduler_stopped"] is not (status == "terminal"):
            raise ValueError("Invalid scheduler termination result")
        if "reason" in result and result["reason"] not in {
            "controller_accounting_disagree",
            "no_terminal_allocation_evidence",
            "unavailable_or_mismatched_scheduler_evidence",
        }:
            raise ValueError("Invalid scheduler reason")
        if status == "active" and (
            not isinstance(result.get("state"), str) or re.fullmatch(r"[A-Z_]+", result["state"]) is None
        ):
            raise ValueError("Invalid active scheduler state")
        if status == "terminal":
            allocation = result.get("allocation")
            fields = ("id", "name", "principal", "cluster", "state", "exit_code", "end", "submit")
            if (
                type(allocation) is not dict
                or set(allocation) != set(fields)
                or any(not isinstance(allocation[k], str) for k in fields)
            ):
                raise ValueError("Invalid terminal allocation")
            row = "|".join(
                (
                    allocation["id"],
                    allocation["id"],
                    allocation["name"],
                    allocation["principal"],
                    str(provision.UID),
                    allocation["cluster"],
                    allocation["state"],
                    allocation["exit_code"],
                    allocation["end"],
                    allocation["submit"],
                )
            )
            if (
                scheduler.accounting_row(row, result["job"].get("id", ""), request["intent"]["job_name"])
                != allocation
                or allocation["state"] not in scheduler.TERMINAL
            ):
                raise ValueError("Terminal allocation differs from intent")
        evidence = result["evidence"]
        if not isinstance(evidence, list) or len(evidence) > 16:
            raise ValueError("Invalid scheduler evidence")
        for item in evidence:
            if (
                type(item) is not dict
                or set(item) != {"tool", "args", "status", "exit", "stdout"}
                or item["tool"] not in scheduler.TOOLS
                or item["status"]
                not in {"ok", "timeout", "nonzero", "error", "cleanup_incomplete", "output_limit"}
                or (type(item["exit"]) is not int and not (item["exit"] is None and item["status"] != "ok"))
                or (item["status"] == "ok" and item["exit"] != 0)
            ):
                raise ValueError("Invalid scheduler evidence fields")
            if (
                not isinstance(item["args"], list)
                or len(item["args"]) > 16
                or any(
                    not isinstance(arg, str)
                    or len(arg) > 512
                    or (
                        re.fullmatch(r"[A-Za-z0-9_=.,:/-]+", arg) is None
                        and arg != f"--format={scheduler.ACCOUNT_FORMAT}"
                    )
                    for arg in item["args"]
                )
            ):
                raise ValueError("Invalid scheduler evidence arguments")
            if (
                not isinstance(item["stdout"], str)
                or len(item["stdout"]) > 16_384
                or any(not (32 <= ord(char) < 127 or char in "\n\r\t") for char in item["stdout"])
            ):
                raise ValueError("Invalid scheduler evidence output")
    else:
        raise ValueError("Invalid runner result status")
    job = result.get("job")
    if type(job) is not dict or set(job) != {
        "id",
        "name",
        "principal",
        "cluster",
        "intent_sha256",
        "script_sha256",
    }:
        raise ValueError("Invalid result job receipt")
    scheduler.Scheduler(request["intent"], deadline=time.monotonic() + 1)._receipt(job)


def _read_authority(
    reader: BinaryIO, writer: BinaryIO, request: dict[str, Any], phase: str
) -> launch.ReviewAuthority:
    operation = request["operation"]
    writer.write(f"TEAM18-AUTH {operation} {phase}\n".encode())
    writer.flush()
    fields = reader.readline(640).strip().split(b" ")
    if len(fields) != 5 or fields[:3] != [b"TEAM18-STATUS", operation.encode(), phase.encode()]:
        raise ValueError("Authority response does not match fixed phase")
    size = int(fields[3])
    expected = fields[4].decode()
    if not 0 < size <= MAX_STATUS:
        raise ValueError("Authority response exceeds bound")
    raw = bytearray()
    while len(raw) < size:
        line = reader.readline(640)
        if not line.endswith(b"\n"):
            raise ValueError("Incomplete authority response")
        block = base64.b64decode(line.rstrip(b"\r\n"), validate=True)
        if len(block) != min(384, size - len(raw)):
            raise ValueError("Authority response chunk differs")
        raw.extend(block)
    if (
        reader.readline(640).rstrip(b"\r\n") != f"TEAM18-STATUS-END {operation} {phase}".encode()
        or digest(bytes(raw)) != expected
    ):
        raise ValueError("Authority response frame differs")
    plan = base64.b64decode(request["plan"], validate=True)
    authority = launch.ReviewAuthority(bytes(raw), plan, _plan_source(plan, approved=True))
    authority.binding(request["intent"])
    return authority


def _home_observation(sources: dict[str, bytes], deadline: float) -> str:
    code = "import base64,sys,types\n"
    for name, module in (
        ("pace_storage.py", "_team18_storage_base"),
        ("pace_followup.py", "_team18_home_followup"),
        ("pace_home.py", "__main__"),
    ):
        raw = sources["scripts/slurm/" + name]
        code += (
            "b=base64.b64decode("
            + repr(base64.b64encode(raw).decode())
            + ")\nm=types.ModuleType("
            + repr(module)
            + ");sys.modules[m.__name__]=m\nexec(compile(b,"
            + repr(name)
            + ",'exec'),m.__dict__)\n"
        )
    result = runtime.run_command(
        [str(provision.metadata.KNOWN_PYTHON), "-I", "-S", "-B", "-c", code],
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1"},
        cwd=provision.COURSE.parent,
        deadline=min(deadline, time.monotonic() + provision.home_quota.home.LIMITS["hard_seconds"]),
        max_output_bytes=provision.home_quota.home.LIMITS["report_bytes"] + 128,
    )
    if (
        result.status != "ok"
        or result.returncode != 0
        or not result.group_cleanup_signalled
        or not result.direct_child_reaped
    ):
        raise ValueError("Pre-root home observation failed")
    prefix = "\n" + provision.home_quota.home.BEGIN + "\n"
    suffix = "\n" + provision.home_quota.home.END + "\n"
    text = result.output.decode()
    if not text.startswith(prefix) or not text.endswith(suffix):
        raise ValueError("Pre-root observation frame differs")
    return text[len(prefix) : -len(suffix)]


def absent_admission(intent: dict[str, Any], text: str, authority: launch.ReviewAuthority) -> dict[str, Any]:
    requirements = intent["initial_requirements"]
    capacity = provision.home_quota.from_text(
        text, required_bytes=requirements["required_bytes"], required_entries=requirements["required_entries"]
    )
    observation = json.loads(text)
    if observation["home"]["candidate_before"] is not None:
        raise ValueError("Course root already exists; use reconciliation")
    quota = {
        "observed_at": observation["home"]["finished_utc"],
        "course_root": intent["course_root"],
        "course_root_absent": True,
        "parent_uid": provision.UID,
        "quota_free_bytes": capacity.nominal_user_bytes,
        "quota_free_entries": capacity.available_entries,
        "filesystem_free_bytes": capacity.filesystem_free_bytes,
        "filesystem_free_entries": capacity.filesystem_free_entries,
        "quota_evidence_sha256": digest(text.encode()),
        "filesystem": intent["filesystem"],
        "allocation_unit_upper_bound": intent["allocation_unit_upper_bound"],
        "allocation_evidence_sha256": intent["allocation_evidence_sha256"],
        "reviewed_plan_sha256": intent["reviewed_plan_sha256"],
        **{
            key: launch.JOB_PROFILE[key]
            for key in ("partition", "account", "qos", "cpus", "memory_mb", "seconds", "gpu_count", "requeue")
        },
    }
    return launch.make_review_admission(intent, quota, authority)


def execute_remote(
    request: dict[str, Any],
    sources: dict[str, bytes],
    *,
    authorize: Callable[[str], launch.ReviewAuthority],
    observe: Callable[[], str],
    scheduler: Any,
) -> dict[str, Any]:
    """Connect existing admissions/journals; injected boundaries support inert tests."""
    intent, mode = request["intent"], request["mode"]
    launch.validate_intent(intent)
    plan = base64.b64decode(request["plan"], validate=True)
    _plan_source(plan, approved=True)
    if digest(plan) != intent["reviewed_plan_sha256"]:
        raise ValueError("Remote plan differs from intent")
    state = provision.COURSE / "logs"
    if mode == "launch":
        observation = observe()
        authority = authorize("root")
        admission = absent_admission(intent, observation, authority)
        launch.receive_transport(
            base64.b64decode(request["transport"], validate=True),
            provision.COURSE.parent,
            intent=intent,
            expected_manifest_sha256=intent["bundle_manifest_sha256"],
            expected_plan_sha256=intent["reviewed_plan_sha256"],
            fresh_admission=admission,
            review_authority=authority,
        )
        observation = observe()
        authority = authorize("submit")
        admission = launch.make_prepared_admission(intent, quota_text=observation, review_authority=authority)
        receipt = launch.submit_once(
            state,
            intent,
            fresh_admission=admission,
            submit=scheduler.submit,
            lookup=scheduler.lookup,
            review_authority=authority,
        )
        job_text = scheduler.job_text(receipt["id"])
        authority = authorize("release")
        launch.release_once(
            state, intent, receipt, job_text=job_text, release=scheduler.release, review_authority=authority
        )
        return {"status": "released", "job": receipt, "termination": "unverified"}
    if mode not in {"reconcile", "cancel"}:
        raise ValueError("Unknown remote mode")
    # Historical recovery cannot call sbatch or release, including after expiry.
    inputs = provision.ReviewedInputs(intent["input_files"], intent["allocation_unit_upper_bound"])
    for name, expected in inputs.files.items():
        if digest(wheels._read(provision.CHECKOUT / name)) != expected:
            raise ValueError("Retained export changed before reconciliation")

    def no_submit(script: str) -> str:
        raise ValueError("Historical recovery cannot submit")

    receipt = launch.submit_once(
        state, intent, fresh_admission=None, submit=no_submit, lookup=scheduler.lookup
    )
    launch.validate_launch_journals(state, intent, job_id=receipt["id"])
    return scheduler.cancel(receipt) if mode == "cancel" else scheduler.reconcile(receipt)


def remote_main(request: dict[str, Any], sources: dict[str, bytes]) -> None:
    from scripts.slurm.pace_cpu_scheduler import Scheduler

    result: dict[str, Any]
    try:
        provision._target()
        deadline = time.monotonic() + 180
        scheduler = Scheduler(request["intent"], deadline=deadline)
        result = execute_remote(
            request,
            sources,
            authorize=lambda phase: _read_authority(sys.stdin.buffer, sys.stdout.buffer, request, phase),
            observe=lambda: _home_observation(sources, deadline),
            scheduler=scheduler,
        )
    except Exception as error:
        result = {
            "status": "needs_reconciliation",
            "error_type": type(error).__name__,
            "termination": "unverified",
        }
    result = result | {
        "version": 1,
        "operation": request["operation"],
        "attempt_id": request["intent"]["attempt_id"],
        "mode": request["mode"],
    }
    raw = canonical(result)
    if len(raw) > MAX_RESULT:
        raise ValueError("Runner result exceeds bound")
    sys.stdout.buffer.write(
        f"TEAM18-RESULT {request['operation']} {digest(raw)} ".encode() + base64.b64encode(raw) + b"\n"
    )
    sys.stdout.buffer.flush()


def _receipt_destination(receipt: Path) -> None:
    destination = wheels._directory(receipt.parent, private=True)
    try:
        try:
            os.stat(receipt.name, dir_fd=destination, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise ValueError("Local receipt already exists")
    finally:
        os.close(destination)


def _run_session(
    request: dict[str, Any],
    raw: bytes,
    argv: list[str],
    receipt: Path,
    acquire: Callable[[], bytes],
    deadline: float,
) -> dict[str, Any]:
    from scripts.slurm import pace_manual_transport as transport

    replies = AuthorityReplies(request, acquire)
    result: dict[str, Any] = {
        "version": 1,
        "operation": request["operation"],
        "attempt_id": request["intent"]["attempt_id"],
        "mode": request["mode"],
        "status": "unknown",
        "termination": "unverified",
    }
    completed = False
    exit_code = None
    error_category = None
    try:
        spec = transport.TransferSpec(request["operation"], len(raw), digest(raw))
        outcome = transport._relay(
            argv,
            transport.encode_frame(raw, spec),
            spec,
            sys.stdin.fileno(),
            sys.stdout.buffer,
            deadline - time.monotonic(),
            replies.feed,
        )
        exit_code = outcome.exit_code
        if outcome.exit_code != 0 or replies.result is None or replies.pending:
            raise ValueError("Runner session lacks a complete application result")
        result = dict(replies.result)
        completed = True
    except BaseException as error:
        error_category = (
            "interrupted"
            if isinstance(error, KeyboardInterrupt)
            else "timeout"
            if isinstance(error, TimeoutError)
            else "protocol_or_transport_failure"
        )
        raise
    finally:
        result["local_transport"] = {
            "status": "complete" if completed else "failed",
            "exit_code": exit_code,
            "error_category": error_category,
            "upload_verified": replies.upload_verified,
            "authority_replies_prepared": list(PHASES[: replies.phase]),
            "diagnostics": replies.diagnostics,
            "incomplete_output_bytes": len(replies.pending),
        }
        if not completed and replies.result is not None:
            result["validated_application_result"] = replies.result
        _write(receipt, canonical(result))
    return result


def operate(package: Path, mode: str, *, main: Path, review: Path, receipt: Path) -> dict[str, Any]:
    from scripts.slurm import pace_manual_transport as transport

    if not sys.stdin.isatty():
        raise ValueError("Run manually in the owner terminal")
    request, raw = _request(package, mode)
    plan = base64.b64decode(request["plan"], validate=True)
    _plan_source(plan, approved=True)  # Before GitHub status/review or SSH.
    local_source = Path(__file__).resolve().parents[2]
    source_deadline = time.monotonic() + 30
    if export._git(local_source, ["status", "--porcelain"], source_deadline).strip():
        raise ValueError("Reviewed runner source checkout is not clean")
    local_head, local_files = export._source(local_source, source_deadline)
    if local_head != request["intent"]["source_commit"] or any(
        digest(raw_file) != request["intent"]["input_files"][name] for name, raw_file in local_files.items()
    ):
        raise ValueError("Running code differs from the exact reviewed source")
    manifest_raw = wheels._read(package / "manifest.json", MAX_RESULT)
    manifest = decode(manifest_raw)
    source, argv = prepared_command(raw, request["operation"])
    if (
        manifest.get("requests", {}).get(mode) != digest(raw)
        or manifest.get("commands", {}).get(mode) != digest(canonical(argv))
        or manifest.get("source_commit") != request["intent"]["source_commit"]
    ):
        raise ValueError("Prepared command set changed")
    requirements = decode(wheels._read(package / "review-requirements.json", MAX_RESULT))
    if requirements.get("manifest_sha256") != digest(manifest_raw):
        raise ValueError("Prepared manifest changed")
    requirements_expected = {
        "version": 1,
        "task": "T030",
        "manifest_sha256": digest(manifest_raw),
        "source_commit": request["intent"]["source_commit"],
        "verdict": "accept",
    }
    if requirements != requirements_expected:
        raise ValueError("Review requirements differ from the prepared source")
    deadline = time.monotonic() + transport.preflight.SESSION_SECONDS
    _verify_review(package, review, main, deadline=deadline)

    def acquire() -> bytes:
        return actual_status(main, deadline=deadline)

    _receipt_destination(receipt)
    if mode == "launch":
        launch.ReviewAuthority(acquire(), plan, _plan_source(plan, approved=True)).binding(request["intent"])
        _write(
            package / "launch-started.json",
            canonical({"version": 1, "operation": request["operation"], "request_sha256": digest(raw)}),
        )
    return _run_session(request, raw, argv, receipt, acquire, deadline)


def _reconciliation_inputs(
    package: Path,
    launch_receipt: Path,
    receipt: Path,
    author_session: str,
) -> tuple[dict[str, Any], bytes, list[str], dict[str, Any], dict[str, Any]]:
    """Freeze existing bytes; this path never prepares a new attempt or command."""
    if str(uuid.UUID(author_session)) != author_session:
        raise ValueError("Invalid correction author session")
    if not receipt.is_absolute():
        raise ValueError("Reconciliation receipt must be an absolute path")
    _receipt_destination(receipt)
    launched, launch_raw = _request(package, "launch")
    request, raw = _request(package, "reconcile")
    if any(request[key] != launched[key] for key in ("intent", "plan", "modules", "transport")):
        raise ValueError("Reconciliation differs from the original attempt")
    _plan_source(base64.b64decode(request["plan"], validate=True), approved=True)
    retained = {
        "manifest": wheels._read(package / "manifest.json", MAX_RESULT),
        "requirements": wheels._read(package / "review-requirements.json", MAX_RESULT),
        "launch_started": wheels._read(package / "launch-started.json", MAX_RESULT),
        "launch_receipt": wheels._read(launch_receipt, MAX_RESULT),
        "reconcile_command": wheels._read(package / "command-reconcile.json", 300_000),
        "launch_request": launch_raw,
        "reconcile_request": raw,
    }
    manifest = decode(retained["manifest"])
    required = decode(retained["requirements"])
    command = decode(retained["reconcile_command"])
    argv = command.get("argv")
    if not isinstance(argv, list) or not argv or any(not isinstance(arg, str) for arg in argv):
        raise ValueError("Invalid retained reconciliation command")
    if (
        manifest.get("version") != 1
        or manifest.get("task") != "T030"
        or manifest.get("source_commit") != request["intent"]["source_commit"]
        or manifest.get("intent_sha256") != digest(canonical(request["intent"]))
        or manifest.get("plan_sha256") != request["intent"]["reviewed_plan_sha256"]
        or manifest.get("requests", {}).get("launch") != digest(launch_raw)
        or manifest.get("requests", {}).get("reconcile") != digest(raw)
        or manifest.get("commands", {}).get("reconcile") != digest(canonical(argv))
        or required
        != {
            "version": 1,
            "task": "T030",
            "manifest_sha256": digest(retained["manifest"]),
            "source_commit": request["intent"]["source_commit"],
            "verdict": "accept",
        }
    ):
        raise ValueError("Original reviewed reconciliation package changed")
    if decode(retained["launch_started"]) != {
        "version": 1,
        "operation": launched["operation"],
        "request_sha256": digest(launch_raw),
    }:
        raise ValueError("Original launch marker differs")
    if decode(retained["launch_receipt"]) != {
        "version": 1,
        "operation": launched["operation"],
        "attempt_id": launched["intent"]["attempt_id"],
        "mode": "launch",
        "status": "unknown",
        "termination": "unverified",
    }:
        raise ValueError("Recovery requires the original unknown launch receipt")
    local_source = Path(__file__).resolve().parents[2]
    deadline = time.monotonic() + 30
    if export._git(local_source, ["status", "--porcelain"], deadline).strip():
        raise ValueError("Reconciliation controller source checkout is not clean")
    head, files = export._source(local_source, deadline)
    for name in ("scripts/slurm/pace_manual_transport.py", "scripts/slurm/pace_preflight.py"):
        raw_file = wheels._read(local_source / name)
        committed = export._git(local_source, ["show", f"{head}:{name}"], deadline)
        if raw_file != committed:
            raise ValueError("Reconciliation client differs from committed source")
        files[name] = raw_file
    recovery = {
        "version": 1,
        "task": "T030",
        "purpose": "same-attempt-reconciliation",
        "verdict": "accept",
        "source_commit": head,
        "controller_files": {name: digest(data) for name, data in files.items()},
        "originals": {name: digest(data) for name, data in retained.items()},
        "attempt_id": request["intent"]["attempt_id"],
        "operation": request["operation"],
        "author_session": author_session,
        "receipt": str(receipt),
    }
    return request, raw, argv, required, recovery


def prepare_reconciliation(
    package: Path,
    destination: Path,
    *,
    launch_receipt: Path,
    receipt: Path,
    author_session: str,
) -> Path:
    """Prepare only a review binding for recovery of an already consumed launch."""
    *_, required = _reconciliation_inputs(package, launch_receipt, receipt, author_session)
    parent = wheels._directory(destination.parent, private=True)
    try:
        os.mkdir(destination.name, 0o700, dir_fd=parent)
    finally:
        os.close(parent)
    _write(destination / "review-requirements.json", canonical(required))
    return destination


def reconcile_existing(
    package: Path,
    *,
    recovery: Path,
    launch_receipt: Path,
    main: Path,
    review: Path,
    recovery_review: Path,
    receipt: Path,
) -> dict[str, Any]:
    from scripts.slurm import pace_manual_transport as transport

    if not sys.stdin.isatty():
        raise ValueError("Run manually in the owner terminal")
    prepared = decode(wheels._read(recovery / "review-requirements.json", MAX_RESULT))
    request, raw, argv, original_required, expected = _reconciliation_inputs(
        package, launch_receipt, receipt, prepared["author_session"]
    )
    if prepared != expected:
        raise ValueError("Reviewed reconciliation bindings changed")
    deadline = time.monotonic() + transport.preflight.SESSION_SECONDS
    _verify_review(package, review, main, deadline=deadline, requirements=original_required)
    _verify_review(
        recovery,
        recovery_review,
        main,
        deadline=deadline,
        requirements=prepared,
        excluded_sessions=(prepared["author_session"],),
    )

    def no_authority() -> bytes:
        raise ValueError("Historical reconciliation cannot request launch authority")

    return _run_session(request, raw, argv, receipt, no_authority, deadline)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--source", type=Path, required=True)
    prep.add_argument("--destination", type=Path, required=True)
    prep.add_argument("--allocation-evidence", type=Path, required=True)
    prep.add_argument("--allocation-evidence-sha256", required=True)
    prep.add_argument("--allocation-justification", required=True)
    recovery_prep = sub.add_parser("prepare-reconciliation")
    recovery_prep.add_argument("--package", type=Path, required=True)
    recovery_prep.add_argument("--destination", type=Path, required=True)
    recovery_prep.add_argument("--launch-receipt", type=Path, required=True)
    recovery_prep.add_argument("--receipt", type=Path, required=True)
    recovery_prep.add_argument("--author-session", required=True)
    recovery = sub.add_parser("reconcile-existing")
    for option in ("package", "recovery", "launch-receipt", "main", "review", "recovery-review", "receipt"):
        recovery.add_argument("--" + option, type=Path, required=True)
    for mode in MODES:
        command = sub.add_parser(mode)
        command.add_argument("--package", type=Path, required=True)
        command.add_argument("--main", type=Path, required=True)
        command.add_argument("--review", type=Path, required=True)
        command.add_argument("--receipt", type=Path, required=True)
    args = vars(parser.parse_args())
    mode = args.pop("mode")
    if mode in {"prepare", "prepare-reconciliation"}:
        path = prepare(**args) if mode == "prepare" else prepare_reconciliation(**args)
        print(path)
    else:
        package = args.pop("package")
        result = (
            reconcile_existing(package, **args)
            if mode == "reconcile-existing"
            else operate(package, mode, **args)
        )
        print(
            json.dumps(
                {key: result.get(key) for key in ("status", "termination", "attempt_id")}, sort_keys=True
            )
        )


if __name__ == "__main__":
    main()
