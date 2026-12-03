# Rolling scoring from retained evidence

T042 prepares a read-only JSON bridge to the existing scoring and paired analysis
APIs. It does not run, import, compile, collect or repair stored suites. Partial
snapshots retain the frozen manifest's full expected population. A completed
invalid observation scores zero; absent generation, infrastructure failure, absent
assessment and missing designated-defect attribution remain unresolved.

## Review prerequisite and trust boundary

Before using research artifacts, the lead must review the exact plan and snapshot
as an evidence index under the applicable task/run authority. Obtain both SHA256
values from that review, independently of the directory being read. Review must
establish the frozen manifest, reference/designated-defect identities, trusted
outer-runner provenance, suite validity, attribution evidence and allowed retry
disposition. Never build this index directly from suite stdout or self-reported
success. A matching hash or structurally valid JSON does **not** authenticate a
runner, establish isolation, supply human scientific approval or authorize a run.
The CLI's required `--reviewed-*-sha256` arguments express this external prerequisite;
the bridge cannot verify that the review actually occurred.

The bridge checks retained `attempt.json`, `receipt.json`, `backend-output.json`
and exact raw `suite.py` bytes with the existing generation completion reader.
It checks execution suite/implementation identities and outer completion, boundary
and cleanup fields. A separate pinned attribution record is mandatory for a
designated-defect detection; failure alone never supplies that attribution.
Plan and snapshot hashes remain in the output, together with each retained
generation and assessment reference and execution receipt hash. Keep the reviewed
index and its referenced files with the output; hashes alone are not the evidence.

## Small input contract

Every JSON reference is `{"path": "relative/file.json", "sha256": "<64 hex characters>"}`.
Paths are relative to `--root`; symlinks, escaping/non-normalized paths, duplicate
JSON keys, stale hashes and duplicate/foreign request IDs are refused. JSON reads
are bounded. Store a new snapshot when evidence arrives; keep older reviewed
snapshots immutable. The reader never searches for a preferable attempt.

- **Plan:** `version: 1`, `evidence_kind` (`fixture`, `development` or `heldout`),
  `manifest` reference, and `implementations` rows containing `task_id`,
  `material_sha256`, `reference_sha256` and `defect_sha256` for every task.
- **Snapshot:** `version: 1`, `plan_sha256`, `generations` and `assessments`.
  A generation row has `request_id`, `directory` and `receipt_sha256`.
  An assessment row has `request_id` and an `artifact` JSON reference.
- **Assessment:** `version: 1`, `request_id`, `manifest_sha256`, `suite_sha256`,
  `permitted`, `invalid_reason`, `reference`, `defect`, `attribution`.
  The last three fields are JSON references or `null`; the reference and defect
  references identify retained full outer-runner receipts, not bare outcomes.
  Validity and invalid-reason values follow the existing scoring record contract.
- **Attribution:** `request_id`, `suite_sha256`, `implementation_sha256`, `verdict`
  and a nonempty `reason`. The verdict follows the existing scoring contract;
  its justification and provenance must be reviewed externally.

Invoke once per frozen manifest/model. Secondary-panel manifests validate exact
primary reuse: logical panel IDs and original generation IDs are both retained.
The secondary manifest's pinned primary file must also be present. Model families
and primary/secondary analyses are never pooled automatically.

A prospective [version-2 panel manifest](../research/feedback-design.md#separate-panel-generation-under-the-primary-first-amendment)
uses its own version-2 or version-3 scoring plan, with a panel
`response_context` and a null `primary_response_context`. It verifies
the original pre-output exclusion binding and reads only its own response
artifacts. A and B1 receipt identities therefore refer to their own panel
calls. All 252 cells, including unattempted cells, stay in the panel
denominator. The version-1 exact-reuse route still verifies the original
primary freeze and refuses a permanently excluded source. Its older custody
layouts can lack a separate copy of the primary authorization. Preserve and
review the original attempt bytes and their authority in those layouts.

```sh
python -m scripts.scoring --root "$ARTIFACT_ROOT" \
  --plan plan.json --reviewed-plan-sha256 "$PLAN_SHA" \
  --snapshot snapshot.json --reviewed-snapshot-sha256 "$SNAPSHOT_SHA" \
  > rolling-scores.json
```

`complete` means every expected cell in this one manifest has a score. It does not
mean T018 is complete or that all research obligations have been met. Partial
scoring exits successfully with explicit unresolved cells; malformed or mismatched
evidence exits with code 2. [Final reproduction](reproduction.md) also exits with
code 2 if any expected cell remains missing/unresolved, without emitting an estimate.
Never omit a cell or turn infrastructure missingness into a model zero to unblock it.

T018 still owns authorized isolated execution, all planned model/run families,
hidden-mutant and real-defect results, designated-defect review and assertion audits.
T010's frozen audit frame, all screen positives, two independent humans and blinding
remain unchanged. This bridge adds no audit interface or permission. The November 19
readiness target and November 26 recovery target require actual evidence, not fixture
completion. Changes to reviewed plans or evidence require another exact review.

## Exact amended development handoff

T048 supplies `scripts/pilot/assess_amended.py` for job `7076654;ice-slurm` only.
Preparation has no execution authority. The original collector archive, terminal
job outcome, manifest and receipt identities must first arrive through the approved
collector and receive an independent exact-evidence review. Those identities are
now available in the original 58,952-byte collection and independently reviewed.
All six generation receipts and raw-byte identities are complete. The subsequent
one-shot isolated assessment and read-only replay are recorded in the
[actual development summary](../../records/pilot/amended-7076654-review/actual-assessment.json):
all six suites were rejected by the frozen grammar before pytest collection and
score zero with every cell retained. This supplies no valid-suite sensitivity,
scientific attribution or anchoring conclusion. The original
logical run used 2 GPU seconds in job 6996949 and 410 in continuation 7003345;
its replay and 412-second total remain separate from this job's 293 allocated
GPU seconds. Queue waiting time is not GPU allocation time.

T050 preserves the collector's actual `queue_exit=1` rather than rewriting it as
success. The sole admitted nonzero queue case is the exact
`slurm_load_jobs error: Invalid job id specified` diagnostic with an otherwise
empty live queue, successful checksum/accounting collection, unique matching
`7076654` parent accounting in `COMPLETED 0:0`, the original one-A100/eight-CPU/
32-GiB allocation, coherent elapsed timestamps and all six matching completed
outcome receipts. Other errors, live/foreign/duplicate parents, inconsistent
steps or incomplete outcomes fail before materialization. The original status,
diagnostic and explicit missing login-shell files remain in custody unchanged.
The fixed collector membership also admits `records/pilot/scheduler.txt`; it
does not admit arbitrary neighboring metadata or execution gates.

Raw custody, generation directories and supplied implementation bytes are ignored
by Git and host source discovery. Review summaries remain separately visible under
`records/pilot/amended-7076654-review/`. Do not materialize a real archive before
these exclusions and its exact collection review are accepted, or reserve a
preparation against a stale runtime-image identity. The task, archive and
generation completion supply no execution authority.
The [restoration summary](../../records/pilot/amended-7076654-review/runtime-restoration.json)
records the separately reviewed rebuild of the same immutable base and unchanged
runtime inputs. Its new image identity is not a fresh boundary proof: image/source
review and a separately authorized trusted probe precede actual preparation and
the later exact execution decision. Those distinct reviews were completed for the
one retained attempt. Historical reference-validation pointers in the image
manifest remain explicitly historical.

That attempt now has twelve complete reference/defect outer receipts, all reporting
`grammar_rejected`, zero collected cases and 24 exact-owned probe/request container
removals. Both live execution gates were removed after their original bytes were
preserved in inactive custody. The complete 122-file, 917,296-byte scoring/replay
closure remains outside Git under primary `.agent-state/T050/final-evidence`;
independent replay byte-matches both original outputs. Separate raw authority,
restoration, probe and preservation records remain retained under primary T050.
Do not repeat preparation or execution in a new directory: no repair, regeneration,
additional assessment or retry is authorized by these results or inactive records.

The trusted report does not retain a finer syntax cause. Late unrelated-container
snapshots differ in two start times after assessment completion; their cause is
unestablished. This does not contradict the reviewed exact-owned cleanup, but it
does not prove uninterrupted preservation of unrelated services over the full interval.

Run preparation from an owned isolated implementation worktree on the current
claimed task's registered `work/florinbrunner/TNNN-eE-SESSION8` branch. T048 prepares
the adapter; a later assessment uses its own fresh task/session and branch after
normal T048 integration and cleanup. The branch name alone grants no authority:
the lead must verify the current remote reservation before side effects and review
the separate exact execution decision. The execution backend follows that source checkout, so a shared main
checkout or a different artifact-root argument cannot be used as an execution gate.
The adapter refuses existing evidence and reserves one exclusive
`records/pilot/amended-7076654` directory. An interrupted preparation keeps that
reservation for lead reconciliation; it never clears or repairs the attempt.

The externally reviewed collection JSON has exactly these fields:

- `version: 1`, `bindings` equal to the adapter's fixed `BINDINGS`,
  `archive_sha256` and `manifest_sha256` for the actual original bytes.
- `model` equal to the returned manifest's complete pinned model record, including
  the concrete chat-template hash. Review must establish this template's provenance
  against the approved tokenizer revision; the frozen inputs do not contain that
  hash themselves.
- `files`, a complete map from normalized regular collector-member paths to
  `{"bytes": N, "sha256": "<64 hex characters>"}`. Archive directories are allowed
  only as parents of reviewed members. Links, duplicates, foreign members and
  escaping paths are refused, with bounds of 256 files and 32 MiB compressed and
  expanded bytes, including hidden PAX/GNU metadata and tar overhead. The complete
  gzip stream is bounded before tar parsing. All members are checked before materialization.
- `final_snapshot: true` and `provenance_reviewed: true`. These express the external
  review prerequisite, not authenticated human identity. That review must establish
  a stable terminal snapshot, collector exit 0, source checksums, submission,
  accounting, job-start, launch/allocation state, outcome and original owner approval.
  Missing or changing evidence is unresolved and cannot be declared final by a flag.

The reviewer supplies the collection-review hash independently of the artifact
folder. Use the unchanged registered reference and defect files as raw bytes:

```sh
python -m scripts.pilot.assess_amended prepare \
  --archive "$COLLECTOR_ARCHIVE" --review "$COLLECTION_REVIEW" \
  --reviewed-collection-sha256 "$COLLECTION_REVIEW_SHA" \
  --reference "$REFERENCE_BYTES" --defect "$DEFECT_BYTES"
```

Preparation verifies original source/input/owner identities, the six Mbpp/4 A/B
cells at seeds 11, 22 and 33, model/tokenizer/environment/instructions, generation
authorization and completed raw generation bytes through the existing completion
reader. Partial attempts remain in collector custody; missing generations and
infrastructure receipts stay unresolved. It writes the fixed six-request
`records/pilot/execution-schedule.json`, the available completed raw-suite/receipt
`execution-inputs.json`, unchanged implementation bytes and image record, and a
T042 development plan. The custody directory retains the archive, its full original
members, collection review and `prepared.json` byte identity. Pending decision and
authorization records in that directory are explicitly inactive; no live
`execution-authorization.json` is published by preparation. No generated Python is
parsed, compiled, imported, collected or executed, and preparation makes no Docker,
PACE, model or network call.

A later execution needs a distinct reviewed JSON decision with exactly `version: 1`,
`evidence_type: "lead_reviewed_amended_execution"`, `approved: true`, the fixed
`bindings`, the exact `prepared_sha256`, the implementation checkout's current
`source_head` and a nonempty `reviewer_session`. Obtain that decision's hash from
its lead review. Generation approval, preparation completion and CLI arguments
alone grant no authority. The later reviewed command is:

```sh
python -m scripts.pilot.assess_amended execute \
  --prepared-sha256 "$PREPARED_SHA" --decision "$EXECUTION_DECISION" \
  --reviewed-decision-sha256 "$EXECUTION_DECISION_SHA"
```

This reserves `amended-7076654/run-01` before activation, then uses the existing
`ExecutionRequest`, `authorize` and `run_request` path once per available scheduled
reference/defect pair. Each invocation retains the full outer receipt and requires
the existing live runtime verification, boundary probe and cleanup. The first
incomplete result stops the attempt, leaving remaining cells unresolved. A crash,
failed admission or infrastructure failure never permits an automatic retry.
Fresh review must establish receipt provenance; self-reports and matching hashes
alone are insufficient. Actual execution is outside T048's preparation authority.

For scoring, an independent evidence review supplies a T042 assessment index with
exactly `version: 1`, the `prepared_sha256` and `assessments` rows in the existing
snapshot schema. The assessment references must retain full trusted outer receipts;
validity and any invalid disposition must follow those receipts. Keep completed
invalid suites as zero. Keep missing generations, infrastructure failures, absent
assessments and unresolved designated-defect attribution unresolved. A reference
pass and defect failure do not establish valid-input/designated-defect attribution.
Any attribution needs its own pinned reviewed record.

```sh
python -m scripts.pilot.assess_amended snapshot \
  --prepared-sha256 "$PREPARED_SHA" --index "$ASSESSMENT_INDEX" \
  --reviewed-index-sha256 "$ASSESSMENT_INDEX_SHA"
python -m scripts.scoring --root "$ASSESSMENT_WORKTREE" \
  --plan records/pilot/amended-7076654/plan.json \
  --reviewed-plan-sha256 "$PLAN_SHA" \
  --snapshot records/pilot/amended-7076654/snapshot-01.json \
  --reviewed-snapshot-sha256 "$SNAPSHOT_SHA"
```

The adapter validates and publishes one immutable `snapshot-01.json` through the
existing T042 reader. Review the final plan and snapshot hashes independently
before invoking scoring or the equivalent `python -m scripts.reproduce` command.
All six cells remain in the denominator, including unresolved cells. Completion of
this engineering handoff supplies no anchoring result, held-out evidence, human
scientific verdict or new compute authority.

## Prospective response evidence, version 2

Legacy plan/assessment/output version 1 remains unchanged. For future runs using
[prospective response admission](inference.md#prospective-response-envelope-admission),
a version-2 plan adds `response_context` and `primary_response_context` to the
existing fields. The first is the helper's exact context and must name the plan's
manifest reference. The second is the original primary context for secondary
reuse, otherwise null. The snapshot stays version 1 because its plan hash binds
the selected schema. Version-2 generation rows add `attempt_sha256` and `admission`
(the pinned derived sidecar, or null when not available). Version-2 assessments
add the same `admission` reference and use the executable body `suite_sha256`.

The reader independently verifies original completion, full prospective
policy/authorization/attempt evidence, deterministic extraction, sidecar bytes,
body bytes/hash/offsets, then execution and designated-defect attribution against
the body identity. An accepted form is not a valid suite: unchanged isolated
screening, collection, case/domain and reference/defect checks still apply. A
verified rejected envelope contributes an invalid zero (`malformed` or
`over_limit`) with its raw identity and no execution/assessment claim. Accepted
empty/invalid bodies retain the ordinary invalid-suite rules. Generation or
execution infrastructure failure, missing generation/admission/assessment and
unresolved attribution remain unresolved. Every expected cell stays in the
manifest denominator; partial evidence cannot produce the primary estimate.

Output version 2 retains original generation identity, raw hash/reference, body
reference, form/disposition, offsets and policy contexts in each admitted cell,
including invalid cells. Keep the complete plan/snapshot and pinned sidecars with
the [assertion-audit handoff](../research/assertion-audit.md#prospective-raw-and-body-locators).
Independent review must establish original receipt provenance and pre-output
approval; matching JSON hashes alone do not establish either. No retained
historical result is converted by selecting version 2, and old/new policy rates
must be reported separately. Scoring and the primary A–B decision rule are unchanged.

## Held-out primary A/B scoring

For a prospective version-3 held-out plan, add `--primary-ab-only` to the
scoring command. It verifies the pinned registered Llama manifest with all
1,200 A/B/C/D cells, 100 tasks and seeds 11, 22 and 33. The snapshot indexes
still refer to the full manifest, including C/D identities. The reader checks
their identities and reads generation and assessment artifacts for A/B only.

The scoped output includes `scoring_scope: primary_ab` and
`manifest_expected_cells: 1200`. Its `expected_cells`, `attempted_cells`,
`scored_cells` and `complete` describe the 600 A/B cells. The current reviewed
batch disposition controls release. Missing or unresolved A/B cells stay in
the denominator and block [headline replay](reproduction-internals.md#held-out-primary-ab-headline).
The frozen C/D workload, assertion audit, secondary analyses and final delivery
remain separately required. Use the default command to inspect all manifest cells.

## Inactive held-out assessment preparation

T083 prepares a private context for the existing restricted runner. It binds
all 100 adopted T076 versions and their exact reference and B1 source hashes to
the finite registry. The new registry includes the 25 historical entries without
changing their implementation bytes or entry points. The historical registry and
images are preserved. All 100 proposed pairs remain in the preparation evidence.
Mbpp/56 has an unresolved evaluator digit-limit concern and remains outside the
assessment admission scope pending an exact disposition. Any updated material
requires a new projection and binding before assessment.

From an owned T083 worktree, choose a new directory in its private temporary root.

```sh
python -m scripts.evaluation.prepare_assessment "$OUT"
```

The context uses the existing restricted image recipe and reviewed local dependency
base. The registry is the only substituted image input. Preparation reproduces
the reviewed registry and projection from exact adopted bytes before writing them.
`preparation.json` binds
the context inputs, host inputs, profile, registry, adopted materials and exact
hold. It has an empty admission set and no image ID, authorization, schedule or
input index. The preparation CLI only copies and verifies known source bytes.

A separate decision would cover one `linux/arm64` build within five minutes with
no pulls, no build network and the exact cached dependency base. Before any
activation, verify the resulting image ID and source and profile bindings on an
owned assessment checkout. Capture fresh isolation and cleanup evidence using
one fixed boundary probe and the fixed reference and defect engineering requests
serially at the existing memory, input, output, time and filesystem bounds. Retain
actual reviewed source, image, environment and outer runner receipts. Stop on any
failed check, missing cache, unresolved cleanup or changed material.

Activation needs its own exact approved records and review of every release scope.
Use only released batches after verifying the applicable original review policy,
prefer the existing response-envelope verification and execution input projection,
and match the admitted bytes against the original generation, fixed schedule and
approved image registry. An image registry entry supplies no material verdict or
batch release. Leave sealed and flagged material outside the execution schedule.
Assessment results must retain the exact reference and B1 receipts and independently
supported designated-defect attribution for T042 scoring.

## Released prospective allocation assessment

Run each allocation from its own private, owned linked worktree. The assessor
must import the execution backend from that worktree. Retain the original
generation authorization and place the exact T083 projected registry and
reviewed image manifest in their normal evaluation paths.

The seven original prospective A/B allocations recorded the approved response
policy indirectly through their compute preflight, owner approval and
pre-output technical freeze. For these exact allocations, retain the reviewed
policy at `config/freeze/response-policy.json` and the original
`approval-proposal.json` and `technical-freeze.zip` at
`records/runs/campaign-provenance/`. The assessor verifies the original
authorization and proposal before checking the exact policy member in that
archive. The original authorization, attempts and all release checks still
apply. The Mbpp/56 successor and other runs use their direct policy binding.

The independent reviewer pins a version-1 selection containing
`response_context`, `review_timing`, the original ordered `shards`, `runtime`
and `generations`. Review timing contains the current pinned `freeze` and
`state`. Runtime contains the reviewed T083 `preparation` and `projection`
references, the `image` reference to `config/freeze/sandbox-image.json` and
a separate reviewed `qualification` reference with that exact image ID.
Each retained generation lists its `request_id`, original `directory`,
`attempt_sha256` and `receipt_sha256`. Include retained infrastructure
receipts and leave absent attempts out of the generation index. File
references use `path` and `sha256`.

```sh
python -m scripts.evaluation.assess prepare "$SELECTION_PATH" "$SELECTION_SHA256"
```

Preparation preflights the release, original attempts, receipt metadata, and
source and image identities before reading outcome bytes. It writes the plan
and response admissions in `records/runs/private-assessment/`, the exact
reference and B1 schedule at `config/freeze/execution-schedule.json`, and
`records/runs/execution-inputs.json` for accepted BODY bytes only. The schedule
retains all planned request IDs in the allocation, including missing ones.
The returned hash pins `records/runs/private-assessment/prepared.json`.

After independent review, execution requires the existing evaluation
authorization at `config/freeze/execution-authorization.json`. The reviewer
pins that authorization and includes the exact prepared record, original
generation authorization and that same image qualification reference. The
assessor uses the restricted backend for each cited BODY and implementation,
keeping its fresh boundary and cleanup evidence. A failed or partial run
retains its receipts without retrying or overwriting them.

```sh
python -m scripts.evaluation.assess execute "$PREPARED_SHA256" "$EXECUTION_SHA256"
```

Independent scoring review supplies a version-1 index containing
`prepared_sha256`, `receipt_index`, and `assessments`. The receipt index is the
pinned restricted execution index when assessments are present. Each
assessment entry supplies the `request_id` and pinned version-2 `artifact`
described above. Keep unresolved defect attribution separate. The coordinator
retains the independent attribution decision from that artifact.

```sh
python -m scripts.evaluation.assess snapshot "$PREPARED_SHA256" "$REVIEW_PATH" "$REVIEW_SHA256"
```

Use the returned shard, plan, snapshot and execution references in the
allocation entry of the [primary campaign replay](reproduction-internals.md#held-out-primary-ab-headline).
Set `checkout` relative to the privately retained campaign root. The handoff
preserves missing cells for the fixed 600-cell estimate.

## Six-request Mbpp/56 successor

The Mbpp/56 v2 successor uses its own approved checkout, reviewed review-timing
state, exact shard 0 and response context. Its assessment requires a distinct
image qualification for the exact runtime with both v2 implementations in the
registry. Run `python -m scripts.evaluation.assess prepare-successor-image DEST`
from the isolated successor source checkout to create an inactive build context
and its preparation record. The command only copies sources and adds the two
pinned implementations for that image. Follow the existing reviewed image
qualification, isolated execution and snapshot steps. Keep the original
assessment checkout and image records in custody.

The ordinary single-manifest scoring entry point refuses the successor. Use the
[version 2 primary batch replay](reproduction.md) to combine the six results with
the exact original 594. Both run-level review states must be current before any
scoring artifact is read.
