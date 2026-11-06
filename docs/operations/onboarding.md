# Invitation and first work

Florin owns the private repository. Write invitations were sent to Aarnav's account
`AarnavSawant` and Christopher's account `clinder2` on November 6. Both accounts are
pre-registered as queue members; Florin remains the only maintainer/integrator.
Pre-registration does not grant GitHub access or claim invitation acceptance.
Availability is unknown and does not block independent agent work. No public release
or course-material redistribution is implied.

Use the [autonomous kickoff procedure](kickoff.md). After accepting their invitation
and authenticating their own account, a teammate can claim eligible work immediately.
T023 stays open for actual acceptance, first-login checks and reviewed path-ownership
transfers; it is not a dependency of the research tasks. Florin remains the clear
file custodian until accepted collaborators are assigned paths. Do not put pending
invitees in CODEOWNERS before GitHub recognizes their write access.

The lead uses the authorized ADMIN enrollment path to pre-register verified invitees
without an acceptance deadlock. Later T023 work uses the ordinary claimed branch and
PR path. Agent-reported initialization is evidence, not a human scientific signoff.
Each teammate uses their own `gh` authentication, existing coding-app subscription
and local development environment. No shared tokens or assumed paid API credits.
The queue requires this repository's contents, pull requests and Issues read/write;
Actions access is needed to rerun failed jobs. No organization/admin access is needed.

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
