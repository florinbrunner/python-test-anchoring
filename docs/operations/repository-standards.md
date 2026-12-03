# Repository standards and upkeep

Florin's Codex lead owns repository health. Treat a clean, reproducible main branch
as a deliverable. Fix a failing main check before taking new implementation work.
A passing check is evidence for its specific contract, not proof of correctness.

## One development toolchain

Use Python 3.12 for development and CI. Coordination supports Python 3.11 or newer.
Run `make bootstrap` once in the primary checkout; it installs the fully pinned,
hash-checked `requirements/dev.txt` into `.venv`. Worktrees may share that environment
by setting `PYTHON=/absolute/path/to/primary/.venv/bin/python`; commands still operate
on their own checkout. Do not copy an environment into every worktree.

- `make check`: Ruff lint/format, mypy, Markdown/YAML lint, secret scan, ownership,
  documentation links, source/protocol contracts and regression tests.
- `make format`: apply the configured Python/Markdown formatters; inspect the diff.
- `make audit`: audit every registered dependency lock against current advisories.
- `make housekeeping`: inventory branches, worktrees, unknown files and disk use.

Local lint, formatting and secret scans include non-ignored new files before staging,
as well as existing tracked files. Deleted files are omitted; symlinks are refused
instead of reading or formatting their targets. Ignored caches stay outside the scan.

Production functions require type annotations. Tests have their bodies type-checked
without requiring annotations on every fixture. Dynamic GitHub JSON boundaries use
explicit `Any` plus runtime transition checks; this is not full schema typing.
Ruff owns Python formatting/imports. Do not negotiate formatting in PR comments.
Do not silence tools globally to make a PR green; narrow justified exceptions need
review. No test coverage percentage or ceremonial test for a prose-only change. Secret scans
never verify candidates over the network. Only exact public model revision hashes,
recomputed source digests and independently verified public dataset checksums bound
to their exact provenance field are exempted; unknown entropy findings still fail.
The Mbpp/4 candidate's review `material_sha256` fields also permit independently
recomputed canonical material hashes at their exact structured review lines. This
narrow check requires the existing two-space JSON formatting, rejects duplicate keys
and extra hash occurrences, and does not verify human authorship or grant approval.

## Dependency and CI policy

`config/dependencies.json` registers every environment input and lock. Pin direct
inputs exactly; compile transitive hashes using the environment's Python version:

```sh
uv pip compile requirements/dev.in --python-version 3.12 --generate-hashes \
  --output-file requirements/dev.txt --no-cache
make bootstrap
make check
make audit
```

Keep inference and sandbox dependencies in separate registered locks. Audit those
locks without installing models or GPU packages on this Mac. Extend the audit CI
matrix before adding a different Python version; auditing with the wrong interpreter
fails because environment markers could otherwise hide dependencies. Record package source,
license and runtime/model revisions in the relevant task. Do not auto-upgrade or
run `pip-audit --fix`. Failed resolution, network access or audit collection is a
failed check, not a clean result. This setup has no vulnerability suppression list;
a necessary exception requires a reviewed, vulnerability-specific owner/rationale/
expiry change. Keep runtime changes out of maintenance-only scope.

CI checks every PR, main push, manual run and daily scheduled run. Governance reads
trusted base code; PR code has no write token or external secrets. Actions are pinned
to commit SHAs; installations verify package hashes. Required checks are tests,
hygiene, quality, dependencies and governance. Dependency alerts are enabled where
GitHub supports them. The lead adopts dependency fixes into an owned PR; bots do not
receive maintainer status or bypass review. Update Action pins deliberately and verify
upstream releases. CI logs use bounded retention; do not upload bulk run artifacts.
The four immutable ZIPs under `records/reproduction/saved-evidence` are a narrow,
user-requested exception for private course reproducibility. Repository checks
verify their exact replay-script SHA-256 pins; the default 5 MB limit still
applies to every other file. Do not replace these archives or add new bulk
artifacts under this exception.

Monitor actual CI cost during normal lead passes. If hosted CI becomes expensive,
follow the [shared Hetzner migration gate](infrastructure.md#ci-cost-and-shared-hetzner-fallback):
measure spare capacity, cap the entire project workload and preserve existing runners.
No automatic host migration or billing-limit increase is configured.

## Documentation and testing

Keep one canonical document per topic. Use one H1, ordered headings, language-labelled
code fences, readable tables and links to actual repo files. The PR template is the
only H1 exception. Prose line length is flexible. Update commands/contracts and their
documentation in the same PR. Explain purpose, usage, assumptions, failure/recovery
behavior and the evidence's status; avoid duplicate roadmaps or automatic status prose.

Proofread prose as well as Markdown syntax. Separate words from numbers, numbers
from units, and dates or list items after punctuation (for example, November 6,
32 hours, 500 MB and Python 3.12). Preserve exact code, task IDs, model identifiers,
hashes, URLs and supplied quotations. Inspect titles, link labels, table cells and
human-readable JSON fields too. Markdown lint does not check these prose conventions;
the PR reviewer must check them. Do not run an indiscriminate letter/number splitter.

Write submission-facing documents and exports in their intended submission format
from the first version. Keep draft labels, review requests, editing instructions,
placeholders and submission checklists in the existing PR, Issue or internal records,
outside the document. Preserve factual limitations, distinctions between planned and
completed work, citations and required AI/third-party attribution. Internal outlines
and evidence records may retain workflow information; do not present them as completed
deliverables or claim human verification, revision or submission without evidence.
Use stable submission filenames without a draft suffix. When a scheduled refresh
changes a deliverable, preserve human edits and retain the exact artifact and review
evidence in its task records.

Test public behavior, scientific invariants and failure/retry boundaries. Meaningful
bug fixes get a regression case. Prefer small deterministic fixtures over mocks of
every implementation detail. External/GPU integration evidence belongs in the task,
with exact commands, environment and outcome; never label unavailable checks passed.
Generated Python still runs only in the verified sandbox, including collection.

## Ownership, branches and commits

`config/ownership.json` is the file-owner and permanent-branch registry. The last
matching path rule wins. CI rejects uncovered files and checks generated CODEOWNERS.
Florin is the interim custodian for all paths until verified teammate handles are
enrolled; scientific lane responsibilities remain in [owners.md](owners.md).
Add a reviewed ownership rule when introducing a new top-level area. Regenerate:

```sh
python3 -c 'import json; from pathlib import Path; from scripts.repository_policy import codeowners; Path(".github/CODEOWNERS").write_text(codeowners(json.loads(Path("config/ownership.json").read_text())))'
```

Permanent branches are `main` and `coordination`. Every other branch names its owner:

- Worker: `work/<github-login>/T001-e1-<first-eight-session-hex-digits>`.
- Maintenance: `admin/<github-login>/<decision-issue>-short-description`.

The task ledger supplies the worker/epoch/session registry; the existing decision
Issue supplies maintenance intent. Do not maintain a second spreadsheet of branches.
Create branches only after a claim or authorized maintenance issue. Use
`python3 scripts/housekeeping.py --worktree-add BRANCH PATH` so creation shares
the cleanup lock; do not mutate worktrees/refs concurrently outside that lock. PR CI checks
branch owner/task/session, scope and a concise `type: outcome` title. Use the same
convention for commits: `feat`, `fix`, `test`, `docs`, `chore`, `ci`, `refactor`,
`perf`, `build` or `revert`, optionally followed by `(scope)`. Squash titles are the
enforced main-history boundary; do not rewrite old history or rebase merely for style.

Keep one task per PR and put evidence/blockers in that PR. Follow the existing
[review and integration rules](review-and-integration.md): lead handles minor fixes,
returns major changes, caps fix rounds, reviews the exact head and merges serially.
After merge, complete the ledger, synchronize Issue views and dispose of the branch.

## Routine disposition and the 10 GB target

Run housekeeping at the beginning/end of the lead's normal integration pass, after
merge, and before large local writes. All workers use the same maintenance lock and
stop processes using a worktree before asking for its removal. The scheduled GitHub
workflow audits remote branches/stale work every six hours and repairs changed Issue
views. A failing run is actionable; normal runs emit no comments. GitHub cannot see or
clean this Mac, and schedules can be delayed. Local upkeep belongs to active lead passes.

```sh
make housekeeping
.venv/bin/python scripts/housekeeping.py --clean-merged --clean-cache
git fetch --prune
```

The cleanup command only removes the caller's exact, verified squash-merged local
branches and clean, unlocked non-current worktrees without ignored/untracked content.
It rechecks the merged PR, reservation and SHA under the shared Git-directory lock;
Git also refuses to delete a checked-out branch. To remove a worktree, stop its processes
and pass `--worktrees-stopped`. This is cooperative locking, not protection against
an unrelated process that bypasses the lock and writes after inspection.
A stale lease, old timestamp or closed-unmerged PR never authorizes deletion.
Unknown files and dirty worktrees get an owner and disposition in their existing task.
Preserve useful unmerged changes intentionally, with a next action and deadline;
do not create a vague backup to avoid deciding. Remote merged branches are deleted by
GitHub's existing setting. Unmerged remote branches require explicit lead disposition.

Disk inventory counts ignored files, all Git-registered worktrees, shared Git storage
and extra roots in `config/retention.json`, deduplicating hardlinks and not following
symlinks. Register any project storage outside those roots before use. Warn at 8 GB;
at 10 GB pause new bulk writes and reduce/move approved artifacts. These are decimal GB.
RAM is separate: aim below 10 GB for project processes, keep local workers bounded and
run inference remotely. The shared Codex app's RAM cannot be attributed or capped by
this repository script. Do not claim an enforced whole-Mac memory limit.

Keep `.venv` while active; clear rebuildable `.cache` after integration. Session receipts
expire after authoritative reconciliation and stopped processes. `.worktrees` exist only
for active/recoverable tasks. Temp extraction/smoke-test files are disposed of after
unique evidence is recorded. No automatic backups are enabled or required at this scale.

For any external artifact or intentional backup, register owner, source and SHA256,
purpose, consumer, next action, location/access, creation/expiration dates and an early
supersession condition in `config/retention.json`. Delete a superseded copy after verifying
its replacement and consumer needs; do not wait for the nominal expiry. Irreplaceable
experiment evidence needs a verified durable destination before deleting its only copy.
A backup is not a deliverable or a substitute for disposition. Google Drive, a Hetzner
Storage Box or PACE may be used only after the storage/access decision is recorded;
no shared service, job or existing directory is modified by housekeeping.

## Remaining human and infrastructure boundaries

Autopilot means agents can select, implement, review, integrate and clean bounded work
without repeated permission. It does not remove required human scientific validation,
unknown teammate identities, approved compute budgets, model licenses or sandbox proof.
The existing owner inbox tracks those decisions. Member-run polling loops remain opt-in;
this change starts no research worker daemon or GPU job.
