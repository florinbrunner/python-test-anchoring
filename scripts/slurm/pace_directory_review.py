"""Fixed four-root metadata review; no contents, cleanup or provisioning.

The transport embeds the unchanged storage helper in a private module. Local
imports use that same source; neither path imports inspected project code.
"""

from __future__ import annotations

import json
import os
import platform
import pwd
import re
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from scripts.slurm import pace_storage as base
elif "_team18_storage_base" in sys.modules:
    base = sys.modules["_team18_storage_base"]
else:
    from scripts.slurm import pace_storage as base

MODE = "directory-review-v5"
BEGIN = "TEAM18_PACE_DIRECTORY_REVIEW_BEGIN_v5"
END = "TEAM18_PACE_DIRECTORY_REVIEW_END_v5"
ROOTS = tuple(
    base.ROOT / name
    for name in (
        "soccer-twos-starter-main",
        "ray_results_deprecated",
        "soccer-twos-deprecated",
        "soccer-twos-florin",
    )
)
LIMITS = {
    "entries_total": 40000,
    "depth": 16,
    "directory_fds": 64,
    "groups_per_root": 64,
    "emitted_groups_per_root": 16,
    "path_bytes": 384,
    "largest_per_root": 8,
    "examples_per_category": 2,
    "traversal_seconds_total": 60,
    "job_queries": 8,
    "job_query_seconds": 3,
    "command_seconds_total": 34,
    "hard_seconds": 130,
    "report_bytes": 131072,
}
TYPES = ("directory", "regular", "symlink", "other")
CATEGORIES = ("checkpoint", "metrics", "log", "trial_metadata")
FIELDS = ("WorkDir", "Command", "StdOut", "StdErr")
SCONTROL = "/opt/slurm/current/bin/scontrol"
JOB_ID = re.compile(r"[1-9][0-9]{0,11}(?:_[0-9]{1,10})?")


def kind(info: dict[str, int]) -> str:
    for name, test in (("directory", stat.S_ISDIR), ("regular", stat.S_ISREG), ("symlink", stat.S_ISLNK)):
        if test(info["mode"]):
            return name
    return "other"


def relative_path(value: str) -> bool:
    return (
        bool(value)
        and len(value.encode("utf-8")) <= LIMITS["path_bytes"]
        and all(base.safe_name(part) for part in value.split("/"))
    )


def category(path: str) -> str | None:
    name = path.rsplit("/", 1)[-1].lower()
    if name in {"params.json", "params.pkl"} or name.startswith("experiment_state"):
        return "trial_metadata"
    if "checkpoint" in path.lower() or name.endswith((".pt", ".pth", ".pkl")):
        return "checkpoint"
    if name in {"progress.csv", "result.json"} or name.startswith("events.out.tfevents"):
        return "metrics"
    if name.endswith((".log", ".out", ".err")):
        return "log"
    return None


class Review(base.Inventory):
    def __init__(self, fd: int, info: dict[str, int], budget: dict[str, Any]) -> None:
        super().__init__(fd, info)
        self.budget = budget
        self.total["types"] = dict.fromkeys(TYPES, 0)
        self.largest: list[dict[str, Any]] = []
        self.examples: dict[str, list[dict[str, Any]]] = {key: [] for key in CATEGORIES}
        self.git = "unknown"

    def check(self, scopes: list[dict[str, Any]]) -> None:
        if time.monotonic() >= self.budget["deadline"]:
            self.issue("time_limit", scopes)
            raise base.WalkStopped()
        if self.budget["entries"] >= LIMITS["entries_total"]:
            self.issue("entry_limit", scopes)
            raise base.WalkStopped()

    def account(self, info: dict[str, int], scopes: list[dict[str, Any]]) -> None:
        super().account(info, scopes)
        for scope in scopes:
            scope["types"][kind(info)] += 1

    def observe_file(self, path: str, info: dict[str, int]) -> None:
        if not stat.S_ISREG(info["mode"]):
            return
        row = {
            "path": path,
            "type": "regular",
            "logical_bytes": info["size"],
            "allocated_bytes": info["blocks"] * 512,
        }
        self.largest.append(row)
        self.largest.sort(key=lambda x: (-x["allocated_bytes"], -x["logical_bytes"], x["path"]))
        del self.largest[LIMITS["largest_per_root"] :]
        label = category(path)
        if label is not None:
            rows = self.examples[label]
            rows.append(row)
            rows.sort(key=lambda x: x["path"])
            del rows[LIMITS["examples_per_category"] :]

    def visit(self, fd: int, depth: int, scopes: list[dict[str, Any]], path: str = "") -> None:
        before = base.identity(os.fstat(fd))
        with os.scandir(fd) as entries:
            while True:
                self.check(scopes)
                try:
                    entry = next(entries)
                except StopIteration:
                    break
                # Charge even invalid names and failed metadata before any filtering.
                self.entries_considered += 1
                self.budget["entries"] += 1
                name = entry.name
                relative = path + "/" + name if path else name
                if not base.safe_name(name) or not relative_path(relative):
                    self.issue("invalid_name", scopes)
                    continue
                child_scopes = list(scopes)
                try:
                    info = base.identity(os.stat(name, dir_fd=fd, follow_symlinks=False))
                    if depth == 0:
                        if len(self.groups) >= LIMITS["groups_per_root"]:
                            self.issue("group_limit", scopes)
                            raise base.WalkStopped()
                        group = super().group(name, info, False, scopes)
                        group["types"] = dict.fromkeys(TYPES, 0)
                        child_scopes.append(group)
                    if info["device"] != self.root_info["device"]:
                        self.issue("mount", child_scopes)
                        continue
                    if not hasattr(os, "O_PATH"):
                        raise ValueError("Metadata-only descriptor unavailable")
                    observed = os.open(name, os.O_PATH | os.O_NOFOLLOW, dir_fd=fd)
                    try:
                        if base.identity(os.fstat(observed)) != info:
                            self.issue("race", child_scopes)
                            continue
                        if base.mount_id(observed) != self.mount:
                            self.issue("mount", child_scopes)
                            continue
                    finally:
                        os.close(observed)
                    self.account(info, child_scopes)
                    if depth == 0 and name == ".git":
                        self.git = kind(info)
                    if info["uid"] != base.UID:
                        self.issue("foreign_owner", child_scopes)
                        continue
                    if stat.S_ISLNK(info["mode"]):
                        self.issue("symlink", child_scopes)
                        continue
                    self.observe_file(relative, info)
                    if stat.S_ISDIR(info["mode"]):
                        if depth + 1 >= LIMITS["depth"]:
                            self.issue("depth_limit", child_scopes)
                            continue
                        child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                        try:
                            if base.identity(os.fstat(child)) != info:
                                self.issue("race", child_scopes)
                            elif base.mount_id(child) != self.mount:
                                self.issue("mount", child_scopes)
                            else:
                                self.visit(child, depth + 1, child_scopes, relative)
                        finally:
                            os.close(child)
                    elif not stat.S_ISREG(info["mode"]):
                        self.issue("special", child_scopes)
                    if base.identity(os.stat(name, dir_fd=fd, follow_symlinks=False)) != info:
                        self.issue("race", child_scopes)
                except (OSError, ValueError):
                    self.issue("error", child_scopes)
        if base.identity(os.fstat(fd)) != before:
            self.issue("race", scopes)


def directory(root: Path, budget: dict[str, Any]) -> dict[str, Any]:
    if root not in ROOTS:
        raise ValueError("Outside authorized directory scope")
    row: dict[str, Any] = {
        "root": str(root),
        "started_utc": base.timestamp(),
        "finished_utc": "",
        "status": "unavailable",
        "root_before": None,
        "root_after": None,
        **base.counter(),
        "types": dict.fromkeys(TYPES, 0),
        "entries_considered": 0,
        "groups": [],
        "groups_omitted": 0,
        "largest_regular_files": [],
        "examples": {key: [] for key in CATEGORIES},
        "git_entry_type": "unknown",
        "git_cleanliness": "unknown",
        "verified_backup": "unknown",
        "snapshot_atomic": False,
        "group_totals_additive": False,
    }
    chain: list[tuple[int, str, dict[str, int]]] = []
    inventory = None
    try:
        chain = base.open_chain(root)
        row["root_before"] = chain[-1][2]
        inventory = Review(chain[-1][0], chain[-1][2], budget)
        inventory.account(chain[-1][2], [inventory.total])
        if len(chain) < 2 or base.mount_id(chain[-2][0]) != inventory.mount:
            inventory.issue("mount", [inventory.total])
        else:
            try:
                inventory.visit(chain[-1][0], 0, [inventory.total])
            except base.WalkStopped:
                pass
        if not base.chain_unchanged(chain):
            inventory.issue("race", [inventory.total, *inventory.groups.values()])
        row["root_after"] = base.identity(os.fstat(chain[-1][0]))
    except (OSError, ValueError):
        if inventory is None:
            row["issues"]["error"] += 1
        else:
            inventory.issue("error", [inventory.total, *inventory.groups.values()])
    finally:
        base.close_chain(chain)
        if inventory is not None:
            inventory.finish()
            row.update(inventory.total)
            row["entries_considered"] = inventory.entries_considered
            ranked = sorted(
                inventory.groups.values(), key=lambda x: (-x["observed_allocated_bytes"], x["name"])
            )
            row["groups"] = ranked[: LIMITS["emitted_groups_per_root"]]
            row["groups_omitted"] = len(ranked) - len(row["groups"])
            row["largest_regular_files"] = inventory.largest
            row["examples"] = inventory.examples
            row["status"] = "complete" if row["complete_allocated_bytes"] is not None else "partial"
            row["git_entry_type"] = (
                "absent" if inventory.git == "unknown" and row["status"] == "complete" else inventory.git
            )
        row["finished_utc"] = base.timestamp()
    return row


def selected_path(value: str) -> dict[str, str | None]:
    # Slurm's text format does not escape arbitrary spaces or embedded key=value.
    # Accept only a plain absolute path, never guess at command argument parsing.
    if (
        not value.startswith("/")
        or len(value.encode("utf-8")) > LIMITS["path_bytes"]
        or re.fullmatch(r"/[A-Za-z0-9_./%+,:@=-]+", value) is None
        or any(part in {"", ".", ".."} for part in value.split("/")[1:])
    ):
        return {"path": None, "root": None, "classification": "unknown"}
    root = next(
        (str(root) for root in ROOTS if value == str(root) or value.startswith(str(root) + "/")), None
    )
    return {"path": value, "root": root, "classification": "inside" if root is not None else "outside"}


def parse_job(raw: str, job_id: str) -> dict[str, dict[str, str | None]] | None:
    # Newlines inside a submitted field can impersonate another field. Require
    # one occurrence of every selected key and identity token in the entire text.
    keys = ("JobId", "UserId", *FIELDS)
    if any(len(re.findall(r"(?:^|\s)" + key + "=", raw)) != 1 for key in keys):
        return None
    if re.search(r"(?:^|\n)JobId=" + re.escape(job_id) + r"(?:\s|$)", raw) is None:
        return None
    if re.search(r"(?:^|\n)\s+UserId=fbrunner3\(" + str(base.UID) + r"\)(?:\s|$)", raw) is None:
        return None
    result = {}
    for key in FIELDS:
        matches = re.findall(r"^\s*" + key + r"=([^\r\n]*)$", raw, re.M)
        if len(matches) != 1:
            return None
        result[key] = selected_path(matches[0])
    return result


def job_links() -> dict[str, Any]:
    queue = base.own_jobs()
    links = []
    count = 0
    queried: set[str] = set()
    for job in queue["rows"]:
        job_id = job["job_id"]
        row: dict[str, Any] = {"job_id": job_id, "status": "unqueried", "fields": None}
        if JOB_ID.fullmatch(job_id) and job_id not in queried and count < LIMITS["job_queries"]:
            count += 1
            queried.add(job_id)
            result = base.command([SCONTROL, "show", "job", job_id], LIMITS["job_query_seconds"])
            row["status"] = result["status"]
            if result["status"] == "ok":
                row["fields"] = parse_job(result["stdout"], job_id)
                if row["fields"] is None:
                    row["status"] = "invalid"
        links.append(row)
    return {
        "queue": queue,
        "links": links,
        "path_basis": "lexical_only_no_resolution",
        "scope_complete": False,
        "sole_consumers_verified": False,
    }


def collect() -> dict[str, Any]:
    if (
        platform.system() != "Linux"
        or os.getuid() != base.UID
        or pwd.getpwuid(base.UID).pw_name != "fbrunner3"
    ):
        raise ValueError("Unexpected directory review platform or identity")
    budget = {"entries": 0, "deadline": time.monotonic() + LIMITS["traversal_seconds_total"]}
    return {
        "schema_version": 5,
        "mode": MODE,
        "observed_utc": base.timestamp(),
        "identity": {"hostname": platform.node(), "uid": base.UID, "principal": "fbrunner3"},
        "limits": LIMITS,
        "directories": [directory(root, budget) for root in ROOTS],
        "own_jobs": job_links(),
        **dict.fromkeys(base.FLAGS, False),
    }


def main() -> None:
    def expired(signum: int, frame: Any) -> None:
        raise base.DeadlineExpired()

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(LIMITS["hard_seconds"])
    try:
        encoded = json.dumps(collect())
        if len(encoded.encode()) > LIMITS["report_bytes"]:
            raise ValueError("Directory review exceeds bound")
        print("\n" + BEGIN, flush=True)
        print(encoded, flush=True)
        print(END, flush=True)
    except base.DeadlineExpired:
        os._exit(70)
    except (OSError, ValueError, TimeoutError, subprocess.TimeoutExpired):
        os._exit(71)
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    main()
