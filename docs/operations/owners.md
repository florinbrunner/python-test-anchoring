# Owners and decisions

| Lane | Accountable human | Cross-review / responsibilities |
| --- | --- | --- |
| Data and scientific validity | Aarnav Parikshat Sawant | Florin domains/defects; Christopher generation packaging |
| Inference and compute | Christopher Blanchard Linder Jr. | Florin protocol parity; Aarnav task mapping |
| Execution, metrics and statistics | Florin Dominik Brunner | Aarnav defect attribution; Christopher clean reproduction |
| Project lead / integration | Florin; his Codex lead reviews, patches small fixes and merges | Fresh reviewer sessions; Christopher reproduction; Aarnav dataset/audit/video coordination |

Florin is project lead. His Codex owns engineering review and integration; routine
PRs do not wait for a separate human approval. These lanes follow the proposal. Human availability is currently unknown and does not block independent agent work.
The owners need not run resident agents. Ephemeral
workers handle narrow assignments; agent review never substitutes for the two humans required for dataset/defect validation.

Florin [authorized implementation after setup](https://github.com/florinbrunner/python-test-anchoring/issues/47)
on November 6. His [lead loop](lead-loop.md) starts with two implementation workers;
review/integration has priority and existing compute/scientific gates remain.

## Verified enrollment and path custody

Both teammates have accepted repository write access and posted initialization
reports using their own GitHub identities: [Aarnav](https://github.com/florinbrunner/python-test-anchoring/issues/23#issuecomment-6702426623)
and [Christopher](https://github.com/florinbrunner/python-test-anchoring/issues/23#issuecomment-6710607481).
The [November 7 enrollment record](../../records/onboarding/2026-11-07-enrollment.json)
records the observed permissions, first-login evidence and protected-branch checks.
Both principals were already queue members; Florin remains the sole maintainer.

The [ownership registry](../../config/ownership.json) and generated
[CODEOWNERS](../../.github/CODEOWNERS) assign data contracts, curation and audit paths
to Aarnav, and inference, prompts, compute and run-evidence paths to Christopher.
The task catalog supplies the lane basis for each specific rule. Florin retains
shared governance, execution, metrics and integration paths, including mixed
attribution, secondary-panel, pilot, reproduction and submission records. Task
scope may cross those paths under the existing owner agreement; registry custody
does not transfer a live lease or the retained T030 review handoff.

These are operational enrollment and engineering review assignments. They do not
approve scientific data, alter research freezes, grant compute authority or record
human authorship review. Required human validation remains independent. Christopher
reported no native recurring schedule control in his app; enrollment creates no
schedule and makes no claim that his agent continues after the session stops.

## Owner decisions

Resolved in this setup: private `florinbrunner/python-test-anchoring`; all feedback
prioritized including multiple buggy context; starting from scratch; milestone
extended with about 32 hours remaining; PACE access exists and was checked; Qwen
removed by user instruction, Llama 3.1-8B primary and Mistral 7B-v0.3 replication.

Owner decisions and remaining checkpoints are mirrored as `owner-inbox` Issues.
Clear owner answers are accepted without asking for receipts or repeating the question.
The November 6–10 replies resolve or narrow the following items:

| ID | Recorded decision / remaining work | Next action / owner |
| --- | --- | --- |
| [O001](https://github.com/florinbrunner/python-test-anchoring/issues/24#issuecomment-6696660350) | Accept Florin's one-week extension and approximately 32-hour window as stated | No deadline-verification request; T007/T022 coordinate a single submitter |
| [O002](https://github.com/florinbrunner/python-test-anchoring/issues/25#issuecomment-6696847257) | Aarnav: `AarnavSawant`; Christopher: `clinder2`; availability unknown | Both handles are enrolled with verified first-login evidence; agent work need not wait for schedules |
| [O003](https://github.com/florinbrunner/python-test-anchoring/issues/26#issuecomment-6696926353) | Small measured development pilot authorized | Lead sets first-pilot cap at one GPU-hour, one GPU; Florin's Codex operates after T002/T004 and a run manifest; no launch in setup |
| [O004](https://github.com/florinbrunner/python-test-anchoring/issues/27) | Google Drive selected for durable artifacts; walkthrough supplied | Confirm Drive account/access and team sharing identities; register ownership, hashes and retention before upload |
| [O005](https://github.com/florinbrunner/python-test-anchoring/issues/28#issuecomment-6697071380) | Agents prepare and provisionally review when humans are unavailable; video comes after other deliverables are finished | Track genuinely required human checks here; lead rechecks them all before submission |
| [O006](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6697942631) | Florin confirmed gateway ownership and approved course reuse of the existing confined OpenConnect route on November 6 | T004 / Christopher's lane verifies the route before use, with separate SSH sessions and course directories; no restart/firewall/service changes |
| [CI budget](https://github.com/florinbrunner/python-test-anchoring/issues/40#issuecomment-6778554527) | November 10: retain the initial $25 budget, with a conditional $50 total ceiling if Actions becomes a bottleneck; begin private-runner planning around $35 total project spend. The December 3, 2026 scope includes prior charges and Actions compute/artifact/cache storage | Lead checks actuals and forecast, records the need before using the extension, and plans private runners at the trigger; stop paid hosted jobs before the applicable ceiling is exhausted and preserve existing capacity/isolation requirements. Florin controls the account-wide limit |

Agent reviews may advance preparation, but are not the proposal's two-human dataset/defect
validation. Preserve required validation before affected runs; changing that timing
requires a dated protocol amendment. Before submission, explicitly revisit every
remaining human checkpoint. No daily availability ceremony is required.

Ask concise MCQs with recommendation, consequence and needed-by time. After 15
minutes without an answer, persist the item here/Issue and continue independent
work. Approval-dependent tasks remain gated. Silence is not approval. No automatic
emails, collaborator invitations or Canvas submissions occur in this setup.

User update November 6: two author-fix rounds then fresh-context recovery; small
fixes handled by the lead, major changes returned. Monitor actual degradation at
normal review passes. Complete all artifacts by November 19, latest recovery target
November 26. Keep one task/PR record rather than duplicating process logs.

Reply directly to an Owner Inbox Issue in ordinary prose. The lead
[intake monitor](issue-intake.md) checks new and edited comments, including closed
Issues, every 15 minutes while the local Codex scheduler is available. Intake
receipts live in the remote ledger; no acknowledgement comment is required.
