"""Reconcile managed Issue status labels from the ledger; no Issue authorizes a claim."""
import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from coordination.github import GitHub
from coordination.core import eligible, live
repo = json.loads(Path("config/repository.json").read_text())["repository"]
github = GitHub(repo)
_, state, now = github.read()
for key, t in state["tasks"].items():
    if not t.get("issue"):
        continue
    label = "ready" if eligible(state, t, now) else t["state"]
    if label == "ready":
        label = "blocked"  # reset below for an actual eligible task
    if eligible(state, t, now):
        label = "ready"
    if t["state"] == "leased" and not live(t, now) and not eligible(state, t, now):
        label = "blocked"
    issue, _ = github.api(f"{github.prefix}/issues/{t['issue']}")
    labels = [x["name"] for x in issue["labels"] if not x["name"].startswith("state:")]
    labels.append("state:" + label)
    github.api(f"{github.prefix}/issues/{t['issue']}", "PATCH", {
        "labels": labels, "state": "closed" if t["state"] in {"done", "cancelled"} else "open"})
    print(key, label)
