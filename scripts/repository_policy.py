"""Small, deterministic ownership and documentation contracts shared by CI and maintenance."""

from __future__ import annotations

import fnmatch
import json
import re
import subprocess
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
TITLE = re.compile(r"^(feat|fix|test|docs|chore|ci|refactor|perf|build|revert)(\([a-z0-9-]+\))?: .{8,100}$")
WORK_BRANCH = re.compile(r"^work/([A-Za-z0-9-]+)/(?P<task>T\d{3})-e(?P<epoch>\d+)-(?P<session>[a-f0-9]{8})$")
ADMIN_BRANCH = re.compile(r"^admin/([A-Za-z0-9-]+)/(?P<issue>\d+)-[a-z0-9]+(?:-[a-z0-9]+)*$")


def tracked() -> list[str]:
    return subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().strip("\0").split("\0")


def owner_for(path: str, registry: dict[str, Any]) -> str | None:
    matches = [rule["owner"] for rule in registry["path_rules"] if fnmatch.fnmatchcase(path, rule["pattern"])]
    return matches[-1] if matches else None


def codeowners(registry: dict[str, Any]) -> str:
    return "# Generated from config/ownership.json; last matching rule wins.\n" + "".join(
        f"/{rule['pattern']} @{rule['owner']}\n" for rule in registry["path_rules"]
    )


def check_branch(pr: dict[str, Any], task: str, session: str, epoch: int | None = None) -> None:
    branch = pr["head"]["ref"]
    match = (ADMIN_BRANCH if task == "ADMIN" else WORK_BRANCH).fullmatch(branch)
    assert match and match[1] == pr["user"]["login"], "Branch must name its authenticated PR owner"
    if task == "ADMIN":
        assert re.search(rf"^Decision:\s*#{match['issue']}\s*$", pr.get("body") or "", re.MULTILINE), (
            "Branch decision mismatch"
        )
    else:
        assert match["task"] == task and int(match["epoch"]) == epoch, "Branch task/epoch mismatch"
        assert match["session"] == session.replace("-", "")[:8], "Branch session mismatch"
    assert TITLE.fullmatch(pr["title"]), "Use type: concise outcome for the PR/squash title"


def check_docs(paths: list[str]) -> None:
    for name in paths:
        if not name.endswith(".md"):
            continue
        text = (ROOT / name).read_text()
        prose = re.sub(r"(?ms)^```.*?^```[^\n]*$", "", text)
        if name != ".github/pull_request_template.md":
            assert len(re.findall(r"^# .+", prose, re.MULTILINE)) == 1, f"Use one H1: {name}"
        for link in re.findall(r"\[[^\]]*\]\(([^\n)]+)\)", prose):
            url = urlsplit(link.strip("<>"))
            if url.scheme or url.netloc or not url.path:
                continue
            target = (ROOT / name).parent / unquote(url.path)
            assert target.resolve().is_relative_to(ROOT) and target.exists(), (
                f"Broken/escaping local link in {name}: {link}"
            )


def check_contracts() -> None:
    paths = tracked()
    registry = json.loads((ROOT / "config/ownership.json").read_text())
    policy = json.loads((ROOT / "config/coordination.json").read_text())
    assert set(registry["owners"]) <= set(policy["members"]), "Ownership requires enrolled principals"
    for name in paths:
        assert owner_for(name, registry) in registry["owners"], f"Unowned tracked file: {name}"
    for rule in registry["path_rules"]:
        assert rule["owner"] in registry["owners"] and rule["purpose"], "Incomplete path ownership"
    assert (ROOT / ".github/CODEOWNERS").read_text() == codeowners(registry), (
        "Regenerate CODEOWNERS from ownership.json"
    )
    for branch in ("main", "coordination"):
        assert registry["permanent_branches"][branch]["owner"] in registry["owners"]
    check_docs(paths)
    deps = json.loads((ROOT / "config/dependencies.json").read_text())["environments"]
    registered = {item[key] for item in deps for key in ("input", "lock")}
    discovered = {p for p in paths if p.startswith("requirements/") and p.endswith((".in", ".txt"))}
    assert registered == discovered, "Register every dependency input/lock; no unaudited environments"
    for item in deps:
        assert item["owner"] in registry["owners"] and item["purpose"] and item["python"]
        locked = (ROOT / item["lock"]).read_text()
        for line in (ROOT / item["input"]).read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                assert re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9_.+-]+", line), "Pin direct inputs exactly"
                assert line.replace("_", "-").lower() + " " in locked.replace("_", "-").lower(), (
                    f"Input absent from lock: {line}"
                )
        assert "--hash=sha256:" in locked, "Lock must include integrity hashes"
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert not project.get("dependencies") or any(x["input"] == "requirements/runtime.in" for x in deps), (
        "Register a runtime lock before adding runtime dependencies"
    )
    retention = json.loads((ROOT / "config/retention.json").read_text())
    assert 0 < retention["disk_warning_bytes"] < retention["disk_limit_bytes"] <= 10_000_000_000
    for artifact in retention["artifacts"]:
        required = {
            "id",
            "owner",
            "source",
            "sha256",
            "purpose",
            "consumer",
            "next_action",
            "location",
            "access",
            "created",
            "expires",
            "superseded_when",
        }
        assert required <= artifact.keys() and all(artifact[k] for k in required), (
            "Incomplete artifact disposition record"
        )
        assert artifact["owner"] in registry["owners"]
        assert re.fullmatch(r"[a-f0-9]{64}", artifact["sha256"])
    print(
        "Ownership, CODEOWNERS, documentation links, dependency registration and retention contracts passed"
    )


if __name__ == "__main__":
    check_contracts()
