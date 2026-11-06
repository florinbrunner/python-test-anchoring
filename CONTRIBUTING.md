# Contributing

Read [AGENTS.md](AGENTS.md), [onboarding](docs/operations/onboarding.md) and the
[repository standards](docs/operations/repository-standards.md). Claim one bounded
task and use an isolated owned branch/worktree. Keep within the task's allowed paths.

Run `make bootstrap` once, then `make check` and `make audit`. Use `make format` to
apply the configured style and inspect its changes. Record meaningful validation,
AI/third-party attribution and remaining blockers in the PR. Update documentation
and ownership with behavior changes; do not create a parallel handoff document.

Use `type: concise outcome` commits and PR titles. The lead Codex handles review,
small fixes and integration under the [bounded review loop](docs/operations/review-and-integration.md).
Scientific changes use the dated amendment path. After merge, reconcile the ledger,
synchronize Issue views and run housekeeping. Do not archive litter as a substitute
for deciding its owner, purpose, consumer and retention.
