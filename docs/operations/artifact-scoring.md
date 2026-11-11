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
