# Setup verification — November 6, 2026

- 12 GPT-6.1 Sol simulation roles; no subagent implementation or experiments.
- 43 local tests passed, plus source-hash/DAG/budget/credential-pattern checks.
- Two live claimants raced from the same ledger head: exactly one won.
- Injected lost response after a successful remote renewal reconciled the original operation without another write.
- A real PR was registered to its exact head; tests, hygiene and governance passed in GitHub Actions run 42296132445.
- Governance initially rejected the unregistered PR, then passed after registration and a failed-job rerun, exercising the documented normal recovery path.
- Attempted reassignment while the review PR was open was rejected.
- [Smoke PR 30](https://github.com/florinbrunner/python-test-anchoring/pull/30) was closed without merging; T008 was returned to ready. No research work is marked done.
- The final raw-JSON ledger reader and current governance script also passed against the live repository, avoiding GitHub's inline-content size limit.
- PACE preflight was metadata-only; model cache revisions and GPU inventory were observed. No jobs, downloads, model loads, untrusted tests or environment changes.
- No Hetzner changes, team invitations, background loops or paid inference.

Historical bootstrap policy (superseded by PRs #32–33; current policy is in
[enforcement](../docs/operations/enforcement.md)) required tests/hygiene/governance from GitHub Actions,
strict up-to-date status, one independent approving review, dismissal of stale
approvals, approval of the latest push, resolved conversations, and admin enforcement.
Main and coordination disallow force pushes and deletion. Coordination requires linear
history but allows normal ledger appends. The final setup audit reads settings back.

This evidence validates setup tooling only. Research harness implementation, actual
model loading/throughput, dataset validation, safe scoring and final reproduction
remain the task queue. Original PDFs/RTF are unchanged. No empirical result is claimed.
