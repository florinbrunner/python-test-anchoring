# Autonomous teammate kickoff

Use the teammate's own coding application, subscription and GitHub identity.
Aarnav uses `AarnavSawant`; Christopher uses `clinder2`. Florin's Codex lead owns
engineering review and integration. Setup and eligible work may proceed without
repeated human confirmation; authentication, MFA, license acceptance and actual
human scientific reviews cannot be fabricated or bypassed.

## Initialize once

1. Finish or reconcile this agent's previous assignments. Detect the environment
   and existing tools. Use macOS or Linux; Windows needs WSL2 with tools and the
   checkout inside its Linux filesystem because worktree locking uses `fcntl`.
   Install missing Git, GitHub CLI, Python 3.12 and make using trusted platform
   tooling, preferably user-scoped. Preserve other projects and environments.
   Request only the specific human step if elevation, a reboot or login is needed.
2. Verify the effective GitHub login before mutations. Accept the invitation to
   `florinbrunner/python-test-anchoring` using that identity, through the API if
   available or the authenticated GitHub UI. Never use Florin's or another person's
   token. Never print credentials, change permissions or disable protections.
3. Reuse a suitable checkout of this repository, or clone it into a dedicated
   directory. Preserve dirty/unrelated checkouts; do not reset or overwrite them.
   Read README.md, AGENTS.md, this procedure, worker-contract.md,
   review-and-integration.md, repository-standards.md and the assigned task's
   relevant research documents. Use clean current main for coordination commands.
4. Run `make bootstrap`, `make check`, `make audit` and
   `python3 -m coordination.cli status`. Confirm queue membership and GitHub write
   access. Share this checkout's `.venv` across its worktrees. Keep local project
   storage below 10 GB where practical; do not download model weights locally.
5. Add one concise agent-marked update to Issue #23 with GitHub login, OS, main
   commit, successful checks and any actual blocker. Do not expose machine secrets
   or claim a human review. This report must not delay an otherwise eligible claim.

## Start useful work

Aarnav prefers T001, then T010; Christopher prefers T003, then T009. These are
priorities, not reservations. Read each task's current contract, dependencies and
claimability. If unavailable, select other useful eligible work in the same lane;
cross-lane work follows the existing owner agreement. Do not take T023 just to
repeat setup already performed by the lead.

Start with one implementation worker. Use the queue CLI, a new session UUID and
persistent operation UUID, then verify the returned current lease before creating
an owned branch/worktree through the housekeeping helper. Renew every 15 minutes
with concrete progress. Honor the global/per-person caps and review backpressure.
If ownership expires or becomes uncertain, stop side effects and reconcile.

Implement the smallest complete task, with meaningful tests and required checks.
Open a PR with task/session/epoch, attribution and validation; submit its exact
head through the CLI. The lead heartbeat checks the review queue. A submitted task
is in review, not an implementation lease. Address consolidated feedback using
the review procedure; coordinate once before simultaneous branch work. Do not
merge or approve your own work, use ADMIN, or change your membership/maintainer
permissions. Start another eligible task in a new session only when prior assigned
work and handoff are complete. Keep updates in the existing Issue/PR.

Preserve all scientific gates, source artifacts and hidden evaluator separation.
Generated Python, including collection, runs only in verified isolation. A claim
does not authorize model downloads, license acceptance, GPU jobs, paid APIs,
subscriptions, shared infrastructure changes, coursework submission or contact
outside project Issues/PRs. Use agents for preparation; retain required real human
validation. Work toward November 19 readiness, with November 26 as recovery target
before December 3; the original milestone window does not reset at onboarding.

## Continue without creating a service

Continue bounded tasks in the active session. If the teammate's kickoff explicitly
opts in and the app supports native recurring work under its existing subscription,
configure at most one local idle-worker schedule for this principal/repository.
Use a 10-minute interval (jitter if supported), a local non-overlap lock, and a
bounded pass. Resume existing assignments/review fixes first; claim at most one new
task when idle. Never heartbeat an idle lease or restart a completed assignment.
Stay quiet without actionable changes; report genuine blockers or meaningful results.

If no compatible scheduler exists, do not build a daemon or a paid API workaround.
State that continued work needs the app/session running and leave a concise resume
instruction. Native scheduling is app-dependent; no prompt can guarantee execution
after its application or host stops. On an empty queue, backed-up reviews, rate
limits or exhausted subscription capacity, stop/back off cleanly rather than spin.
After 15 minutes without a required owner answer, record it in the Owner Inbox,
release affected live work and continue independent eligible work. Silence is not
approval. Refresh degraded contexts using the task link, commit, last verified
result, blocker and next step; no elaborate handoff documents are needed.
