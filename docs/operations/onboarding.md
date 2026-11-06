# Invitation and first work

Setup stops before invitations. Florin owns the private repository. Florin supplied
Aarnav's handle `AarnavSawant` and Christopher's handle `clinder2` in O002.
Use those accounts for the later invitations with write access; availability is
unknown and does not block independent agent work. Do not grant admin or share tokens. No public release or course-material
redistribution is implied.

Before agent claims, Florin enables T023, claims it, and opens an enrollment PR
adding both verified handles to `config/coordination.json` and updating CODEOWNERS.
An invited teammate can review this PR without already being an enrolled worker.
The lead uses a fresh reviewer session for the enrollment PR and merges on required CI.
After merge, reconcile T023. Teammates then authenticate their own `gh` locally,
clone, run `make check`, read AGENTS.md and test `status`. Fine-grained access needs
this repository's contents and pull requests read/write, Issues read/write, and
Actions read/write if rerunning failed jobs; no organization/admin permissions.
Use each person's existing Codex/Claude subscription, with no assumed API credits.

Suggested opening work, after existing assignments are finished:

| Human | First two bounded workers | Human responsibility |
| --- | --- | --- |
| Aarnav | T001 data contract; T010 assertion rubric | Specification/defect validation |
| Christopher | T003 inference adapter; T009 all-feedback design | Model/runtime/Slurm |
| Florin | T002 execution; T005 scoring/analysis | Safety/metrics and integration |

T007 milestone outline starts immediately in another available session or human
work slot. Cross-lane help is allowed with the accountable lane owner's agreement;
`human_owner` names accountability, not exclusive claim authorization. Confirm
teammates' existing assignments before taking their intended task. `status` includes
owner/dependencies/scope/acceptance. Start with two or fewer workers per person and
expand toward four only if reviews and resources keep up.

No infrastructure bootstrap is required on Hetzner. PACE access was checked read-only
at setup; first actual run still verifies cache, GPU, new project environment and
safe execution. Keep external projects' services, databases, environments, caches
and job IDs unchanged. Read the infrastructure/preflight documents before using PACE.

A first worker produces a small meaningful PR. The lead Codex reviewer
checks task acceptance, tests, attribution and exact head, then integrates when CI passes.
After merge, verify completion unlocks the next task. Test crash/reclaim on a narrow
administrative task before leaving a member-controlled polling loop unattended.

Use `make bootstrap` once, then `make check` and `make audit`. Share the primary
checkout's `.venv` across local worktrees; follow the ownership and cleanup rules in
[repository standards](repository-standards.md). No research dependencies are installed
on this Mac by the development bootstrap.
