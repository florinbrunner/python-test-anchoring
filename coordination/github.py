"""GitHub REST transport using the caller's own gh authentication; never prints tokens."""

import base64
import email.utils
import hashlib
import json
import re
import subprocess
import time
from datetime import UTC, datetime
from typing import Any

from .core import transition


class GitHub:
    def __init__(self, repo: str) -> None:
        self.repo = repo
        self.prefix = f"repos/{repo}"

    def api(
        self,
        endpoint: str,
        method: str = "GET",
        payload: dict[str, Any] | None = None,
        accept: str | None = None,
    ) -> tuple[Any, int]:
        args = ["gh", "api", "--method", method, "--include", endpoint]
        if accept:
            args += ["-H", "Accept: " + accept]
        if payload is not None:
            args += ["--input", "-"]
        p = subprocess.run(
            args,
            input=None if payload is None else json.dumps(payload),
            text=True,
            capture_output=True,
            timeout=60,
        )
        if p.returncode:
            raise RuntimeError(p.stderr.strip() or "GitHub API failed")
        raw = p.stdout.replace("\r\n", "\n")
        headers, body = raw.split("\n\n", 1)
        date = next(
            (
                line.split(":", 1)[1].strip()
                for line in headers.splitlines()
                if line.lower().startswith("date:")
            ),
            None,
        )
        if date is None:
            raise RuntimeError("GitHub server Date missing; cannot safely lease")
        now = int(email.utils.parsedate_to_datetime(date).timestamp())
        # Prevent wildly skewed local clocks from causing misleading operator displays.
        if abs(datetime.now(UTC).timestamp() - now) > 120:
            raise RuntimeError("Local clock differs from GitHub by over two minutes")
        return json.loads(body) if body.strip() else None, now

    def read_file(self, path: str, ref: str) -> tuple[dict[str, Any], int]:
        if path == "ledger.json":
            # Large Contents responses can stall; resolve the same immutable Git blob.
            commit, _ = self.api(f"{self.prefix}/git/commits/{ref}")
            tree, _ = self.api(f"{self.prefix}/git/trees/{commit['tree']['sha']}")
            entries = [entry for entry in tree["tree"] if entry["path"] == path]
            if tree["truncated"] or len(entries) != 1:
                raise RuntimeError("Incomplete ledger tree")
            entry = entries[0]
            if entry["type"] != "blob" or entry["mode"] != "100644":
                raise RuntimeError("Ledger must be an ordinary Git blob")
            blob, now = self.api(f"{self.prefix}/git/blobs/{entry['sha']}")
            if blob["encoding"] != "base64" or blob["sha"] != entry["sha"]:
                raise RuntimeError("Ledger blob encoding or identity differs")
            raw = base64.b64decode(blob["content"].replace("\n", ""), validate=True)
            identity = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            if len(raw) != blob["size"] or identity != entry["sha"]:
                raise RuntimeError("Ledger blob size or content differs")
            return json.loads(raw), now
        return self.api(f"{self.prefix}/contents/{path}?ref={ref}", accept="application/vnd.github.raw+json")

    def read(self) -> tuple[str, dict[str, Any], int]:
        ref, now = self.api(f"{self.prefix}/git/ref/heads/coordination")
        head = ref["object"]["sha"]
        state, _ = self.read_file("ledger.json", head)
        return head, state, now

    def commit(self, parent: str, state: dict[str, Any], message: str, valid_before: int) -> str:
        # Single-parent sibling commits plus non-force FF update provide optimistic CAS.
        commit, _ = self.api(f"{self.prefix}/git/commits/{parent}")
        tree, _ = self.api(
            f"{self.prefix}/git/trees",
            "POST",
            {
                "base_tree": commit["tree"]["sha"],
                "tree": [
                    {
                        "path": "ledger.json",
                        "mode": "100644",
                        "type": "blob",
                        "content": json.dumps(state, indent=2, sort_keys=True) + "\n",
                    }
                ],
            },
        )
        new, _ = self.api(
            f"{self.prefix}/git/commits",
            "POST",
            {"message": message, "tree": tree["sha"], "parents": [parent]},
        )
        latest, server_now = self.api(f"{self.prefix}/git/ref/heads/coordination")
        if latest["object"]["sha"] != parent or server_now >= valid_before - 30:
            raise RuntimeError("Ref changed or lease publication window closed; recompute")
        self.api(f"{self.prefix}/git/refs/heads/coordination", "PATCH", {"sha": new["sha"], "force": False})
        return new["sha"]

    def transact(self, command: dict[str, Any]) -> dict[str, Any]:
        actor, _ = self.api("user")
        for attempt in range(6):
            head, state, now = self.read()
            policy, now = self.read_file("config/coordination.json", "main")
            observed_command = command
            if command["action"] == "checkpoint-events":
                # Bind each CAS attempt to the actual immutable state read, never caller evidence.
                observed_command = dict(command, evidence={"ledger_parent": head})
            updated, result = transition(state, observed_command, actor["login"], now, policy)
            if result.get("replayed"):
                # A historical success is not fresh authority. Caller must check current lease.
                return dict(
                    result,
                    ledger_head=head,
                    server_time=now,
                    current_task=state["tasks"].get(command["task"]),
                    current_intake=state.get("intake", {}).get(str(command.get("issue"))),
                )
            valid_before = now + 120
            if (
                command["action"] in {"renew", "release", "submit"}
                and state["tasks"][command["task"]]["state"] == "leased"
            ):
                valid_before = min(valid_before, state["tasks"][command["task"]]["lease"]["expires_at"])
            if command["action"] == "intake-ack":
                valid_before = min(
                    valid_before, state["intake"][str(command["issue"])]["lease"]["expires_at"]
                )
            try:
                new_head = self.commit(
                    head, updated, f"{command['action']} {command['task']} ({command['op']})", valid_before
                )
                verified_head, verified, verified_now = self.read()
                return dict(
                    result,
                    ledger_head=verified_head,
                    committed_head=new_head,
                    server_time=verified_now,
                    current_task=verified["tasks"].get(command["task"]),
                    current_intake=verified.get("intake", {}).get(str(command.get("issue"))),
                )
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                # Even a lost response may mean success. Re-read and recompute with the SAME op.
                if attempt == 5:
                    raise RuntimeError(
                        f"Uncertain transaction; retry with the same --op {command['op']}"
                    ) from exc
                time.sleep(min(2**attempt, 8))
        raise AssertionError("unreachable")

    def pr(self, number: int) -> dict[str, Any]:
        pr, _ = self.api(f"{self.prefix}/pulls/{number}")
        body = pr.get("body") or ""

        def field(name: str, pattern: str) -> str | None:
            match = re.search(rf"^{name}:\s*({pattern})\s*$", body, re.MULTILINE)
            return match.group(1) if match else None

        epoch = field("Epoch", r"\d+")
        return {
            "task": field("Task", r"T\d{3}|ADMIN"),
            "author_session": field("Session", r"[A-Za-z0-9-]{16,80}"),
            "epoch": int(epoch) if epoch else None,
            "pr": number,
            "author": pr["user"]["login"],
            "state": pr["state"],
            "base": pr["base"]["ref"],
            "head": pr["head"]["sha"],
            "same_repository": (pr["head"].get("repo") or {}).get("full_name") == self.repo,
            "merged": pr["merged"],
            "merge_commit": pr["merge_commit_sha"],
        }
