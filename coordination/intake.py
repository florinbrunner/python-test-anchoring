"""Issue intake: full revision scans, durable reservations/receipts, disposable label hints."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from .github import GitHub

PENDING = "intake:pending"


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def snapshot(issue: dict[str, Any], comments: list[dict[str, Any]]) -> dict[str, Any]:
    """Exclude labels and issue.updated_at: hint/state-view writes aren't new input."""
    if "pull_request" in issue:
        raise RuntimeError("PR discussions use the PR review path")
    if issue["comments"] != len(comments):
        raise RuntimeError("Incomplete/concurrently changing comment inventory; retry scan")
    header = {
        "title": issue["title"],
        "body": issue.get("body") or "",
        "state": issue["state"],
        "author": issue["user"]["login"],
    }
    sources = [
        {
            "id": f"issue:{issue['number']}",
            "author": header["author"],
            "hash": digest(header),
            "url": issue["html_url"],
        }
    ]
    content = []
    for comment in sorted(comments, key=lambda c: c["id"]):
        entry = {
            "id": comment["id"],
            "author": comment["user"]["login"],
            "updated_at": comment["updated_at"],
            "body": comment.get("body") or "",
            "url": comment["html_url"],
        }
        content.append(entry)
        sources.append(
            {k: entry[k] for k in ("id", "author", "updated_at", "url")} | {"hash": digest(entry["body"])}
        )
    evidence = {
        "issue": issue["number"],
        "url": issue["html_url"],
        "version": digest(sources),
        "sources": sources,
    }
    return {
        **header,
        "comments": content,
        "evidence": evidence,
        "labels": [label["name"] for label in issue["labels"]],
    }


class Intake:
    def __init__(self, github: GitHub) -> None:
        self.github = github

    def pages(self, endpoint: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        separator = "&" if "?" in endpoint else "?"
        for page in range(1, 101):
            batch, _ = self.github.api(f"{endpoint}{separator}per_page=100&page={page}")
            rows.extend(batch)
            if len(batch) < 100:
                return rows
        raise RuntimeError("Intake pagination limit reached; scan was not complete")

    def observe(self, number: int) -> dict[str, Any]:
        endpoint = f"{self.github.prefix}/issues/{number}"
        before, _ = self.github.api(endpoint)
        comments = self.pages(endpoint + "/comments")
        after, _ = self.github.api(endpoint)
        if any(before[k] != after[k] for k in ("updated_at", "comments", "body", "title", "state")):
            raise RuntimeError("Issue changed while reading; retry before acting")
        return snapshot(after, comments)

    def scan(self) -> tuple[list[dict[str, Any]], dict[str, Any], int]:
        _, state, now = self.github.read()
        issues = self.pages(f"{self.github.prefix}/issues?state=all&sort=created&direction=asc")
        comments = self.pages(f"{self.github.prefix}/issues/comments?sort=created&direction=asc")
        by_issue: dict[int, list[dict[str, Any]]] = {}
        for comment in comments:
            number = int(comment["issue_url"].rsplit("/", 1)[1])
            by_issue.setdefault(number, []).append(comment)
        items = [
            snapshot(issue, by_issue.get(issue["number"], []))
            for issue in issues
            if "pull_request" not in issue
        ]
        return items, state.get("intake", {}), now

    def hints(self, items: list[dict[str, Any]], receipts: dict[str, Any]) -> None:
        for item in items:
            number = item["evidence"]["issue"]
            processed = (receipts.get(str(number), {}).get("receipt") or {}).get("version") == item[
                "evidence"
            ]["version"]
            has_label = PENDING in item["labels"]
            if processed and has_label:
                self.github.api(f"{self.github.prefix}/issues/{number}/labels/intake%3Apending", "DELETE")
            elif not processed and not has_label:
                self.github.api(f"{self.github.prefix}/issues/{number}/labels", "POST", {"labels": [PENDING]})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    scan = sub.add_parser("scan")
    scan.add_argument("--sync-hints", action="store_true")
    scan.add_argument("--summary", action="store_true", help="No issue/comment bodies in hosted logs")
    scan.add_argument("--all", action="store_true", help="Include already processed revisions")
    sub.add_parser("hint")
    baseline = sub.add_parser("baseline")
    baseline.add_argument("--op", required=True)
    for name in ("claim", "ack"):
        command = sub.add_parser(name)
        command.add_argument("issue", type=int)
        command.add_argument("--version", required=True)
        command.add_argument("--session", required=True)
        command.add_argument("--op", required=True)
        if name == "ack":
            command.add_argument("--epoch", type=int, required=True)
            command.add_argument("--disposition", choices=["handled", "waiting", "ignored"], required=True)
            command.add_argument("--note", required=True)
    args = vars(parser.parse_args())
    github = GitHub(json.loads(Path("config/repository.json").read_text())["repository"])
    intake = Intake(github)
    if args["action"] == "hint":
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        issue = event["issue"]
        if "pull_request" not in issue:
            number = int(issue["number"])
            github.api(f"{github.prefix}/issues/{number}/labels", "POST", {"labels": [PENDING]})
        return
    if args["action"] in {"scan", "baseline"}:
        items, receipts, now = intake.scan()
        if args["action"] == "baseline":
            # Explicit setup-only action: never baseline a comment, or overwrite a receipt.
            evidence = [
                item["evidence"]
                for item in items
                if not item["comments"] and str(item["evidence"]["issue"]) not in receipts
            ]
            print(
                json.dumps(
                    github.transact(
                        {
                            "action": "intake-baseline",
                            "task": "_intake",
                            "op": args["op"],
                            "evidence": {"items": evidence},
                        }
                    ),
                    indent=2,
                )
            )
            return
        if args["sync_hints"]:
            intake.hints(items, receipts)
        pending = []
        for item in items:
            row = receipts.get(str(item["evidence"]["issue"]), {})
            if not args["all"] and (row.get("receipt") or {}).get("version") == item["evidence"]["version"]:
                continue
            lease = row.get("lease") or {}
            pending.append(dict(item, reservation=row, claimable=lease.get("expires_at", 0) <= now))
        pending.sort(key=lambda item: ("owner-inbox" not in item["labels"], item["evidence"]["issue"]))
        if args["summary"]:
            pending = [
                {
                    "issue": item["evidence"]["issue"],
                    "url": item["evidence"]["url"],
                    "version": item["evidence"]["version"],
                    "claimable": item["claimable"],
                }
                for item in pending
            ]
        print(json.dumps({"pending": pending, "scanned_issues": len(items), "server_time": now}, indent=2))
        return
    observed = intake.observe(args["issue"])["evidence"]
    if observed["version"] != args["version"]:
        raise RuntimeError("Issue/comment revision changed; read again, do not act on stale text")
    mutation = dict(args, action="intake-" + args["action"], task="_intake", evidence=observed)
    print(json.dumps(github.transact(mutation), indent=2))


if __name__ == "__main__":
    main()
