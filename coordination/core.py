"""Pure queue transitions. GitHub ref fast-forward is the transaction boundary.

This coordinates trusted teammates; it is not a security boundary against a
collaborator who can bypass the CLI and write the ledger directly.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any

# GitHub JSON payloads are dynamic at the boundary; transition guards validate them.
Record = dict[str, Any]

PROTOCOL = 1
STATES = {"ready", "leased", "review", "done", "cancelled"}


class Rejected(ValueError):
    pass


def require(condition: object, message: str) -> None:
    if not condition:
        raise Rejected(message)


def validate(state: Record) -> None:
    require(state.get("protocol") == PROTOCOL, "Unsupported ledger protocol; update your client")
    tasks = state["tasks"]
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(key: str) -> None:
        require(key in tasks, f"Unknown dependency {key}")
        require(key not in visiting, "Dependency cycle")
        if key in visited:
            return
        visiting.add(key)
        t = tasks[key]
        require(t["state"] in STATES, "Unknown task state")
        require(t["epoch"] >= 0, "Invalid epoch")
        for dep in t["depends_on"]:
            visit(dep)
        visiting.remove(key)
        visited.add(key)

    for key in tasks:
        visit(key)


def initial(catalog: list[Record]) -> Record:
    state: Record = {"protocol": PROTOCOL, "tasks": {}, "operations": {}, "events": []}
    for spec in catalog:
        key = spec["id"]
        require(key not in state["tasks"], "Duplicate task ID")
        state["tasks"][key] = dict(spec, state="ready", epoch=0, lease=None, submission=None)
    validate(state)
    return state


def live(t: Record, now: int) -> bool:
    return t["state"] == "leased" and t["lease"]["expires_at"] > now


def eligible(state: Record, task: Record, now: int) -> bool:
    if task["state"] not in {"ready", "leased"} or live(task, now) or task.get("gate"):
        return False
    return all(state["tasks"][d]["state"] == "done" for d in task["depends_on"])


def token_matches(t: Record, command: Record, actor: str) -> None:
    lease = t.get("lease") or {}
    require(lease.get("actor") == actor, "Lease belongs to a different GitHub principal")
    require(lease.get("session") == command.get("session"), "Session mismatch")
    require(t["epoch"] == command.get("epoch"), "Stale fencing epoch")


def same_prose_spacing(before: Any, after: Any) -> bool:
    """Compare display text only, preserving acceptance-item count and order."""
    if isinstance(before, str) and isinstance(after, str):
        return "".join(before.split()) == "".join(after.split())
    if isinstance(before, list) and isinstance(after, list):
        return len(before) == len(after) and all(
            isinstance(a, str) and isinstance(b, str) and same_prose_spacing(a, b)
            for a, b in zip(before, after, strict=True)
        )
    return False


def transition(
    original: Record, command: Record, actor: str, now: int, policy: Record
) -> tuple[Record, Record]:
    """Apply one authenticated command, with stable operation IDs for uncertain retries."""
    validate(original)
    require(actor in policy["members"], "Principal is not an enrolled member")
    op = command.get("op", "")
    require(bool(re.fullmatch(r"[A-Za-z0-9-]{16,80}", op)), "Use a persistent UUID operation ID")
    fingerprint = hashlib.sha256(
        json.dumps([actor, {k: v for k, v in command.items() if k != "evidence"}], sort_keys=True).encode()
    ).hexdigest()
    previous = original["operations"].get(op)
    if previous:
        require(previous["fingerprint"] == fingerprint, "Operation ID reused with different payload")
        return copy.deepcopy(original), dict(previous["result"], replayed=True)
    state = copy.deepcopy(original)
    key, action = command["task"], command["action"]
    owner = actor in policy["maintainers"]
    if action == "checkpoint-events":
        require(owner, "Only maintainers checkpoint event history")
        require(len(command.get("note", "").strip()) >= 10, "Record the checkpoint decision and reason")
        parent = command.get("evidence", {}).get("ledger_parent", "")
        require(bool(re.fullmatch(r"[0-9a-f]{40}", parent)), "Checkpoint needs an immutable ledger parent")
        events = state["events"]
        require(bool(events), "No active events to checkpoint")
        # The parent retains the original ledger bytes; this digest identifies its event values.
        checkpoint = {
            "parent": parent,
            "path": "ledger.json",
            "event_count": len(events),
            "events_sha256": hashlib.sha256(
                json.dumps(events, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            "earliest_at": min(event["at"] for event in events),
            "latest_at": max(event["at"] for event in events),
            "at": now,
            "actor": actor,
            "op": op,
        }
        state.setdefault("event_checkpoints", []).append(checkpoint)
        result = {"task": key, "action": action, "op": op, "checkpoint": copy.deepcopy(checkpoint)}
        state["events"] = [
            {"at": now, "actor": actor, "command": copy.deepcopy(command), "result": copy.deepcopy(result)}
        ]
        state["operations"][op] = {"fingerprint": fingerprint, "result": copy.deepcopy(result)}
        return state, result
    if action.startswith("intake-"):
        require(owner, "Only the lead integration principal processes intake")
        records = state.setdefault("intake", {})
        if action == "intake-baseline":
            for observed in command.get("evidence", {}).get("items", []):
                require(len(observed["sources"]) == 1, "Baseline cannot acknowledge comments")
                number = str(observed["issue"])
                if number not in records:
                    records[number] = {
                        "epoch": 0,
                        "lease": None,
                        "receipt": dict(
                            observed,
                            at=now,
                            actor=actor,
                            disposition="baseline",
                            note="Existing setup issue; future comments remain pending",
                        ),
                    }
        else:
            observed = command.get("evidence", {})
            require(observed.get("issue") == command.get("issue"), "Issue mismatch")
            require(observed.get("version") == command.get("version"), "Issue changed; read current content")
            require(bool(re.fullmatch(r"[a-f0-9]{64}", command.get("version", ""))), "Invalid intake version")
            session = command.get("session", "")
            require(bool(re.fullmatch(r"[A-Za-z0-9-]{16,80}", session)), "Use an intake session UUID")
            row = records.setdefault(str(command["issue"]), {"epoch": 0, "lease": None, "receipt": None})
            lease = row.get("lease") or {}
            if action == "intake-claim":
                require(
                    (row.get("receipt") or {}).get("version") != command["version"],
                    "Revision already processed",
                )
                require(not lease or lease["expires_at"] <= now, "Intake already reserved")
                row["epoch"] += 1
                row["lease"] = {
                    "actor": actor,
                    "session": session,
                    "version": command["version"],
                    "expires_at": now + 900,
                }
            elif action == "intake-ack":
                require(
                    lease.get("actor") == actor
                    and lease.get("session") == session
                    and row["epoch"] == command.get("epoch"),
                    "Stale intake owner or epoch",
                )
                require(
                    lease.get("expires_at", 0) > now and lease.get("version") == command["version"],
                    "Intake lease expired or revision changed",
                )
                require(
                    command.get("disposition") in {"handled", "waiting", "ignored"},
                    "Unknown intake disposition",
                )
                require(len(command.get("note", "").strip()) >= 10, "Record outcome and next action")
                row["receipt"] = dict(
                    observed, at=now, actor=actor, disposition=command["disposition"], note=command["note"]
                )
                row["lease"] = None
            else:
                raise Rejected("Unknown intake action")
        result = {
            "task": key,
            "action": action,
            "op": op,
            "intake": copy.deepcopy(records.get(str(command.get("issue")))),
        }
        state["events"].append(
            {"at": now, "actor": actor, "command": copy.deepcopy(command), "result": copy.deepcopy(result)}
        )
        state["operations"][op] = {"fingerprint": fingerprint, "result": copy.deepcopy(result)}
        return state, result
    if action == "sync-catalog":
        require(owner, "Only maintainers synchronize the reviewed catalog")
        specs = command.get("evidence", {}).get("catalog", [])
        proposed = initial(specs)
        require(set(state["tasks"]) <= set(proposed["tasks"]), "Catalog cannot remove ledger tasks")
        for task_id, item in proposed["tasks"].items():
            if task_id not in state["tasks"]:
                state["tasks"][task_id] = item
                continue
            current = state["tasks"][task_id]
            fields = [k for k in item if k not in {"state", "epoch", "lease", "submission", "gate"}]
            # Refresh a still-pending gate's description, never its approval state.
            # An enabled gate stays enabled; removing a gate still needs enable.
            if current.get("gate") and item.get("gate"):
                fields.append("gate")
            changed = [k for k in fields if current.get(k) != item[k]]
            if changed:
                spacing_fix = (
                    current.get("lease") is None
                    and current.get("submission") is None
                    and all(
                        k in {"title", "acceptance"} and same_prose_spacing(current.get(k), item[k])
                        for k in changed
                    )
                )
                require(
                    current["state"] == "ready" and (current["epoch"] == 0 or spacing_fix),
                    "Previously attempted tasks allow only ready, unreserved prose-spacing fixes; "
                    "scope changes need unstarted ready tasks or follow-up work",
                )
                for field in fields:
                    current[field] = copy.deepcopy(item[field])
        validate(state)
        result = {"task": key, "action": action, "op": op, "task_count": len(state["tasks"])}
        state["events"].append(
            {"at": now, "actor": actor, "command": copy.deepcopy(command), "result": copy.deepcopy(result)}
        )
        state["operations"][op] = {"fingerprint": fingerprint, "result": copy.deepcopy(result)}
        return state, result
    if action == "review":
        require(owner, "Only the lead integration principal records review decisions")
        evidence = command.get("evidence", {})
        require(evidence.get("pr") == command.get("pr"), "Review PR mismatch")
        require(evidence.get("head") == command.get("head"), "PR moved since review; inspect the new head")
        require(
            evidence.get("state") == "open"
            and evidence.get("base") == "main"
            and evidence.get("same_repository"),
            "Review needs an open same-repository PR into main",
        )
        require(bool(re.fullmatch(r"[0-9a-f]{40}", command.get("head", ""))), "Invalid reviewed head")
        session = command.get("session", "")
        require(bool(re.fullmatch(r"[A-Za-z0-9-]{16,80}", session)), "Use a reviewer session UUID")
        require(len(command.get("note", "").strip()) >= 10, "Record the finding or validation, not ceremony")
        task_id = evidence.get("task")
        if task_id == "ADMIN":
            require(
                evidence.get("author") in policy["maintainers"],
                "Administrative PR must belong to a maintainer",
            )
            author_session = evidence.get("author_session")
            require(
                bool(re.fullmatch(r"[A-Za-z0-9-]{16,80}", author_session or "")),
                "Administrative PR must name its implementation Session",
            )
        else:
            require(task_id in state["tasks"], "Unknown reviewed task")
            task = state["tasks"][task_id]
            require(
                task["state"] == "review" and task["submission"]["pr"] == command["pr"],
                "PR is not the task's current submitted attempt",
            )
            require(task["epoch"] == evidence.get("epoch"), "PR body has a stale task epoch")
            require(task["lease"]["actor"] == evidence.get("author"), "Preserve the original PR author")
            author_session = task["lease"]["session"]
        require(
            not author_session or session != author_session,
            "Use a fresh reviewer session, not the implementation session",
        )
        reviews = state.setdefault("reviews", {})
        previous = reviews.get(str(command["pr"]), {})
        rounds = previous.get("fix_rounds", 0)
        recoveries = previous.get("recoveries", 0)
        verdict = command.get("verdict")
        require(verdict in {"accept", "changes", "recovery", "resume"}, "Unknown review verdict")
        if verdict == "resume":
            require(previous.get("verdict") == "recovery", "Resume only after diagnosing recovery")
            require(
                recoveries < 1, "Recovery already attempted; split or replace this PR instead of another loop"
            )
            recoveries += 1
        else:
            require(previous.get("verdict") != "recovery", "Recovery required before another review/fix loop")
            if verdict == "changes" and not (
                previous.get("verdict") == "changes" and previous.get("head") == command["head"]
            ):
                if recoveries or rounds >= policy.get("max_fix_rounds", 2):
                    verdict = "recovery"
                else:
                    rounds += 1
        if task_id != "ADMIN":
            # Lead may patch a minor defect, then review the new head without stealing authorship.
            task["submission"]["head"] = command["head"]
        review = {
            "pr": command["pr"],
            "task": task_id,
            "head": command["head"],
            "actor": actor,
            "session": session,
            "verdict": verdict,
            "fix_rounds": rounds,
            "recoveries": recoveries,
            "note": command["note"],
            "at": now,
        }
        reviews[str(command["pr"])] = review
        result = {"task": key, "action": action, "op": op, "review": copy.deepcopy(review)}
        state["events"].append(
            {"at": now, "actor": actor, "command": copy.deepcopy(command), "result": copy.deepcopy(result)}
        )
        state["operations"][op] = {"fingerprint": fingerprint, "result": copy.deepcopy(result)}
        return state, result
    require(key in state["tasks"], "Unknown task")
    t = state["tasks"][key]
    if action == "claim":
        require(eligible(state, t, now), "Task is held, gated, complete, or has incomplete dependencies")
        session = command.get("session", "")
        require(bool(re.fullmatch(r"[A-Za-z0-9-]{16,80}", session)), "Use a unique session UUID")
        active = [v for v in state["tasks"].values() if live(v, now)]
        reviews = [v for v in state["tasks"].values() if v["state"] == "review"]
        require(not any(v["lease"]["session"] == session for v in active), "Session already owns work")
        require(len(active) < policy["max_active"], "Global active-worker budget exhausted")
        require(
            sum(v["lease"]["actor"] == actor for v in active) < policy["max_per_member"],
            "Member active-worker budget exhausted",
        )
        require(len(reviews) < policy["max_review_backlog"], "Review backlog full; help reviewers or stop")
        reserved = [v for v in state["tasks"].values() if live(v, now) or v["state"] == "review"]
        require(
            not any(set(t["resources"]) & set(v["resources"]) for v in reserved),
            "Exclusive resource is reserved",
        )
        t["epoch"] += 1
        t["state"] = "leased"
        t["submission"] = None
        t["lease"] = {
            "actor": actor,
            "session": session,
            "started_at": now,
            "expires_at": now + policy["lease_seconds"],
            "progress": "claimed",
        }
    elif action in {"renew", "release", "submit"}:
        token_matches(t, command, actor)
        # A review may be refreshed to bind a new PR head, but not silently reassigned.
        refreshing = action == "submit" and t["state"] == "review"
        require(live(t, now) or refreshing, "Lease expired or task no longer leased; stop and reclaim")
        if action == "renew":
            require(len(command.get("note", "").strip()) >= 10, "Heartbeat needs concrete progress")
            deadline = t["lease"]["started_at"] + policy["max_attempt_seconds"]
            require(now < deadline, "Attempt limit reached; release with handoff")
            t["lease"]["expires_at"] = min(now + policy["lease_seconds"], deadline)
            t["lease"]["progress"] = command["note"]
        elif action == "release":
            require(bool(command.get("note")), "Release needs a handoff note")
            t.update(state="ready", lease=None, submission=None)
        else:
            evidence = command.get("evidence", {})
            require(evidence.get("pr") == command.get("pr"), "Evidence PR differs from command")
            require(evidence.get("author") == actor, "PR must be authored by the lease principal")
            require(
                evidence.get("base") == "main" and evidence.get("same_repository"),
                "Use a same-repository PR into main",
            )
            require(evidence.get("state") == "open", "PR must be open")
            require(bool(re.fullmatch(r"[0-9a-f]{40}", evidence.get("head", ""))), "Invalid PR head")
            if refreshing:
                require(t["submission"]["pr"] == evidence["pr"], "A review refresh cannot replace the PR")
            t["state"] = "review"
            t["submission"] = {"pr": evidence["pr"], "head": evidence["head"], "submitted_at": now}
    elif action == "complete":
        require(owner, "Only an enrolled maintainer reconciles completion")
        require(t["state"] == "review", "Only submitted work can complete")
        evidence = command.get("evidence", {})
        require(
            evidence.get("merged") is True and evidence.get("base") == "main",
            "Completion needs a merged PR into main",
        )
        require(
            evidence.get("pr") == t["submission"]["pr"] and evidence.get("head") == t["submission"]["head"],
            "Merged PR/head differs from submission",
        )
        require(bool(evidence.get("merge_commit")), "Missing merge commit")
        review = state.get("reviews", {}).get(str(evidence["pr"]), {})
        require(
            review.get("verdict") == "accept" and review.get("head") == evidence["head"],
            "Completion needs lead acceptance of the merged head",
        )
        t["state"] = "done"
        t["merge_commit"] = evidence["merge_commit"]
    elif action in {"enable", "cancel", "reopen"}:
        require(owner, "Maintainer decision required")
        require(len(command.get("note", "").strip()) >= 10, "Record the decision and reason")
        require(t["state"] != "done", "Completed tasks are immutable; create a follow-up")
        if t["state"] == "review" and action in {"cancel", "reopen"}:
            evidence = command.get("evidence", {})
            require(
                evidence.get("pr") == t["submission"]["pr"]
                and evidence.get("state") == "closed"
                and evidence.get("merged") is False,
                "Close the unmerged review PR before reassigning or cancelling",
            )
        if action == "enable":
            require(t["state"] == "ready" and t.get("gate"), "Task is not gated")
            t["gate"] = None
        elif action == "cancel":
            t["state"] = "cancelled"
            t["epoch"] += 1
        else:
            require(t["state"] == "review", "Reopen only after reviewing submitted work")
            t.update(state="ready", lease=None, submission=None, epoch=t["epoch"] + 1)
    else:
        raise Rejected("Unknown action")
    result = {
        "task": key,
        "action": action,
        "state": t["state"],
        "epoch": t["epoch"],
        "lease": t["lease"],
        "submission": t["submission"],
        "op": op,
    }
    state["events"].append(
        {"at": now, "actor": actor, "command": copy.deepcopy(command), "result": copy.deepcopy(result)}
    )
    state["operations"][op] = {"fingerprint": fingerprint, "result": copy.deepcopy(result)}
    validate(state)
    return state, result
