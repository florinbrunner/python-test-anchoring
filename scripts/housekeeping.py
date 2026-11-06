"""Inventory first. Only exact, merged, locally owned branches may be cleaned automatically."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.repository_policy import ADMIN_BRANCH, ROOT, WORK_BRANCH, check_branch

REPO = json.loads((ROOT / "config/repository.json").read_text())["repository"]


def git(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def api(path: str, payload: dict[str, Any] | None = None) -> Any:
    command = ["gh", "api", path]
    if payload is not None:
        command += ["--method", "PATCH", "--input", "-"]
    return json.loads(
        subprocess.check_output(command, input=None if payload is None else json.dumps(payload), text=True)
    )


def pages(path: str) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    separator = "&" if "?" in path else "?"
    for page in range(1, 101):
        batch = api(f"{path}{separator}per_page=100&page={page}")
        result.extend(batch)
        if len(batch) < 100:
            return result
    raise RuntimeError("Inventory exceeds bounded scan; do not treat it as complete")


def worktrees() -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for block in git("worktree", "list", "--porcelain").split("\n\n"):
        row = {line.partition(" ")[0]: line.partition(" ")[2] for line in block.splitlines()}
        if row.get("worktree"):
            result.append(row)
    return result


def disk_bytes(roots: list[Path]) -> int:
    """Count allocated bytes once across roots/hardlinks; never follow symlinks."""
    seen: set[tuple[int, int]] = set()
    total = 0
    for root in roots:
        if not root.exists():
            continue
        for directory, dirs, files in os.walk(root, followlinks=False):
            for name in [".", *files, *[d for d in dirs if (Path(directory) / d).is_symlink()]]:
                path = Path(directory) / name
                stat = path.lstat()
                key = (stat.st_dev, stat.st_ino)
                if key not in seen:
                    seen.add(key)
                    total += stat.st_blocks * 512
    return total


def merged_candidate(branch: str, head: str, prs: list[dict[str, Any]], actor: str) -> bool:
    return any(
        p.get("merged_at")
        and p["head"]["ref"] == branch
        and p["head"]["sha"] == head
        and p["base"]["ref"] == "main"
        and p["user"]["login"] == actor
        and (p["head"].get("repo") or {}).get("full_name") == REPO
        for p in prs
    )


def reserved(branch: str, state: dict[str, Any]) -> bool:
    match = WORK_BRANCH.fullmatch(branch)
    if not match:
        return False
    task = state["tasks"].get(match["task"], {})
    return task.get("state") in {"leased", "review"} and task.get("epoch") == int(match["epoch"])


def ledger() -> dict[str, Any]:
    return json.loads(
        subprocess.check_output(
            [
                "gh",
                "api",
                f"repos/{REPO}/contents/ledger.json?ref=coordination",
                "-H",
                "Accept: application/vnd.github.raw+json",
            ],
            text=True,
        )
    )


def local_report(
    clean: bool = False, clean_cache: bool = False, worktrees_stopped: bool = False
) -> dict[str, Any]:
    registry = json.loads((ROOT / "config/ownership.json").read_text())
    retention = json.loads((ROOT / "config/retention.json").read_text())
    actor = api("user")["login"]
    trees = worktrees()
    prs = pages(f"repos/{REPO}/pulls?state=closed")
    state = ledger()
    removed: list[str] = []
    findings: list[str] = []
    if clean_cache:
        cache = ROOT / ".cache"
        if cache.is_symlink():
            raise RuntimeError("Refuse symlinked project cache")
        if cache.exists():
            for name in ("mypy", "ruff", "pip-audit"):
                target = cache / name
                if target.is_symlink():
                    raise RuntimeError(f"Refuse symlinked cache: {target}")
                if target.exists():
                    shutil.rmtree(target)
                    removed.append(f".cache/{name} (rebuildable tool cache)")
    branches = git("for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads").splitlines()
    for row in branches:
        branch, head = row.split()
        if branch in registry["permanent_branches"]:
            continue
        associated = [p for p in prs if p["head"]["ref"] == branch and p["head"]["sha"] == head]
        matches = WORK_BRANCH.fullmatch(branch) or ADMIN_BRANCH.fullmatch(branch)
        owner = matches[1] if matches else (associated[0]["user"]["login"] if associated else None)
        if not matches or owner not in registry["owners"]:
            findings.append(f"Unowned local branch: {branch}; assign disposition, do not archive blindly")
        candidate = (
            bool(matches and owner == actor and owner in registry["owners"])
            and merged_candidate(branch, head, prs, actor)
            and not reserved(branch, state)
        )
        if not candidate:
            continue
        if not clean:
            findings.append(f"Merged branch ready for cleanup: {branch}")
            continue
        # Re-observe GitHub and the ledger immediately before destructive local changes.
        current_prs = [api(f"repos/{REPO}/pulls/{p['number']}") for p in associated]
        for p in current_prs:
            p["merged_at"] = p.get("merged_at") if p.get("merged") else None
        if not merged_candidate(branch, head, current_prs, actor) or reserved(branch, ledger()):
            findings.append(f"Ownership/merge changed; preserved {branch}")
            continue
        # Refresh while holding the shared Git-directory lock, not a checkout-local lock.
        occupied = [t for t in worktrees() if t.get("branch") == f"refs/heads/{branch}"]
        if occupied and not worktrees_stopped:
            findings.append(f"Stop worktree processes before cleanup; then use --worktrees-stopped: {branch}")
            continue
        safe = True
        for tree in occupied:
            path = Path(tree["worktree"])
            if (
                path.resolve() == ROOT.resolve()
                or tree.get("locked") is not None
                or git("status", "--porcelain", "--untracked-files=all", "--ignored", cwd=path)
            ):
                safe = False
                findings.append(f"Preserved current/locked/dirty/ignored-content worktree: {path}")
                break
        if not safe:
            continue
        if git("rev-parse", f"refs/heads/{branch}") != head:
            findings.append(f"Branch moved; preserved {branch}")
            continue
        for tree in occupied:
            git("worktree", "remove", tree["worktree"])
        # Git also refuses deletion if a branch was checked out since our inventory.
        # All project worktree/ref mutations must honor this same advisory lock.
        if git("rev-parse", f"refs/heads/{branch}") != head:
            findings.append(f"Branch moved; preserved {branch}")
            continue
        git("branch", "-D", branch)
        removed.append(branch)
    trees = worktrees()
    roots = [Path(t["worktree"]) for t in trees]
    roots += [Path(git("rev-parse", "--path-format=absolute", "--git-common-dir"))]
    for entry in retention["local_roots"]:
        assert entry["owner"] in registry["owners"] and entry["purpose"] and entry["expires"]
        roots.append(Path(entry["path"]).expanduser())
    used = disk_bytes(roots)
    if used >= retention["disk_limit_bytes"]:
        findings.append("Local storage is at/over 10GB: pause new bulk writes and disposition data")
    elif used >= retention["disk_warning_bytes"]:
        findings.append("Local storage is at/over 8GB: clean/reduce before further growth")
    for tree in trees:
        path = Path(tree["worktree"])
        if "detached" in tree:
            findings.append(f"Detached worktree needs an owning branch/disposition: {path}")
        ignored = git(
            "ls-files", "--others", "--ignored", "--exclude-standard", "--directory", cwd=path
        ).splitlines()
        for name in ignored:
            parts = Path(name.rstrip("/")).parts
            known = bool(parts) and (
                parts[0] in {".venv", ".agent-state", ".worktrees", ".cache"}
                or "__pycache__" in parts
                or parts[-1] == ".DS_Store"
            )
            if not known:
                findings.append(f"Ignored content needs owner/retention/disposition: {path / name}")
        cache = path / ".cache"
        if cache.is_symlink():
            findings.append(f"Symlinked cache needs explicit external-root ownership: {cache}")
        elif cache.exists():
            for child in cache.iterdir():
                if child.name not in {"mypy", "ruff", "pip-audit"}:
                    findings.append(f"Unknown cache content preserved for disposition: {child}")
        untracked = git("ls-files", "--others", "--exclude-standard", cwd=path).splitlines()
        if untracked:
            findings.append(
                f"Untracked files need an owning task/disposition in {path}: " + ", ".join(untracked)
            )
        container = path / ".worktrees"
        if container.is_symlink():
            findings.append(f"Symlinked worktree container needs explicit storage ownership: {container}")
        elif container.exists():
            for child in container.iterdir():
                registered = any(
                    Path(t["worktree"]).absolute().is_relative_to(child.absolute()) for t in trees
                )
                if child.is_symlink() or not registered:
                    findings.append(
                        f"Unregistered worktree-container content preserved for disposition: {child}"
                    )
    return {
        "disk_bytes": used,
        "roots": [str(p) for p in roots],
        "ram": "Shared Codex app RAM is not attributable here; 10GB is a working target, not an enforced process cap",
        "removed": removed,
        "findings": findings,
    }


def remote_report() -> list[str]:
    registry = json.loads((ROOT / "config/ownership.json").read_text())
    state = ledger()
    findings: list[str] = []
    if not api(f"repos/{REPO}")["private"]:
        findings.append("Repository visibility is no longer private")
    branches = pages(f"repos/{REPO}/branches")
    prs = pages(f"repos/{REPO}/pulls?state=open")
    now = int(datetime.now(UTC).timestamp())
    for branch in branches:
        name = branch["name"]
        if name in registry["permanent_branches"]:
            continue
        match = WORK_BRANCH.fullmatch(name) or ADMIN_BRANCH.fullmatch(name)
        if not match or match[1] not in registry["owners"]:
            findings.append(f"Unowned/nonconforming remote branch: {name}")
            continue
        if name.startswith("work/"):
            task = state["tasks"].get(match["task"], {})
            lease = task.get("lease") or {}
            if (
                task.get("epoch") != int(match["epoch"])
                or lease.get("actor") != match[1]
                or not lease.get("session", "").replace("-", "").startswith(match["session"])
            ):
                findings.append(f"Branch no longer matches its task reservation: {name}")
        else:
            decision = api(f"repos/{REPO}/issues/{match['issue']}")
            if not decision.get("body") or match[1] not in registry["owners"]:
                findings.append(f"Maintenance branch lacks its decision: {name}")
        if not any(p["head"]["ref"] == name for p in prs):
            commit = api(f"repos/{REPO}/commits/{branch['commit']['sha']}")
            timestamp = datetime.fromisoformat(
                commit["commit"]["committer"]["date"].replace("Z", "+00:00")
            ).timestamp()
            if now - timestamp > 24 * 3600:
                findings.append(
                    f"Branch has no open PR and no commit for24h: {name}; inspect before disposition"
                )
    for pr in prs:
        body = pr.get("body") or ""
        import re

        task = re.search(r"^Task:\s*(T\d{3}|ADMIN)\s*$", body, re.MULTILINE)
        session = re.search(r"^Session:\s*([A-Za-z0-9-]+)\s*$", body, re.MULTILINE)
        epoch = re.search(r"^Epoch:\s*(\d+)\s*$", body, re.MULTILINE)
        try:
            assert task and session, "Missing task/session"
            check_branch(pr, task[1], session[1], int(epoch[1]) if epoch else None)
        except AssertionError as error:
            findings.append(f"PR#{pr['number']}: {error}")
    for key, task in state["tasks"].items():
        lease = task.get("lease") or {}
        submission = task.get("submission") or {}
        if task["state"] == "leased" and lease.get("expires_at", 0) < now:
            findings.append(f"{key}: expired lease; reconcile, do not delete work")
        if task["state"] == "review" and now - submission.get("submitted_at", now) > 24 * 3600:
            findings.append(f"{key}: review pending more than24h; lead recovery needed")
        if task["state"] == "review" and submission:
            pr = api(f"repos/{REPO}/pulls/{submission['pr']}")
            if pr.get("merged"):
                findings.append(f"{key}: merged PR#{pr['number']} needs ledger completion")
            elif pr["state"] == "closed":
                findings.append(f"{key}: closed PR#{pr['number']} needs release/reassignment")
    retention = json.loads((ROOT / "config/retention.json").read_text())
    for artifact in retention["artifacts"]:
        if date.fromisoformat(artifact["expires"]) <= date.today():
            findings.append(
                f"Artifact {artifact['id']} expired; {artifact['owner']} must apply its disposition rule"
            )
    return sorted(findings)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--remote", action="store_true")
    parser.add_argument("--clean-merged", action="store_true")
    parser.add_argument("--clean-cache", action="store_true")
    parser.add_argument(
        "--worktrees-stopped",
        action="store_true",
        help="Operator has stopped all processes using disposable worktrees",
    )
    parser.add_argument(
        "--worktree-add",
        nargs=2,
        metavar=("BRANCH", "PATH"),
        help="Create an owned worktree under the shared maintenance lock",
    )
    args = parser.parse_args()
    if args.remote:
        if args.clean_merged or args.clean_cache:
            parser.error("Remote audit is read-only")
        findings = remote_report()
        print(json.dumps({"findings": findings}, indent=2))
        raise SystemExit(bool(findings))
    lockdir = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir"))
    with (lockdir / "project-housekeeping.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.worktree_add:
            branch, path = args.worktree_add
            actor = api("user")["login"]
            match = WORK_BRANCH.fullmatch(branch) or ADMIN_BRANCH.fullmatch(branch)
            assert match and match[1] == actor, "Worktree must name its owner"
            registry = json.loads((ROOT / "config/ownership.json").read_text())
            assert actor in registry["owners"], "Enroll owner first"
            if branch.startswith("work/"):
                task = ledger()["tasks"][match["task"]]
                lease = task.get("lease") or {}
                assert task["state"] == "leased" and task["epoch"] == int(match["epoch"])
                assert lease.get("actor") == actor and lease.get("session", "").replace("-", "").startswith(
                    match["session"]
                )
                assert lease.get("expires_at", 0) > int(datetime.now(UTC).timestamp()) + 30, (
                    "Lease must be live"
                )
            else:
                assert actor in json.loads((ROOT / "config/coordination.json").read_text())["maintainers"]
                assert api(f"repos/{REPO}/issues/{match['issue']}").get("body"), "Decision issue required"
            git("fetch", "origin", "main")
            git("worktree", "add", "-b", branch, path, "origin/main")
            print(f"Created owned worktree: {branch}")
            return
        result = local_report(args.clean_merged, args.clean_cache, args.worktrees_stopped)
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["findings"]))


if __name__ == "__main__":
    main()
