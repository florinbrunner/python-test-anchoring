# Opportunistic worker contract

A worker is a bounded session belonging to one human. A subscription is not an
identity, and two tools under one GitHub account are not independent reviewers.
Finish previous assignments before polling this project. Do not install or start
background loops as part of onboarding; each member controls their own runner.

Use a fresh checkout of main for the queue client and an isolated worktree for code.
Keep operation IDs and session IDs in `.agent-state/` or outside Git. Example:

```sh
python3 -m coordination.cli uuid   # save as SESSION
python3 -m coordination.cli uuid   # save as CLAIM_OP
python3 -m coordination.cli status
python3 -m coordination.cli claim T001 --session "$SESSION" --op "$CLAIM_OP"
```

Read the returned `current_task`, epoch, actor/session and expiry; a replayed receipt
may describe an old claim. Fetch status again before acting on an uncertain result.
Only a live matching remote lease authorizes work. Create a unique branch such as
`work/T001-e1-<short-session>` and worktree under a sibling directory. Never share
a mutable checkout or branch across workers. Do not copy credentials into worktrees.

Every 15 minutes, renew with a **new operation UUID** and concrete progress:

```sh
python3 -m coordination.cli renew T001 --session "$SESSION" --epoch 1 \
  --op "$RENEW_OP" --note 'Domain schema implemented; two failure fixtures pass'
```

A normal lease is 60 minutes; one attempt may last at most 6 hours. This bounds an
abandoned heartbeat loop. Expired workers must stop edits/pushes. The coordinator
cannot kill a stale process, so every accepted effect also checks the epoch.

Before pushing: recheck live authority, scope and `make check`. Open a PR using its
template, then register the current head:

```sh
python3 -m coordination.cli submit T001 --session "$SESSION" --epoch 1 \
  --op "$SUBMIT_OP" --pr 24
# If CI checked governance before registration, rerun the current-head failed run:
gh run list --workflow ci.yml --branch work/T001-e1-SHORT --limit 5
gh run rerun RUN_ID --failed
```

Use actual IDs; the examples are placeholders. Submission enters review and retains
the attempt and exclusive resource. A review is not a live implementation lease.
A worker may start a **new session** for a new task after finishing its handoff, if
caps permit. To revise a submitted PR, the same session/epoch must remain in review;
coordinate with its reviewer, push changes, then `submit` again with a fresh op to
pin the new head and rerun current-head governance. Never reuse an op for new intent.
Review approvals are dismissed by GitHub on new commits.

| Event | Required response |
|---|---|
| Two workers race | One remote ref update wins; loser rereads and selects another task |
| Network response lost | Stop side effects; retry exact command with same op; inspect current authority |
| Crash, lease still live | Reconcile saved intent and remote state before resuming the same session |
| Expired/superseded lease | Do not renew/release/push it; preserve branch/handoff, reclaim into a new epoch/worktree |
| Rate limit/auth loss | Stop; exponential backoff with jitter; never switch to paid API or another person's token |
| Review backlog full | Preserve local branch; seek review or release with handoff; don't mint more tasks |
| Owner silent for 15 minutes | Create/update owner-inbox item, release affected live lease, continue independent work |
| Empty queue | Exit; a member-installed loop may poll again after 5–15 minutes with jitter |

A loop should acquire a local exclusive lock, verify previous assignments are done,
read remote status, choose a P0 eligible task in an agreed lane, claim, work, submit
and exit. Never heartbeat idle sessions. Limit retries, honor subscription limits,
and persist one handoff before stopping. No token sharing; no recursive unbounded
worker spawning. Twelve workers is a global ceiling, four per person, not a target.
The six-item review cap applies at claim and first submission. Human review is scarce.

Handoff: task/epoch/session; branch and commit; acceptance items completed; exact
validation commands; evidence type (simulation/fixture/pilot/evaluation); remaining
work; blocker/decision link; next safe step; AI tools; external code attribution.
