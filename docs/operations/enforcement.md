# What is enforced, and where

| Rule | Enforcement / limitation |
| --- | --- |
| Private repository | GitHub visibility setting, verified during setup |
| No direct/force main pushes; review and checks | GitHub PR/CI checks, lead acceptance of exact head, conversations resolved; admin enforcement; no extra human approval count |
| No force/deletion of ledger | GitHub coordination branch protection; normal appends permitted |
| Atomic claims / global and per-human budgets | Single-parent non-force ref update + core state machine; trusted collaborators can bypass client |
| Expiry, stale epoch, session identity | Server-time transition checks and latest epoch; does not kill stale processes |
| Dependency DAG, resources, gated work | Core transition checks; lead enables gated work after the relevant decision |
| Review backlog backpressure | Six pending reviews pause new claims; assigned work can always submit |
| Review reservation reassignment | Requires observed closed/unmerged PR; lead rechecks immediately before merge |
| PR current head, owner, task and paths | Trusted-base governance check, current-head equality before/after file inventory, pinned ledger |
| Lead review / bounded repair | Maintainer-only exact-head review; author-session self-review rejected; two fix rounds then recovery; one recovery per PR |
| Task/source/primary constants and obvious credentials | Hygiene CI with hashes, DAG, baseline constants and pattern scan; not comprehensive secret detection |
| No untrusted PR privileges | Hosted runner, read-only workflow permissions, no repository secrets, no persisted checkout credential |
| Scientific protocol and leakage | Research config starts evaluation-disabled; T002/T003/T005/T013 implement runtime gates; human freeze required |
| No hidden compute spend or unsafe execution | Launch approval task and future runner checks; no launcher/job is installed during setup |
| AI disclosure / academic authorship | PR template, attribution records and human signoff; text checker cannot establish understanding |
| No Hetzner interference | No changes during setup; separate future gateway-use decision and project namespaces |

CODEOWNERS currently names Florin as routing contact. Code-owner approval is advisory
until the other humans are enrolled; required lead acceptance still applies.
Requiring only Florin as code owner on his own authored PRs would deadlock onboarding.
Once all handles are known, assign critical paths to at least two suitable humans.

No claimed enforcement here should be read as proof of research validity. Setup CI
checks setup tooling. The research harness does not exist yet and its acceptance
criteria are the opening task queue. External policies and human approvals are
recorded decisions, not values an agent is allowed to invent.

Administrative metadata/queue repair uses the explicitly scoped ADMIN PR path,
restricted to maintainers in protected main and exact-head lead review. It does
not claim a lease or grant approval for research or infrastructure launches.

Session health is checked by the lead at normal review/queue passes, using observable
work and mistakes. There is no automatic compaction telemetry or monitoring daemon.
Human course obligations remain at data/protocol/deliverable validation, not every PR.

The [repository standards](repository-standards.md) add required quality/dependency
checks: pinned/hash-verified tools, Ruff, annotated production interfaces checked by
mypy, Markdown/YAML lint, standard secret scanning, ownership/CODEOWNERS parity and
local documentation links. Daily audits catch newly disclosed dependency advisories.
Six-hour remote maintenance reconciles changed Issue views and flags stale/unowned
work. Local housekeeping is run by the lead; GitHub cannot clean a disconnected Mac.
Storage warnings and registered retention rules guide disposition without deleting
unknown/dirty work or automatically moving it to a backup.
