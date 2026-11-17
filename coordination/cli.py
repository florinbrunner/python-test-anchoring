"""Run `python3 -m coordination.cli --help` from a fresh main checkout."""

import argparse
import json
import sys
import uuid
from pathlib import Path

from .core import Rejected, eligible
from .github import GitHub


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", default=json.loads(Path("config/repository.json").read_text())["repository"])
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("status")
    for action in ("claim", "renew", "release", "submit", "complete", "enable", "cancel", "reopen"):
        s = sub.add_parser(action)
        s.add_argument("task")
        s.add_argument("--op", required=True, help="Fresh UUID; reuse only to retry the exact same command")
        if action in {"claim", "renew", "release", "submit"}:
            s.add_argument("--session", required=True)
        if action in {"renew", "release", "submit"}:
            s.add_argument("--epoch", type=int, required=True)
        if action in {"renew", "release", "enable", "cancel", "reopen"}:
            s.add_argument("--note", required=True)
        if action in {"submit", "complete"}:
            s.add_argument("--pr", type=int, required=True)
    review = sub.add_parser("review")
    review.add_argument("--pr", type=int, required=True)
    review.add_argument("--head", required=True)
    review.add_argument("--session", required=True)
    review.add_argument("--verdict", choices=["accept", "changes", "recovery", "resume"], required=True)
    review.add_argument("--note", required=True)
    review.add_argument("--op", required=True)
    sync = sub.add_parser("sync-catalog")
    sync.add_argument("--op", required=True)
    checkpoint = sub.add_parser("checkpoint-events", help="Maintainer-only explicit event checkpoint")
    checkpoint.add_argument("--note", required=True)
    checkpoint.add_argument("--op", required=True, help="Reuse this UUID for uncertain retries")
    sub.add_parser("uuid")
    a = vars(p.parse_args())
    if a["action"] == "uuid":
        print(uuid.uuid4())
        return
    github = GitHub(a.pop("repo"))
    if a["action"] == "status":
        head, state, now = github.read()
        print(
            json.dumps(
                {
                    "ledger_head": head,
                    "server_time": now,
                    "reviews": state.get("reviews", {}),
                    "tasks": [
                        {
                            "id": k,
                            "title": t["title"],
                            "lane": t["lane"],
                            "priority": t["priority"],
                            "state": t["state"],
                            "claimable": eligible(state, t, now),
                            "gate": t.get("gate"),
                            "human_owner": t["human_owner"],
                            "depends_on": t["depends_on"],
                            "allowed_paths": t["allowed_paths"],
                            "acceptance": t["acceptance"],
                            "issue": t.get("issue"),
                            "epoch": t["epoch"],
                            "lease": t["lease"],
                            "submission": t["submission"],
                            "review": state.get("reviews", {}).get(str((t["submission"] or {}).get("pr"))),
                        }
                        for k, t in state["tasks"].items()
                    ],
                },
                indent=2,
            )
        )
        return
    if a["action"] == "review":
        a["task"] = "_review"
    if a["action"] == "checkpoint-events":
        a["task"] = "_events"
    if a["action"] == "sync-catalog":
        catalog, _ = github.read_file("config/tasks.json", "main")
        a["task"] = "_catalog"
        a["evidence"] = {"catalog": catalog}
    if a["action"] in {"cancel", "reopen"}:
        _, state, _ = github.read()
        submitted = state["tasks"][a["task"]].get("submission")
        if submitted:
            a["evidence"] = github.pr(submitted["pr"])
    if "pr" in a:
        a["evidence"] = github.pr(a["pr"])
    print(json.dumps(github.transact(a), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (Rejected, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
