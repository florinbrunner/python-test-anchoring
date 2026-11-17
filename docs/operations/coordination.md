# Coordination and recovery

Use GitHub Issues for discovery, discussion, milestones and the owner inbox. A
small JSON ledger on the separate `coordination` branch owns claims and task state.
An Issue assignee or `state:*` label is a view, never a lock. This avoids races when
agents from three accounts poll at different times, without an always-on server.

Each mutation reads head H, validates the entire transition against current state
and protected-main policy, creates a commit with **only H as parent**, and updates
the ref with `force:false`. Competing children of H cannot both fast-forward.
On a rejected/uncertain update, reread and recompute with the same operation ID;
never merge/rebase a stale JSON decision. GitHub's [ref API](https://docs.github.com/en/rest/git/refs#update-a-reference)
provides the non-force update. Operations and events preserve receipts and intent;
volatile PR observations are excluded from retry fingerprints.

States are ready, leased, review, done and cancelled. A ready task is claimable only
when its gate is cleared, dependencies are done, resources unreserved and budgets
available. Expired leases can be reclaimed with a higher epoch. A gate is an owner
decision, not elapsed time. Review has no automatic expiry: close an unmerged PR
before reopening/cancelling its task. The client verifies this closure. Escalate
reviews waiting over 24 hours; do not quietly reassign them.

Every lease belongs to authenticated GitHub principal + session UUID + epoch. Client
commands reject old epochs, wrong principals, expired leases and cycles. Queue time
comes from GitHub's Date header; local clocks over two minutes out fail closed.
Publication uses a bounded freshness window and a 30-second lease margin, then
rereads authority. GitHub offers no atomic wall-clock-and-ref transaction: a delayed
network operation can cross a time boundary. Epoch CAS and fresh acceptance checks,
not an assumption that expiry kills a worker, provide the practical guarantee.

A task completes only after a maintainer verifies its submitted PR merged into main
at the pinned head. Close/reopen/cancel cannot silently overwrite completed scope.
Lead Codex integration is serialized: check task epoch, submission/head, current checks,
exact-head lead acceptance and main freshness in one sitting; merge by exact head; then
run `complete --pr N --op UUID`. If completion crashes after merge, repeat the same
operation; dependencies remain blocked until reconciliation. Never auto-merge a PR
whose ledger reservation was released. CI cannot atomically lock the ledger through
GitHub merge, so this final lead check is essential.

PR CI validates task/session/epoch/author, pinned head, same-repository main target,
and allowed paths (including both sides of renames), plus exact-head lead acceptance. Governance runs trusted base
code, reads metadata only, and rejects stale workflow heads or changes to this task/review or file
inventory. Unrelated heartbeats do not invalidate a review. Opening a PR before registration can make governance red: submit the
head; the lead then records acceptance and reruns the failed **current-head** job. Never push a dummy code change
to clear it. Tests run PR code on hosted ephemeral runners with no persisted git
credentials, no external secrets and a read-only token; no self-hosted runners.

Repository writers are trusted teammates: someone who bypasses the CLI can fabricate
ledger state, and a workflow edit is not magically safe. Protected main, required
lead review, no force/deletion, scope checks and a small maintainer set limit mistakes.
This system is not a hostile multi-tenant authorization service. Do not describe it
as cryptographically proving agent identity or preventing a stale local process.

Issue status synchronization runs after integration and every six hours in the
default-branch maintenance workflow; it is also available on demand:
`python3 scripts/sync_issues.py`. Failure to update an Issue never rolls back a claim.
The script repairs managed state labels and open/closed state from the ledger. Keep
non-state labels. No notification comments are emitted on every heartbeat.

To add/change task scope: propose it in an Issue, review the catalog change on main,
then reconcile the ledger using the maintainer `sync-catalog` command. New tasks and
unstarted ready tasks may update; active/review/completed records must stay unchanged.
A ready task with prior attempts and no reservation may receive whitespace-only
corrections to its title or acceptance text, preserving item count/order and every
non-whitespace character. This cannot alter scope, gates, epochs or prior receipts.
Do not reuse IDs or delete ledger history. Preserve Git ref history and source hashes.
No automatic snapshot copies are required. Any intentional recovery copy follows the
owner/purpose/consumer/expiry/supersession rules in [repository standards](repository-standards.md).
A recovery restores a reviewed descendant, never force-pushes or resets ongoing work.

## Administrative maintenance

Queue/policy maintenance must remain possible even when every research task is done.
The authorized Codex lead or an enrolled maintainer may use `Task: ADMIN`, `Decision: #N`, `Session: IMPLEMENTER_UUID`, and `AI-Tools:`
in a PR body for the narrow `administrative_paths` allowlist. This path has no lease;
it still requires the same CI and exact-head lead review. Link the concrete owner
decision Issue. It cannot change research modules, generated results or research.json.
Ephemeral workers never self-authorize this route. Normal research work always uses
a leased task. This prevents circular enrollment/catalog-update dependencies.

The ledger reader resolves the immutable parent commit's ordinary `ledger.json`
Git blob and verifies its size and identity. This avoids the Contents API's
inline-base64 1 MB limit. If the ledger approaches 5 MB, schedule an explicit,
reviewed event checkpoint before further growth makes reads unreliable:

```sh
python3 -m coordination.cli checkpoint-events --op CHECKPOINT_UUID \
  --note 'Reviewed maintenance decision #N: checkpoint accumulated event history'
```

Only an enrolled maintainer can run this command. On every CAS attempt, the client
binds the checkpoint to the actual immutable parent it just read. It appends an
`event_checkpoints` record with that parent, `ledger.json` path, event count,
earliest/latest event times and SHA256 of the event list serialized as UTF-8 JSON
with sorted keys, ASCII escaping and compact separators (`(',', ':')`). The new
active event list starts with the checkpoint operation's normal event. Earlier
checkpoint records remain unchanged.

The single-parent, non-force Git history retains the exact original ledger and
event bytes. Read a segment with `git show PINNED_PARENT:ledger.json` after fetching
the coordination history, using the `parent` recorded in its checkpoint. Each
checkpoint covers only the active segment at that parent; follow earlier metadata
to inspect earlier segments. Preserve this ancestry and its reachable objects;
do not force-update, delete or prune the coordination history.

All existing operation fingerprints/results and all other ledger state stay in
the current ledger. Old claims, intake, reviews and catalog operations therefore
replay without fetching historical events. Retry an uncertain checkpoint with the
same `--op` and note: its recorded success replays without checkpointing again.
The existing server-time, publication-window and CAS guards still apply. Older
clients preserve the metadata when performing ordinary transitions. No automatic
checkpoint, receipt pruning, history deletion or separate archive copy occurs.

See [lead review and recovery](review-and-integration.md) for the two-round cap,
minor-fix ownership, exact-head review command and session-health checks. Six pending
reviews stop new claims, not already assigned submissions.
