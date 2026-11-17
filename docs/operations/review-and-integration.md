# Lead review and integration

Florin is project lead. His Codex lead owns engineering review, small corrective
patches, merging and queue reconciliation. A fresh review agent may do the inspection;
the lead remains accountable. Workers implement; they do not merge their own work.
Human scientific responsibilities remain at the relevant dataset/protocol/deliverable
checks, rather than becoming a separate approval ceremony on every engineering PR.
The [prospective material-review timing](../research/protocol.md#prospective-human-review-timing)
permits final verdicts after generation only with the approved pre-output freeze,
technical evidence and batch outcome quarantine; engineering acceptance supplies
none of the required actual human verdicts.

## One short review loop

1. Read the task, diff and relevant tests. Check correctness, scope, reproducibility
   and safety. Consolidate blocking findings in one review. Style preferences and
   unrelated improvements are not blockers; fix a trivial nit or leave it alone.
2. If a correction is local, within scope and roughly 30 minutes or less, the lead
   may patch the existing branch. Announce ownership once so author and lead do not
   push concurrently. Preserve PR authorship; test the change and review the final
   head. Architectural, scientific, interface or substantial changes go to the author.
3. Record the verdict on the exact reviewed SHA. A different session must review
   lead-authored work; the same human GitHub identity is permitted. Never describe
   an agent review as a human's approval.
4. Once required CI passes, recheck this task's current reservation and accepted
   head, then squash-merge with `--match-head-commit SHA`. Reconcile `complete` and
   close the task Issue. Merge one PR at a time. No additional approval round.

```sh
python3 -m coordination.cli review --pr NUMBER --head REVIEWED_SHA \
  --session REVIEWER_UUID --verdict accept --op OP_UUID \
  --note 'Checked the scoped diff and named regression tests; no blocking findings'
# If governance ran before acceptance, rerun its failed job on the current head.
gh pr merge NUMBER --squash --match-head-commit REVIEWED_SHA
python3 -m coordination.cli complete TASK --pr NUMBER --op COMPLETE_UUID
```

The maintainer-only review command also updates a task's pinned head after lead
fixes, preserving the original author/session. Governance requires an accepted
lead review for the current SHA. A push invalidates that acceptance. Required CI,
PR-only main changes, no force/deletion and resolved conversations remain. Native
GitHub approval count is zero: a second account is not required merely because the
implementation and reviewer agents both belong to Florin. Use the ledger verdict
for accept/changes; avoid a GitHub `REQUEST_CHANGES` that can become an orphaned gate.

## Two fix rounds, then rethink

Use `--verdict changes` for substantive author work. A round is one consolidated
set of blockers followed by an author's response. Two such rounds are allowed.
If blockers remain after the second response, the next changes verdict becomes
`recovery`; no third automatic patch loop. Repeating a review on the same SHA or
retrying the same operation does not consume a round. The second response may be
accepted normally.

Recovery is a 20–30-minute fresh-context diagnosis, not a meeting: reproduce the
failure, revisit the task contract, and choose a smaller patch, a different approach,
a task split or a replacement worker. Put the decision in the existing PR/Issue.
Use `--verdict resume --note 'Diagnosis and new approach...'` only after that step.
One recovery is allowed per PR. If it stalls again, close it unmerged and split or
replace it, retaining useful commits. Reassignment still closes the old PR first.
Do not lower correctness standards, discard tests or cut promised research silently.

## Session health without a monitoring platform

The lead checks session health at each normal queue/review pass: repeating a rejected
approach, forgetting a settled constraint, redoing completed work, expanding scope,
or about 45 minutes of activity without new code/evidence despite no external blocker.
One serious scope error or repeated symptoms means stop that worker and restart from
a fresh context. A long session or compaction notice is a cue to check, not proof of
degradation. Use actual compaction telemetry only if the runner exposes it; never
invent a count or claim an automatic monitor is running.

Prefer a fresh review context per PR and fresh workers for bounded tasks. Stable
lanes do not need immortal sessions. A restart needs only the task link, current
commit, last verified result, blocker and next step—five lines in the existing Issue
are enough. Do not write daily agent reports, broadcast heartbeats, create parallel
planning documents or restart healthy work on a timer.

New claims pause when six items await review; already assigned work may always be
submitted. Drain reviews before launching more workers. The 12-global/4-person
limits are capacity ceilings, not a staffing target. Quiet polling and meaningful
blocker/decision updates are sufficient.
