# What is enforced, and where

| Rule | Enforcement / limitation |
|---|---|
|Private repository|GitHub visibility setting, verified during setup|
|No direct/force main pushes; review and checks|GitHub main branch protection;1approval, stale approvals dismissed, latest push independently approved, conversations resolved; admin enforcement|
|No force/deletion of ledger|GitHub coordination branch protection; normal appends permitted|
|Atomic claims / global and per-human budgets|Single-parent non-force ref update + core state machine; trusted collaborators can bypass client|
|Expiry, stale epoch, session identity|Server-time transition checks and latest epoch; does not kill stale processes|
|Dependency DAG, resources, gated work|Core transition checks; humans enable gated task after decision|
|Six review items maximum|Claim and first-submission checks; head refresh exempt|
|Review reservation reassignment|Requires observed closed/unmerged PR; human rechecks immediately before merge|
|PR current head, owner, task and paths|Trusted-base governance check, current-head equality before/after file inventory, pinned ledger|
|Independent human review|GitHub approval from another account plus team policy; agents cannot attest human understanding|
|Task/source/primary constants and obvious credentials|Hygiene CI with hashes, DAG, baseline constants and pattern scan; not comprehensive secret detection|
|No untrusted PR privileges|Hosted runner, read-only workflow permissions, no repository secrets, no persisted checkout credential|
|Scientific protocol and leakage|Research config starts evaluation-disabled; T002/T003/T005/T013 implement runtime gates; human freeze required|
|No hidden compute spend or unsafe execution|Launch approval task and future runner checks; no launcher/job is installed during setup|
|AI disclosure / academic authorship|PR template, attribution records and human signoff; text checker cannot establish understanding|
|No Hetzner interference|No changes during setup; separate future gateway-use decision and project namespaces|

CODEOWNERS currently names Florin as routing contact. Code-owner approval is advisory
until the other humans are enrolled; required independent approval still applies.
Requiring only Florin as code owner on his own authored PRs would deadlock onboarding.
Once all handles are known, assign critical paths to at least two suitable humans.

No claimed enforcement here should be read as proof of research validity. Setup CI
checks setup tooling. The research harness does not exist yet and its acceptance
criteria are the opening task queue. External policies and human approvals are
recorded decisions, not values an agent is allowed to invent.

Administrative metadata/queue repair uses the explicitly scoped ADMIN PR path,
restricted to maintainers in protected main and independent GitHub review. It does
not claim a lease or grant approval for research or infrastructure launches.
