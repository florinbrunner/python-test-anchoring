"""One-shot owner-terminal observation of an immutable consumed CPU attempt.

Preparation is local. Observation uploads only newly reviewed fixed code; the old
launch modules are data. No launch, release, cancellation or journal repair path.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import inspect
import json
import os
import re
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.slurm import pace_attempt_observer as observer
from scripts.slurm import pace_attempt_status as status
from scripts.slurm import pace_cpu_scheduler as scheduler
from scripts.slurm import pace_export as export
from scripts.slurm import pace_launch as launch
from scripts.slurm import pace_provision as provision
from scripts.slurm import pace_provision_runner as runner
from scripts.slurm import pace_wheels as wheels

MODULE_FILES = frozenset(
    {"scripts/slurm/__init__.py"}
    | {
        f"scripts/slurm/pace_{name}.py"
        for name in (
            "attempt_status",
            "attempt_observer",
            "attempt_observer_runner",
            "cpu_scheduler",
            "export",
            "launch",
            "trampoline",
            "provision_runner",
            "wheels",
            "install",
            "layout",
            "metadata",
            "runtime",
            "provision",
            "home_quota",
            "home",
            "home_validation",
            "storage",
            "storage_validation",
            "followup",
        )
    }
)
CLIENT_FILES = frozenset(
    f"scripts/slurm/pace_{name}.py"
    for name in ("manual_transport", "preflight", "admission", "admission_validation", "followup_validation")
)
STAGES = (
    "original_binding",
    "target_platform",
    "export_identity",
    "journal_identity",
    "submission_chain",
    "receipt_identity",
    "scheduler_lookup",
    "scheduler_reconciliation",
    "scheduler_snapshots",
)
STATES = {"ok", "present", "absent", "permission_denied", "timeout", "invalid", "unavailable"}
IDENTITY_FIELDS = {"dev", "ino", "mode", "uid", "nlink", "size", "mtime_ns", "ctime_ns"}
PURPOSE = "read-only-attempt-observation"
MAX_RESULT = runner.MAX_RESULT


def _uuid(value: Any) -> str:
    if not isinstance(value, str) or str(uuid.UUID(value)) != value:
        raise ValueError("Noncanonical operation identity")
    return value


def _sha(value: Any, size: int = 64) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{" + str(size) + "}", value) is None:
        raise ValueError("Invalid source digest")
    return value


def _source(source: Path) -> tuple[str, dict[str, bytes]]:
    deadline = time.monotonic() + 30
    if export._git(source, ["status", "--porcelain"], deadline).strip():
        raise ValueError("Observer source checkout must be clean")
    head = _sha(export._git(source, ["rev-parse", "HEAD"], deadline).decode().strip(), 40)
    if export._git(source, ["rev-parse", "--show-toplevel"], deadline).decode().strip() != str(source):
        raise ValueError("Observer source must be the checkout root")
    content: dict[str, bytes] = {}
    for name in sorted(MODULE_FILES | CLIENT_FILES):
        raw = wheels._read(source / name)
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        expected = export._git(source, ["rev-parse", f"{head}:{name}"], deadline).decode().strip()
        if blob != expected:
            raise ValueError("Observer file differs from committed source")
        content[name] = raw
    if sum(map(len, content.values())) > 2_000_000:
        raise ValueError("Observer source exceeds bound")
    return head, content


def _originals(package: Path, launch_receipt: Path, reconciliation_receipt: Path) -> dict[str, bytes]:
    paths = {
        "launch_request": package / "request-launch.json",
        "reconcile_request": package / "request-reconcile.json",
        "manifest": package / "manifest.json",
        "requirements": package / "review-requirements.json",
        "launch_started": package / "launch-started.json",
        "launch_receipt": launch_receipt,
        "reconciliation_receipt": reconciliation_receipt,
    }
    retained = {
        name: wheels._read(path, runner.MAX_REQUEST if name.endswith("request") else MAX_RESULT)
        for name, path in paths.items()
    }
    request = observer._original(
        retained["launch_request"], retained["manifest"], runner.digest(retained["manifest"])
    )
    recovery = runner.decode(retained["reconcile_request"])
    if recovery.get("mode") != "reconcile" or any(
        recovery.get(key) != request[key] for key in ("intent", "plan", "transport", "modules")
    ):
        raise ValueError("Consumed reconciliation belongs to another attempt")
    _uuid(recovery["operation"])
    manifest = runner.decode(retained["manifest"])
    if manifest.get("requests", {}).get("reconcile") != runner.digest(retained["reconcile_request"]):
        raise ValueError("Original reconciliation request changed")
    if runner.decode(retained["requirements"]) != {
        "version": 1,
        "task": "T030",
        "verdict": "accept",
        "source_commit": request["intent"]["source_commit"],
        "manifest_sha256": runner.digest(retained["manifest"]),
    }:
        raise ValueError("Original review requirement changed")
    if runner.decode(retained["launch_started"]) != {
        "version": 1,
        "operation": request["operation"],
        "request_sha256": runner.digest(retained["launch_request"]),
    }:
        raise ValueError("Original launch marker changed")
    for name, original, mode in (
        ("launch_receipt", request, "launch"),
        ("reconciliation_receipt", recovery, "reconcile"),
    ):
        receipt = runner.decode(retained[name])
        if any(
            receipt.get(k) != v
            for k, v in {
                "version": 1,
                "operation": original["operation"],
                "mode": mode,
                "attempt_id": request["intent"]["attempt_id"],
                "status": "unknown",
                "termination": "unverified",
            }.items()
        ):
            raise ValueError("Observation requires the retained unknown receipts")
    return retained


def _reservation(value: Any) -> dict[str, Any]:
    if (
        type(value) is not dict
        or set(value) != {"actor", "session", "epoch", "pr"}
        or value["actor"] != "florinbrunner"
        or type(value["epoch"]) is not int
        or value["epoch"] < 8
        or type(value["pr"]) is not int
        or value["pr"] <= 110
    ):
        raise ValueError("A fresh observer reservation is required")
    _uuid(value["session"])
    if value["session"] == launch.REVIEW_RESERVATION[1]:
        raise ValueError("Observer cannot reuse the original launch session")
    return value


def _verify_observation_review(
    package: Path,
    review_path: Path,
    main: Path,
    *,
    deadline: float,
    requirements: dict[str, Any],
    excluded_sessions: tuple[str, ...],
) -> dict[str, Any]:
    review = runner.decode(wheels._read(review_path, MAX_RESULT))
    if (
        set(review) != set(requirements) | {"reviewer_session", "review_source"}
        or any(review.get(k) != v for k, v in requirements.items())
        or _uuid(review["reviewer_session"]) in {*excluded_sessions, launch.REVIEW_RESERVATION[1]}
    ):
        raise ValueError("Observation needs a distinct exact-package engineering review")
    pr = _reservation(requirements["reservation"])["pr"]
    match = re.fullmatch(
        r"https://github.com/florinbrunner/python-test-anchoring/pull/"
        + str(pr)
        + r"#issuecomment-([1-9][0-9]*)",
        review["review_source"],
    )
    if match is None:
        raise ValueError("Observation review belongs to another PR")
    comment = json.loads(
        runner._bounded(
            ["gh", "api", f"repos/{runner.REPO}/issues/comments/{match[1]}"],
            main,
            limit=runner.MAX_STATUS,
            deadline=deadline,
        )
    )
    marker = "T030 command review SHA256: " + runner.digest(
        runner.canonical({key: value for key, value in review.items() if key != "review_source"})
    )
    if (
        comment.get("user", {}).get("login") != requirements["reservation"]["actor"]
        or comment.get("issue_url") != f"https://api.github.com/repos/{runner.REPO}/issues/{pr}"
        or marker not in comment.get("body", "").splitlines()
    ):
        raise ValueError("Observation engineering review comment no longer matches")
    return review


def current_authority(raw: bytes, request: dict[str, Any]) -> dict[str, Any]:
    """Current REVIEW submission authorizes observation, not the original launch."""
    if not 0 < len(raw) <= launch.MAX_AUTHORITY_SOURCE:
        raise ValueError("Observation authority exceeds bound")
    status = json.loads(raw, object_pairs_hook=launch._unique_object)
    if type(status) is not dict:
        raise ValueError("Invalid observation authority object")
    now = datetime.now(UTC).timestamp()
    observed = status.get("server_time")
    if type(observed) is not int or not now - launch.AUTHORITY_MAX_AGE <= observed <= now + 60:
        raise ValueError("Observation authority is stale or future")
    _sha(status.get("ledger_head"), 40)
    tasks = status.get("tasks")
    if type(tasks) is not list or any(type(t) is not dict for t in tasks):
        raise ValueError("Invalid observation authority tasks")
    matches = [t for t in tasks if t.get("id") == "T030"]
    if len(matches) != 1:
        raise ValueError("Observation needs one T030 reservation")
    task = matches[0]
    binding = _reservation(request["reservation"])
    actor, session, epoch, pr = (binding[k] for k in ("actor", "session", "epoch", "pr"))
    lease, submission = task.get("lease"), task.get("submission")
    if (
        task.get("state") != "review"
        or type(task.get("epoch")) is not int
        or task["epoch"] != epoch
        or type(lease) is not dict
        or lease.get("actor") != actor
        or lease.get("session") != session
        or type(submission) is not dict
        or type(submission.get("pr")) is not int
        or submission["pr"] != pr
        or submission.get("head") != request["source_commit"]
        or type(submission.get("submitted_at")) is not int
        or submission["submitted_at"] > observed
    ):
        raise ValueError("Current observer submission authority differs")
    return {
        "ledger_head": status["ledger_head"],
        "server_time": observed,
        "source_sha256": runner.digest(raw),
    }


def _request(raw: bytes) -> dict[str, Any]:
    if len(raw) > runner.MAX_REQUEST:
        raise ValueError("Observation request exceeds bound")
    request = runner.decode(raw)
    if set(request) != {
        "version",
        "purpose",
        "operation",
        "source_commit",
        "reservation",
        "accounting_window",
        "attempt_id",
        "originals",
        "original_hashes",
        "modules",
        "module_hashes",
    }:
        raise ValueError("Unexpected observation request fields")
    if type(request["version"]) is not int or request["version"] != 1 or request["purpose"] != PURPOSE:
        raise ValueError("Unexpected observation request type")
    _uuid(request["operation"])
    _uuid(request["attempt_id"])
    _sha(request["source_commit"], 40)
    _reservation(request["reservation"])
    status.window(request["accounting_window"])
    originals = request["originals"]
    hashes = request["original_hashes"]
    if (
        type(originals) is not dict
        or set(originals) != {"launch_request", "manifest"}
        or type(hashes) is not dict
        or set(hashes)
        != {
            "launch_request",
            "reconcile_request",
            "manifest",
            "requirements",
            "launch_started",
            "launch_receipt",
            "reconciliation_receipt",
        }
    ):
        raise ValueError("Unexpected original observation inputs")
    for value in hashes.values():
        _sha(value)
    decoded = {k: base64.b64decode(v, validate=True) for k, v in originals.items()}
    for name, data in decoded.items():
        if runner.digest(data) != _sha(hashes.get(name)):
            raise ValueError("Original observation input changed")
    original = observer._original(decoded["launch_request"], decoded["manifest"], hashes["manifest"])
    if (
        original["intent"]["attempt_id"] != request["attempt_id"]
        or request["operation"] == original["operation"]
    ):
        raise ValueError("Observation identity differs or reuses launch")
    if (
        type(request["modules"]) is not dict
        or type(request["module_hashes"]) is not dict
        or set(request["modules"]) != MODULE_FILES
        or set(request["module_hashes"]) != MODULE_FILES
    ):
        raise ValueError("Observer module closure differs")
    for name, encoded in request["modules"].items():
        if runner.digest(base64.b64decode(encoded, validate=True)) != _sha(request["module_hashes"][name]):
            raise ValueError("Observer module source changed")
    return request


def _base_result(request: dict[str, Any]) -> dict[str, Any]:
    return {
        key: request[key] for key in ("version", "purpose", "operation", "source_commit", "attempt_id")
    } | {
        "manifest_sha256": request["original_hashes"]["manifest"],
        "request_sha256": request["original_hashes"]["launch_request"],
        "status": "unknown",
        "termination": "unverified",
    }


def _fact(fact: Any) -> None:
    if type(fact) is not dict or fact.get("state") not in STATES - {"ok"}:
        raise ValueError("Invalid observation file fact")
    if fact["state"] == "present":
        if (
            set(fact) != {"state", "identity", "sha256"}
            or type(fact["identity"]) is not dict
            or set(fact["identity"]) != IDENTITY_FIELDS
        ):
            raise ValueError("Invalid observation file identity")
        if any(type(v) is not int or not 0 <= v < 2**128 for v in fact["identity"].values()):
            raise ValueError("Invalid numeric file identity")
        _sha(fact["sha256"])
    elif set(fact) != {"state"}:
        raise ValueError("Unexpected file fact contents")


def _scheduler_evidence(items: Any) -> None:
    if type(items) is not list or len(items) > 8:
        raise ValueError("Invalid observation scheduler evidence")
    for item in items:
        if type(item) is not dict or set(item) != {
            "tool",
            "args",
            "status",
            "exit",
            "stdout_bytes",
            "stdout_sha256",
        }:
            raise ValueError("Unexpected observation scheduler fields")
        if item["tool"] not in {"squeue", "sacct"} or item["status"] not in {
            "ok",
            "timeout",
            "nonzero",
            "error",
            "cleanup_incomplete",
            "output_limit",
        }:
            raise ValueError("Invalid observation scheduler command")
        if type(item["exit"]) is not int and not (item["exit"] is None and item["status"] != "ok"):
            raise ValueError("Invalid scheduler exit")
        if item["status"] == "ok" and item["exit"] != 0:
            raise ValueError("Invalid scheduler success")
        if type(item["stdout_bytes"]) is not int or not 0 <= item["stdout_bytes"] <= 16384:
            raise ValueError("Invalid scheduler byte count")
        _sha(item["stdout_sha256"])
        if (
            type(item["args"]) is not list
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
            raise ValueError("Invalid scheduler arguments")


def validate_result(result: dict[str, Any], request: dict[str, Any]) -> None:
    expected = _base_result(request)
    if any(result.get(k) != v for k, v in expected.items()) or type(result.get("version")) is not int:
        raise ValueError("Observation result binding differs")
    if "error" in result:
        if set(result) != set(expected) | {"error"} or result["error"] not in {
            "loader_failure",
            "observer_failure",
        }:
            raise ValueError("Invalid fixed observation refusal")
        return
    if set(result) != set(expected) | {"observation"}:
        raise ValueError("Unexpected observation result fields")
    data = result["observation"]
    common = {"version", "purpose", "status", "termination", "stages"}
    optional = {
        "attempt_id",
        "original_operation",
        "manifest_sha256",
        "request_sha256",
        "platform",
        "exports",
        "journals",
        "scheduler_match",
        "scheduler_evidence",
        "scheduler_observation",
        "scheduler_snapshots",
    }
    if type(data) is not dict or not common <= set(data) or set(data) - common - optional:
        raise ValueError("Unexpected observation data")
    if type(data["version"]) is not int or (
        data["version"],
        data["purpose"],
        data["status"],
        data["termination"],
    ) != (1, "original-attempt-observation", "unknown", "unverified"):
        raise ValueError("Invalid observation status")
    original = runner.decode(base64.b64decode(request["originals"]["launch_request"], validate=True))
    for name, value in {
        "attempt_id": request["attempt_id"],
        "original_operation": original["operation"],
        "manifest_sha256": expected["manifest_sha256"],
        "request_sha256": expected["request_sha256"],
    }.items():
        if name in data and data[name] != value:
            raise ValueError("Original observation binding differs")
    stages = data["stages"]
    if type(stages) is not list or not 1 <= len(stages) <= len(STAGES):
        raise ValueError("Invalid observation stages")
    last_stage = -1
    for index, item in enumerate(stages):
        if (
            type(item) is not dict
            or set(item) != {"stage", "state"}
            or item["stage"] not in STAGES
            or item["state"] not in STATES - {"present"}
        ):
            raise ValueError("Invalid fixed observation stage")
        position = STAGES.index(item["stage"])
        if position <= last_stage or (index < len(stages) - 1 and item["state"] != "ok"):
            raise ValueError("Observation stages are out of order")
        last_stage = position
    if stages[0]["stage"] != "original_binding":
        raise ValueError("Observation lacks original binding stage")
    if "platform" in data:
        platform = data["platform"]
        flags = {"isolated", "no_site", "no_bytecode", "waitid"}
        tokens = {"system", "machine", "python", "libc", "libc_version", "soabi"}
        if (
            type(platform) is not dict
            or set(platform) != flags | tokens | {"uid"}
            or any(type(platform[k]) is not bool for k in flags)
        ):
            raise ValueError("Invalid observation platform")
        if (
            type(platform["uid"]) is not int
            or not 0 <= platform["uid"] < 2**32
            or any(
                not isinstance(platform[k], str) or re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", platform[k]) is None
                for k in tokens
            )
        ):
            raise ValueError("Invalid platform facts")
    for field, allowed in (
        ("exports", set(original["intent"]["input_files"])),
        ("journals", set(observer.JOURNALS) | {f"launch-intent-{request['attempt_id']}.json"}),
    ):
        if field in data:
            if type(data[field]) is not dict or set(data[field]) - allowed:
                raise ValueError("Unexpected observation file names")
            for fact in data[field].values():
                _fact(fact)
    if "scheduler_snapshots" in data:
        status.validate(
            data["scheduler_snapshots"], original["intent"]["job_name"], request["accounting_window"]
        )
    if "scheduler_match" in data:
        matches = data["scheduler_match"]
        if type(matches) is not list or len(matches) > 1:
            raise ValueError("Invalid scheduler matches")
        for match in matches:
            if (
                type(match) is not dict
                or set(match) != {"id", "name", "principal", "cluster"}
                or any(
                    match.get(k) != v
                    for k, v in {
                        "name": original["intent"]["job_name"],
                        "principal": launch.CPU_PRINCIPAL,
                        "cluster": launch.CPU_CLUSTER,
                    }.items()
                )
            ):
                raise ValueError("Scheduler match differs from original")
            if not isinstance(match["id"], str) or re.fullmatch(r"[1-9][0-9]{0,19}", match["id"]) is None:
                raise ValueError("Invalid matched job ID")
    if "scheduler_evidence" in data:
        _scheduler_evidence(data["scheduler_evidence"])
    if "scheduler_observation" in data:
        observed = data["scheduler_observation"]
        if type(observed) is not dict or set(observed) & {"version", "mode", "operation", "attempt_id"}:
            raise ValueError("Invalid scheduler observation")
        _scheduler_evidence(observed.get("evidence"))
        # Reuse the existing strict allocation/receipt schema with sanitized
        # evidence adapted in memory. Framing fields above must be absent from
        # the source, so adaptation cannot mask unvalidated retained values.
        adapted = observed | {
            "evidence": [
                {k: v for k, v in e.items() if k not in {"stdout_bytes", "stdout_sha256"}} | {"stdout": ""}
                for e in observed["evidence"]
            ]
        }
        adapted.update(
            version=1, mode="reconcile", operation=original["operation"], attempt_id=request["attempt_id"]
        )
        runner._validate_result(adapted, original | {"mode": "reconcile"})


class ObservationReplies:
    def __init__(self, request: dict[str, Any]) -> None:
        self.request = request
        self.pending = bytearray()
        self.result: dict[str, Any] | None = None
        self.upload_verified = False
        self.diagnostics: list[str] = []
        self.tail_bytes = 0
        self.tail_hash = hashlib.sha256()
        self.tail_failed = False

    def _tail(self, raw: bytes) -> None:
        self.tail_failed = True
        self.tail_bytes += len(raw)
        self.tail_hash.update(raw)

    def feed(self, raw: bytes) -> bytes:
        self.upload_verified = True
        if self.tail_failed:
            self._tail(raw)
            return b""
        self.pending.extend(raw)
        if len(self.pending) > MAX_RESULT * 2:
            raise ValueError("Observation output exceeds bound")
        while b"\n" in self.pending:
            line, _, rest = self.pending.partition(b"\n")
            original_line = bytes(line) + b"\n"
            self.pending = bytearray(rest)
            # Application frames permit LF/CRLF. An additional PTY-generated
            # CR is accepted only for the exact SSH close diagnostic below.
            line = line.removesuffix(b"\r")
            if not line:
                continue
            if self.result is not None and not (
                not line
                or (
                    line
                    in (
                        b"Connection to factcheck-hetzner closed.",
                        b"Connection to factcheck-hetzner closed.\r",
                    )
                    and not self.diagnostics
                )
            ):
                self._tail(original_line + bytes(self.pending))
                self.pending.clear()
                return b""
            if line.startswith(b"TEAM18-OBSERVATION "):
                fields = line.split(b" ")
                if (
                    self.result is not None
                    or len(fields) != 4
                    or fields[1].decode() != self.request["operation"]
                ):
                    raise ValueError("Duplicate or foreign observation frame")
                body = base64.b64decode(fields[3], validate=True)
                if (
                    len(body) > MAX_RESULT
                    or runner.digest(body) != fields[2].decode()
                    or base64.b64encode(body) != fields[3]
                ):
                    raise ValueError("Invalid observation frame digest")
                value = runner.decode(body)
                validate_result(value, self.request)
                self.result = value
            elif (
                line
                in (b"Connection to factcheck-hetzner closed.", b"Connection to factcheck-hetzner closed.\r")
                and self.result is not None
                and not self.diagnostics
            ):
                self.diagnostics.append("ssh_connection_closed")
            else:
                raise ValueError("Unexpected observation output")
        if self.result is not None and len(self.pending) > 512:
            self._tail(bytes(self.pending))
            self.pending.clear()
        return b""


def remote_main(request: dict[str, Any]) -> None:
    result = _base_result(request)
    try:
        _request(runner.canonical(request))
        result["observation"] = observer.observe_original_attempt(
            base64.b64decode(request["originals"]["launch_request"], validate=True),
            base64.b64decode(request["originals"]["manifest"], validate=True),
            manifest_sha256=request["original_hashes"]["manifest"],
            deadline=time.monotonic() + 150,
            accounting_window=request["accounting_window"],
        )
        validate_result(result, request)
    except Exception:
        result = _base_result(request) | {"error": "observer_failure"}
    raw = runner.canonical(result)
    sys.stdout.buffer.write(
        f"TEAM18-OBSERVATION {request['operation']} {runner.digest(raw)} ".encode()
        + base64.b64encode(raw)
        + b"\n"
    )
    sys.stdout.buffer.flush()


def prepared_command(raw: bytes, request: dict[str, Any]) -> tuple[str, list[str]]:
    from scripts.slurm import pace_manual_transport as transport

    spec = transport.TransferSpec(request["operation"], len(raw), runner.digest(raw))
    # The digest/allowlist below is embedded in the independently reviewed
    # command, not accepted from the uploaded module mapping itself.
    loader = f"""
import base64,hashlib,importlib.abc,importlib.util,json,sys,types
request=json.loads(verified_payload)
try:
 expected={request["module_hashes"]!r}
 assert set(request['modules'])==set(expected)
 sources={{name:base64.b64decode(value,validate=True) for name,value in request['modules'].items()}}
 assert all(hashlib.sha256(value).hexdigest()==expected[name] for name,value in sources.items())
 names={{name[:-3].replace('/','.') if not name.endswith('/__init__.py') else name[:-12].replace('/','.') : name for name in sources}}
 class FixedLoader(importlib.abc.MetaPathFinder,importlib.abc.Loader):
  def find_spec(self,fullname,path=None,target=None):
   if fullname in names: return importlib.util.spec_from_loader(fullname,self,is_package=names[fullname].endswith('/__init__.py'))
   return None
  def create_module(self,spec): return None
  def exec_module(self,module):
   name=names[module.__name__];module.__file__='/nonexistent/team18-observer/'+name
   exec(compile(sources[name],module.__file__,'exec'),module.__dict__)
 pkg=types.ModuleType('scripts');pkg.__path__=[];sys.modules['scripts']=pkg
 sys.meta_path.insert(0,FixedLoader())
 from scripts.slurm.pace_attempt_observer_runner import remote_main
 remote_main(request)
except Exception:
 result={_base_result(request)!r}|{{'error':'loader_failure'}}
 body=(json.dumps(result,sort_keys=True,separators=(',',':'))+'\\n').encode()
 sys.stdout.buffer.write(('TEAM18-OBSERVATION '+{request["operation"]!r}+' '+hashlib.sha256(body).hexdigest()+' ').encode()+base64.b64encode(body)+b'\\n');sys.stdout.buffer.flush()
"""
    source = transport.bootstrap_source(spec) + loader
    trusted = inspect.getsource(provision.metadata.trusted_executable)
    wrapper = "from __future__ import annotations\nimport os,stat\nfrom pathlib import Path\n" + trusted
    wrapper += f"\np=Path({str(provision.metadata.KNOWN_PYTHON)!r})\nassert trusted_executable(p)\nos.execv(str(p),[str(p),'-I','-S','-B','-c',{source!r}])\n"
    return source, transport.upload_command(wrapper)


def prepare_observation(
    source: Path,
    original: Path,
    destination: Path,
    *,
    launch_receipt: Path,
    reconciliation_receipt: Path,
    receipt: Path,
    author_session: str,
    epoch: int,
    pr: int,
    window_start: str,
    window_end: str,
) -> Path:
    _uuid(author_session)
    if not receipt.is_absolute():
        raise ValueError("Observation receipt must be absolute")
    runner._receipt_destination(receipt)
    retained = _originals(original, launch_receipt, reconciliation_receipt)
    head, files = _source(source)
    old = runner.decode(retained["launch_request"])
    operation = str(uuid.uuid4())
    if operation in {old["operation"], runner.decode(retained["reconcile_request"])["operation"]}:
        raise ValueError("Observation must use a fresh operation")
    request = {
        "version": 1,
        "purpose": PURPOSE,
        "operation": operation,
        "source_commit": head,
        "reservation": _reservation(
            {"actor": "florinbrunner", "session": author_session, "epoch": epoch, "pr": pr}
        ),
        "accounting_window": status.window({"start": window_start, "end": window_end}),
        "attempt_id": old["intent"]["attempt_id"],
        "originals": {k: base64.b64encode(retained[k]).decode() for k in ("launch_request", "manifest")},
        "original_hashes": {k: runner.digest(v) for k, v in retained.items()},
        "modules": {k: base64.b64encode(files[k]).decode() for k in sorted(MODULE_FILES)},
        "module_hashes": {k: runner.digest(files[k]) for k in sorted(MODULE_FILES)},
    }
    raw = runner.canonical(request)
    _request(raw)
    program, argv = prepared_command(raw, request)
    requirements = {
        "version": 1,
        "task": "T030",
        "purpose": PURPOSE,
        "verdict": "accept",
        "operation": operation,
        "attempt_id": request["attempt_id"],
        "source_commit": head,
        "controller_files": {k: runner.digest(v) for k, v in files.items()},
        "originals": request["original_hashes"],
        "request_sha256": runner.digest(raw),
        "command_sha256": runner.digest(runner.canonical(argv)),
        "program_sha256": runner.digest(program.encode()),
        "author_session": author_session,
        "reservation": request["reservation"],
        "accounting_window": request["accounting_window"],
        "receipt": str(receipt),
    }
    parent = wheels._directory(destination.parent, private=True)
    try:
        os.mkdir(destination.name, 0o700, dir_fd=parent)
    finally:
        os.close(parent)
    for name, value in (
        ("request.json", raw),
        ("command.json", runner.canonical({"argv": argv})),
        ("review-requirements.json", runner.canonical(requirements)),
    ):
        runner._write(destination / name, value)
    return destination


def _inputs(
    package: Path, original: Path, launch_receipt: Path, reconciliation_receipt: Path, receipt: Path
) -> tuple[dict[str, Any], bytes, list[str], dict[str, Any]]:
    raw = wheels._read(package / "request.json", runner.MAX_REQUEST)
    request = _request(raw)
    required = runner.decode(wheels._read(package / "review-requirements.json", MAX_RESULT))
    retained = _originals(original, launch_receipt, reconciliation_receipt)
    if request["operation"] in {
        runner.decode(retained[k])["operation"] for k in ("launch_request", "reconcile_request")
    }:
        raise ValueError("Observation operation was already consumed")
    head, files = _source(Path(__file__).resolve().parents[2])
    program, argv = prepared_command(raw, request)
    expected = {
        "version": 1,
        "task": "T030",
        "purpose": PURPOSE,
        "verdict": "accept",
        "operation": request["operation"],
        "attempt_id": request["attempt_id"],
        "source_commit": head,
        "controller_files": {k: runner.digest(v) for k, v in files.items()},
        "originals": {k: runner.digest(v) for k, v in retained.items()},
        "request_sha256": runner.digest(raw),
        "command_sha256": runner.digest(runner.canonical(argv)),
        "program_sha256": runner.digest(program.encode()),
        "author_session": _uuid(required.get("author_session")),
        "reservation": request["reservation"],
        "accounting_window": request["accounting_window"],
        "receipt": str(receipt),
    }
    if (
        required != expected
        or request["source_commit"] != head
        or request["original_hashes"] != expected["originals"]
        or request["module_hashes"] != {k: runner.digest(files[k]) for k in MODULE_FILES}
    ):
        raise ValueError("Prepared observation bindings changed")
    if runner.decode(wheels._read(package / "command.json", 300_000)) != {"argv": argv}:
        raise ValueError("Prepared observation command changed")
    return request, raw, argv, required


def _run_session(
    request: dict[str, Any], raw: bytes, argv: list[str], receipt: Path, deadline: float
) -> dict[str, Any]:
    from scripts.slurm import pace_manual_transport as transport

    replies = ObservationReplies(request)
    result = _base_result(request)
    completed, exit_code, category = False, None, None
    try:
        spec = transport.TransferSpec(request["operation"], len(raw), runner.digest(raw))
        outcome = transport._relay(
            argv,
            transport.encode_frame(raw, spec),
            spec,
            sys.stdin.fileno(),
            sys.stdout.buffer,
            deadline - time.monotonic(),
            replies.feed,
            retain_application_output=False,
        )
        exit_code = outcome.exit_code
        if replies.result is not None and replies.pending:
            replies._tail(bytes(replies.pending))
            replies.pending.clear()
        if exit_code or replies.result is None or replies.pending or replies.tail_failed:
            raise ValueError("Observation lacks a complete result")
        result = dict(replies.result)
        completed = True
    except BaseException as error:
        category = (
            "interrupted"
            if isinstance(error, KeyboardInterrupt)
            else "timeout"
            if isinstance(error, TimeoutError)
            else "protocol_or_transport_failure"
        )
        raise
    finally:
        if replies.result is not None and replies.pending:
            replies._tail(bytes(replies.pending))
            replies.pending.clear()
        result["local_transport"] = {
            "status": "complete" if completed else "failed",
            "exit_code": exit_code,
            "error_category": category,
            "upload_verified": replies.upload_verified,
            "diagnostics": replies.diagnostics,
            "incomplete_output_bytes": len(replies.pending),
            "unexpected_tail": {
                "state": "unexpected" if replies.tail_failed else "none",
                "bytes": replies.tail_bytes,
                "sha256": replies.tail_hash.hexdigest(),
            },
        }
        if not completed and replies.result is not None:
            result["validated_application_result"] = replies.result
        runner._write(receipt, runner.canonical(result))
    return result


def observe_existing(
    package: Path,
    original: Path,
    *,
    launch_receipt: Path,
    reconciliation_receipt: Path,
    main: Path,
    original_review: Path,
    review: Path,
    receipt: Path,
) -> dict[str, Any]:
    from scripts.slurm import pace_manual_transport as transport

    if not sys.stdin.isatty():
        raise ValueError("Run manually in the owner terminal")
    request, raw, argv, required = _inputs(package, original, launch_receipt, reconciliation_receipt, receipt)
    deadline = time.monotonic() + transport.preflight.SESSION_SECONDS
    runner._verify_review(original, original_review, main, deadline=deadline)
    _verify_observation_review(
        package,
        review,
        main,
        deadline=deadline,
        requirements=required,
        excluded_sessions=(required["author_session"],),
    )
    runner._receipt_destination(receipt)
    authority = current_authority(runner.actual_status(main, deadline=deadline), request)
    # Exclusive consumption precedes any transport, even if the final receipt
    # cannot be written. No command can replay an existing started marker.
    runner._write(
        package / "observation-started.json",
        runner.canonical(
            {
                "version": 1,
                "operation": request["operation"],
                "request_sha256": runner.digest(raw),
                "authority": authority,
            }
        ),
    )
    return _run_session(request, raw, argv, receipt, deadline)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    prep = sub.add_parser("prepare-observation")
    for name in ("source", "original", "destination", "launch-receipt", "reconciliation-receipt", "receipt"):
        prep.add_argument("--" + name, type=Path, required=True)
    prep.add_argument("--author-session", required=True)
    prep.add_argument("--epoch", type=int, required=True)
    prep.add_argument("--pr", type=int, required=True)
    prep.add_argument("--window-start", required=True)
    prep.add_argument("--window-end", required=True)
    operation = sub.add_parser("observe-existing")
    for name in (
        "package",
        "original",
        "launch-receipt",
        "reconciliation-receipt",
        "main",
        "original-review",
        "review",
        "receipt",
    ):
        operation.add_argument("--" + name, type=Path, required=True)
    args = vars(parser.parse_args())
    mode = args.pop("mode")
    if mode == "prepare-observation":
        print(prepare_observation(**args))
    else:
        result = observe_existing(**args)
        print(json.dumps({"status": result["status"], "termination": result["termination"]}))


if __name__ == "__main__":
    main()
