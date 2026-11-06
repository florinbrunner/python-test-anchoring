# Owners and decisions

| Lane | Accountable human | Cross-review / responsibilities |
|---|---|---|
| Data and scientific validity | Aarnav Parikshat Sawant | Florin domains/defects; Christopher generation packaging |
| Inference and compute | Christopher Blanchard Linder Jr. | Florin protocol parity; Aarnav task mapping |
| Execution, metrics and statistics | Florin Dominik Brunner | Aarnav defect attribution; Christopher clean reproduction |
| Project lead / integration | Florin; his Codex lead reviews, patches small fixes and merges | Fresh reviewer sessions; Christopher reproduction; Aarnav dataset/audit/video coordination |

Florin is project lead. His Codex owns engineering review and integration; routine
PRs do not wait for a separate human approval. These lanes follow the proposal. Confirm actual human
availability when joining. The owners need not run resident agents. Ephemeral
workers handle narrow assignments; agent review never substitutes for the two humans required for dataset/defect validation.

Resolved in this setup: private `florinbrunner/python-test-anchoring`; all feedback
prioritized including multiple buggy context; starting from scratch; milestone
extended with about 32 hours remaining; PACE access exists and was checked; Qwen
removed by user instruction, Llama3.1-8B primary and Mistral7B-v0.3 replication.

Open owner items are mirrored as `owner-inbox` Issues:

| ID | Decision / choices | Recommendation / safe waiting behavior |
|---|---|---|
| [O001](https://github.com/florinbrunner/python-test-anchoring/issues/24) | Exact extended milestone timestamp and Canvas uploader | Verify Canvas; start32h relative plan immediately; Florin coordinates |
| [O002](https://github.com/florinbrunner/python-test-anchoring/issues/25) | Teammate GitHub handles, availability, subscriptions/tools | Verify handles and invite after setup; no guessed accounts |
| [O003](https://github.com/florinbrunner/python-test-anchoring/issues/26) | Development pilot GPU-hour cap and designated operator | Approve a measured small pilot first; no jobs launched by setup |
| [O004](https://github.com/florinbrunner/python-test-anchoring/issues/27) | Private artifact storage, retention and grader access | PACE project scratch + reviewed private durable copy; manifest/hash in Git; confirm quota/retention |
| [O005](https://github.com/florinbrunner/python-test-anchoring/issues/28) | Two-human curation/review windows and final video availability | Schedule explicit daily reviews; preserve report/video buffer |
| [O006](https://github.com/florinbrunner/python-test-anchoring/issues/29) | Reuse existing confined OpenConnect PACE route vs independent Mac gateway | Prefer existing route if its owner approves shared use; no restart/firewall/service changes |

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
