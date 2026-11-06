# Lead implementation loop

Florin [authorized implementation and worker activation](https://github.com/florinbrunner/python-test-anchoring/issues/47)
on November 6 after setup and invitations. The earlier stop-after-setup boundary is
superseded. His Codex lead owns this loop, intake, PR review and integration.

Reuse the existing native heartbeat in the lead chat every 15 minutes. During an
active pass, continue immediately after reconciliation when capacity permits; a
background pass waits for the next successful scheduled wakeup. The Mac and app
must be available. No instant GitHub webhook delivery or always-on service is claimed.
Do not create duplicate schedules, recursively launch coordinators or install daemons.

## Priorities and capacity

1. Honor current user steering; reconcile existing assignments, failed main checks,
   uncertain claims and unfinished integration before selecting new work.
2. Process actionable Owner Inbox input and finish submitted PR reviews. Follow the
   exact-head review, minor-patch ownership and two-round recovery rules. Lead-authored
   work needs a different reviewer session; agent review is not human validation.
3. Continue assigned workers and required PR fixes. Start with two implementation
   workers, initially T002 and T005, leaving the lead and one execution slot available
   for review. Prefer the existing human lanes and let teammates claim their opening
   tasks. Expand only when actual capacity, useful eligible work and review throughput
   justify it; four per human and twelve globally remain hard queue limits.
4. Replenish a worker only after its prior PR/task has a reconciled disposition.
   Pause new dispatch while actionable reviews need attention; six pending reviews
   remain the enforced backpressure ceiling. Already assigned work may submit.

Use one coordinator in this chat. Inspect live agent sessions and durable task state
before dispatch: resume an existing worker instead of starting a duplicate. Remote
claims use the ledger's compare-and-swap and epoch checks; local worktree/ref changes
use the existing shared housekeeping lock. Do not confuse these checks with the
ability to kill an expired worker or serialize arbitrary processes outside the tools.

## Continue from the actual task state

| Observation | Lead action before replenishing the worker |
| --- | --- |
| Submitted PR merged | Reconcile `complete` against the pinned head and main; sync Issue views; stop worktree processes and clean verified merged work |
| PR closed without merging | Decide reopen, split, replace or cancel; reconcile the ledger and retain useful work with an owner; closure alone is not success |
| Issue closed manually | Read the ledger and PR; Issue state grants no task completion or ownership |
| Changes requested | Continue the existing author session/epoch where valid; coordinate branch writes and honor the recovery limit |
| Live worker or active review | Resume or await it; do not launch a replacement merely because a heartbeat fired |
| Expired or superseded claim | Stop old side effects; reconcile before a new claim/epoch and isolated worktree |
| Empty queue, owner gate or capacity limit | Stop/back off quietly; never manufacture work, heartbeat idle leases or treat silence as approval |

Each new task gets a fresh session and operation IDs, an authoritative claim and an
owned worktree. Verify current authority after retries and before effects. Workers
renew every 15 minutes with actual progress, submit an exact PR head, and stop when
ownership is uncertain. Limit attempts to six hours; refresh degraded contexts using
the existing five-line task/commit/result/blocker/next-step handoff.

A scheduled pass is bounded. Finish or leave an owned next action for a review before
starting another; do not abandon a claim just to exit the heartbeat. Dispatch only
workers the current runtime can continue to supervise. If it cannot preserve a live
worker across turns, finish or release/reconcile that worker before yielding and
resume from the durable record on the next pass. No claim that background execution
continues without checking the actual application/runtime behavior.

## Boundaries and stopping

Implementation authority does not add paid API credit, subscriptions, model-license
acceptance, GPU launches or permission to alter shared infrastructure. Existing run
manifests and approvals still govern compute. Generated Python, including collection,
runs only inside verified isolation; no host fallback. Human dataset, defect and
assertion validation remains required. Do not submit coursework or send external
correspondence from this loop.

Keep the primary checkout clean, share its development environment, and run required
checks before integration. Clean only owned, safely disposable work; retain explicit
owners and disposition for unresolved branches/artifacts. Stay quiet on unchanged
polls and notify only meaningful completions, failures, decisions or required input.
When all deliverables are ready, stop claiming implementation work and retain only
useful intake/integration monitoring. A user pause stops new claims and requires safe
disposition of active work; it is not permission to discard changes.
