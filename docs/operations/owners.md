# Owners and decisions

| Lane | Accountable human | Cross-review / responsibilities |
|---|---|---|
| Data and scientific validity | Aarnav Parikshat Sawant | Florin domains/defects; Christopher generation packaging |
| Inference and compute | Christopher Blanchard Linder Jr. | Florin protocol parity; Aarnav task mapping |
| Execution, metrics and statistics | Florin Dominik Brunner | Aarnav defect attribution; Christopher clean reproduction |
| Integration and delivery | Florin coordinates; all three own their artifacts | Christopher reproduction; Aarnav dataset/audit/video coordination |

These follow the proposal, with integration made explicit. Confirm actual human
availability when joining. The owners need not run resident agents. Ephemeral
workers handle narrow assignments; two-agent agreement never replaces two humans.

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
