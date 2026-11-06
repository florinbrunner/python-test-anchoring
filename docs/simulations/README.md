# Setup simulation register

Twelve GPT-6.1 Sol subagents performed read-only role play during setup on November 6.
They did not implement code, run research, modify servers or mutate GitHub. Findings
below distinguish predicted failures from root-run tests. Root implemented preemptions
and verified setup tooling separately; no simulation is an empirical research result.

| Simulation lane | Failure discovered | Preemption / verification |
| --- | --- | --- |
| 1 Scientific implementation | Ambiguous domains, task selection bias, control confounds, invalid anchoring claims | Two-human curation, pre-output selection, both controls, assertion rubric; T001/T009/T010/T012 |
| 2 Distributed coordination | Double claims, orphaned replies, stale epochs, stale green CI, writer privilege | Single-parent non-force CAS, op IDs, fencing, review reservation, fresh human merge check; unit/live smoke tests |
| 3 Security and compute | Collection-time execution, plugin injection, fake zero exit, child survival, unsafe Apptainer assumptions | Isolation acceptance matrix T002; no generated code in setup/CI; verified outer runner required |
| 4 Organization/delivery | Agents overwhelm human reviewers, 240 review passes, weak submission ownership | Four accountable lanes, 12/4 worker caps, 6 review cap, review windows, one uploader |
| 5 Inference/preemption | 2,520 excludes dev, resume changes batch, duplicate samples and leakage | Inclusive budget, immutable request IDs/attempts, fixed shard replay, generation allowlist; T003/T013 |
| 6 New worker onboarding | Shared checkouts, stale receipt reuse, hidden API fallback, idle heartbeat | Session UUIDs, isolated worktrees, crash table, bounded opt-in polling, zero paid API authorization |
| 7 Actual queue code | Mutable observation breaks idempotency; receipt aliasing; stale server time | Stable intent fingerprint, deep-copied receipts, publish freshness margin and post-read; regression tests |
| 8 32-hour milestone | Unsafe or fabricated results when infrastructure late | Evidence ladder and independent T007; hour 6/20/26 decisions; no requirement to finish 100 tasks first |
| 9 All-feedback factorial | Variant pseudoreplication, majority/oracle cues, overflow, uncontrolled length | 12-task one/two x relevant/unrelated/neutral panel; task clustering, neutral labels, token gates; 180 extra calls |
| 10 Actual CI/governance | Old run validates new head, review cap bypass, cancel leaves mergeable stale PR | Event/current-head equality before/after reads; submit cap; close-unmerged requirement; explicit governance rerun |
| 11 Final onboarding | Enrollment deadlock, owner invisible, preflight no-go blocks milestone | T023 reviewer-before-enrollment sequence; status shows owner/scope; T004 no-go valid and T007 independent |
| 12 Model conflict | Silent model substitution or pilot masquerading as primary | User-approved dated Llama/Mistral amendment, original source preserved, evaluation remains disabled |

Residual risks: privileged collaborators can bypass a cooperative ledger; GitHub has
no atomic ledger+merge transaction; lease expiry does not kill local workers; model
runtime/sandbox/throughput remain unverified; two-human domain review may dominate
schedule. These have explicit owner/implementation gates, not claims of elimination.
