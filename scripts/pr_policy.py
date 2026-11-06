"""Trusted-base PR policy. Reads metadata only; never imports or executes PR code."""

import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.repository_policy import check_branch


def api(endpoint: str, raw: bool = False) -> Any:
    args = ["gh", "api", endpoint]
    if raw:
        args += ["-H", "Accept: application/vnd.github.raw+json"]
    return json.loads(subprocess.check_output(args, text=True))


def check(
    event: dict[str, Any],
    state: dict[str, Any],
    files: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
) -> str:
    pr = event["pull_request"]
    body = pr.get("body") or ""

    def field(name: str, pattern: str) -> str:
        m = re.search(rf"^{name}:\s*({pattern})\s*$", body, re.MULTILINE)
        assert m, f"Missing or invalid {name} in PR body"
        return m.group(1)

    key = field("Task", r"T\d{3}|ADMIN")
    review = state.get("reviews", {}).get(str(pr["number"]), {})
    assert review.get("verdict") == "accept" and review.get("head") == pr["head"]["sha"], (
        "Lead review required for this exact head"
    )
    assert policy and review.get("actor") in policy["maintainers"], (
        "Review must come from the lead integration principal"
    )
    if key == "ADMIN":
        assert policy and pr["user"]["login"] in policy["maintainers"], (
            "Administrative PR requires an enrolled maintainer"
        )
        field("Decision", r"#\d+")
        author_session = field("Session", r"[A-Za-z0-9-]{16,80}")
        assert review.get("session") and review["session"] != author_session, (
            "Administrative work needs a fresh reviewer session"
        )
        field("AI-Tools", r".+")
        check_branch(pr, key, author_session)
        assert pr["base"]["ref"] == "main", "Administrative PR must target main"
        assert pr["head"]["repo"]["full_name"] == pr["base"]["repo"]["full_name"], (
            "Use a same-repository branch"
        )
        for item in files:
            for name in (item["filename"], item.get("previous_filename")):
                if name:
                    assert any(fnmatch.fnmatchcase(name, pat) for pat in policy["administrative_paths"]), (
                        f"Out-of-scope administrative path: {name}"
                    )
        return key
    epoch = int(field("Epoch", r"\d+"))
    session = field("Session", r"[A-Za-z0-9-]{16,80}")
    field("AI-Tools", r".+")
    check_branch(pr, key, session, epoch)
    assert key in state["tasks"], "Unknown task"
    t = state["tasks"][key]
    assert t["state"] == "review", "Use queue submit before requesting review"
    assert t["epoch"] == epoch and t["lease"]["session"] == session, "Stale task attempt"
    assert t["lease"]["actor"] == pr["user"]["login"], "PR author differs from lease principal"
    assert t["submission"]["pr"] == pr["number"], "PR is not the current submission"
    assert t["submission"]["head"] == pr["head"]["sha"], "Head changed; refresh queue submission"
    assert pr["base"]["ref"] == "main", "PR must target main"
    assert pr["head"]["repo"]["full_name"] == pr["base"]["repo"]["full_name"], "Use a same-repository branch"
    for file in files:
        for name in (file["filename"], file.get("previous_filename")):
            if name:
                assert any(fnmatch.fnmatchcase(name, pat) for pat in t["allowed_paths"]), (
                    f"Out-of-scope path: {name}"
                )
    return key


def relevant(state: dict[str, Any], task: str, pr: int) -> dict[str, Any]:
    return {"task": state.get("tasks", {}).get(task), "review": state.get("reviews", {}).get(str(pr))}


def main() -> None:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    repo = os.environ["GITHUB_REPOSITORY"]
    ref = api(f"repos/{repo}/git/ref/heads/coordination")["object"]["sha"]
    state = api(f"repos/{repo}/contents/ledger.json?ref={ref}", raw=True)
    pr_number = event["number"]
    # Fetch current PR, not an obsolete webhook payload.
    expected_head = event["pull_request"]["head"]["sha"]
    event["pull_request"] = api(f"repos/{repo}/pulls/{pr_number}")
    assert event["pull_request"]["head"]["sha"] == expected_head, (
        "Obsolete workflow head; use the current-head run"
    )
    files = []
    for page in range(1, 31):
        batch = api(f"repos/{repo}/pulls/{pr_number}/files?per_page=100&page={page}")
        files.extend(batch)
        if len(batch) < 100:
            break
    assert len(files) == event["pull_request"]["changed_files"], "Incomplete file inventory"
    assert api(f"repos/{repo}/pulls/{pr_number}")["head"]["sha"] == expected_head, (
        "Head changed during policy check"
    )
    policy = json.loads(Path("config/coordination.json").read_text())
    key = check(event, state, files, policy)
    latest_ref = api(f"repos/{repo}/git/ref/heads/coordination")["object"]["sha"]
    if latest_ref != ref:
        latest = api(f"repos/{repo}/contents/ledger.json?ref={latest_ref}", raw=True)
        # Unrelated workers' heartbeats should not invalidate this PR's acceptance.
        assert relevant(state, key, pr_number) == relevant(latest, key, pr_number), (
            "This PR's task/review changed; rerun"
        )
    print(f"Policy passed for {key} at head {expected_head}; lead rechecks current acceptance before merge")


if __name__ == "__main__":
    main()
