# Contributing

Read AGENTS.md and docs/operations/onboarding.md. Claim a bounded task, work in an
isolated branch/worktree, keep within allowed paths, run `make check`, and submit an
exact-head PR with evidence and AI/third-party attribution. No direct main pushes.
Florin's Codex lead reviews and integrates, then reconciles the ledger. Small scoped
fixes may be patched by the lead; major work returns to the author. After two fix
rounds, use the recovery rule in docs/operations/review-and-integration.md. Scientific changes require the dated protocol amendment path.

Prefer small cohesive changes. Use typed Python interfaces for new research modules,
explicit inputs/results, deterministic fixtures, and structured error categories.
Separate runtime environments for inference and isolated execution; pin dependencies
and record hardware rather than installing into a shared environment. Never commit
bulk raw data, model weights, generated suites/results, credentials or personal state.
