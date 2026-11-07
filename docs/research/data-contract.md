# Development task and data boundary

T001 prepares one MBPP+ development candidate, `Mbpp/4`, from EvalPlus MBPP+
v0.2.0. This is a curation packet and engineering contract, not a research result.
**Florin’s and Aarnav’s explicit human verdicts are linked in the record.** The lead
must assess their evidence and disclosed review methods before accepting T001.
Research execution still requires its separate approved run manifest and permissions.

## Record and usage

The version 1 record is
[mbpp-4-development.json](../../records/curation/mbpp-4-development.json).
[contracts.py](../../src/test_anchoring/data/contracts.py) loads and validates it
without importing or executing its stored Python. Development requires Python 3.12;
the contract uses the standard library only.

```python
from src.test_anchoring.data import load_task, validate_disjoint

task = load_task("records/curation/mbpp-4-development.json")
print(task.material_sha256)
preview = task.generation_bundle("A", preparation=True)
validate_disjoint([task], [])
# Default generation checks two distinct content-bound human attestations.
```

`preparation=True` exists only for boundary inspection and adapter development.
It is not a run authorization. Future generation entry points must use the default
approval gate and the separately approved run manifest. A valid data record alone
does not grant compute, sandbox, protocol or license permissions.

The public contract contains only task ID, split, written specification, entry
point, signature, import instructions, domain and output requirements. A/C share
identical task fields. B/D add only the designated buggy listing; critical
instructions belong to the separate prompt contract. The listing has no comments
or docstrings. Unknown public fields fail validation. Evaluator data, provenance,
review labels, witness inputs and outputs, upstream assertions, reference source
and exposure history never enter a generation bundle. Bundles are deep copies.
No raw upstream prompt is passed through: it contains an assertion example.

The evaluator bundle retains the reference, designated defect and explanation,
independent witness, provenance, rejected ambiguities, exposure IDs and reviews.
The loader checks syntax by parsing/compilation only; **compilation is not execution,
reference correctness, a sandbox proof or a human scientific validation**. This
first contract implements just the named `integer_list_top_n_v1` domain predicate;
additional task families need explicit predicates and corresponding tests.

## Candidate and independent witness

The function is `heap_queue_largest(nums: list, n: int) -> list`, imported from
`implementation`. Inputs are finite lists of exact Python integers and an exact integer
`n` satisfying `0 < n < len(nums)`. Boolean values are explicitly excluded.
Negative values and duplicates are permitted. Return a new list of the `n` largest
values in descending order, preserving multiplicity and leaving `nums` unchanged.

The original reference uses `heapq.nlargest`. The new collection defect applies
`set(nums)` before selection. Independently of running either implementation,
`nums=[5,5,1], n=2` requires `[5,5]`: the two greatest positions both contain 5.
The deduplicated collection is `{1,5}`, whose two greatest values are `[5,1]`.
The witness is in-domain and attributes the difference to duplicate removal.
This is evaluator-only reasoning; it must not accompany a generation request.

All 3 upstream base inputs and 106 plus inputs satisfy the curated predicate.
Tests verify that fact without executing upstream assertions or implementation
source. The lead has since supplied the isolated reference/witness evidence linked below;
this author did not execute stored implementations. The two human verdicts and
their review-method limits are linked below. Generated suites must always use the
T002 isolated
collection/execution path, with no host fallback.

## Retained isolated validation evidence

The lead's completed T025 / [PR #77](https://github.com/florinbrunner/python-test-anchoring/pull/77)
provides technical curation evidence for the exact candidate at
`96a93ee0f8c9448e2419ad20d2ac763eabba7ca4`. The candidate JSON and its material
digest remain unchanged by this documentation update. Review the pinned
[validation account](https://github.com/florinbrunner/python-test-anchoring/blob/5a3790b46224b06a3f015d651d600ce4cc2e7e30/docs/operations/curation-validation.md),
[fixed plan and material digest](https://github.com/florinbrunner/python-test-anchoring/blob/5a3790b46224b06a3f015d651d600ce4cc2e7e30/records/curation/validation-mbpp4/plan.json),
[attempt summary](https://github.com/florinbrunner/python-test-anchoring/blob/5a3790b46224b06a3f015d651d600ce4cc2e7e30/records/curation/validation-mbpp4/attempt-01/summary.json)
and [raw retained evidence](https://github.com/florinbrunner/python-test-anchoring/tree/5a3790b46224b06a3f015d651d600ce4cc2e7e30/records/curation/validation-mbpp4)
before recording a human verdict.

The summary is complete: all 13 planned requests were retained, covering all
109 original reference inputs plus separate reference and bug witness requests.
The reference passed the retained inputs and witness; the bug failed the intended
value assertion after its non-mutation and new-object checks passed. The raw report
does not display the bug's return value: `[5,1]` was source-derived in that
original record. The supplementary run below separately observes the value. No
cases were dropped or regenerated. The validation account
records cleanup of all 14 containers, unchanged identities for eight unrelated
services, and two retained pre-build inspection failures before the successful build.

This evidence was produced by the lead's verified isolated path. No execution was
repeated here. It is curation evidence, not a model pilot, a held-out result, an
approval to generate or either of the two required human signatures. Both humans
must independently inspect the specification/reference/witness and these records.
The existing generation gate and exposure exclusions remain unchanged.

The merged T031 / [PR #95](https://github.com/florinbrunner/python-test-anchoring/pull/95)
adds [supplementary same-call diagnostics](https://github.com/florinbrunner/python-test-anchoring/blob/600e6f9d5d8211f160057f39d9a6ee251ad5bfa1/docs/operations/curation-validation.md#supplementary-same-call-diagnostics),
with a pinned [summary](https://github.com/florinbrunner/python-test-anchoring/blob/600e6f9d5d8211f160057f39d9a6ee251ad5bfa1/records/curation/validation-mbpp4/supplement-01/attempt-01/summary.json)
and raw [reference](https://github.com/florinbrunner/python-test-anchoring/blob/600e6f9d5d8211f160057f39d9a6ee251ad5bfa1/records/curation/validation-mbpp4/supplement-01/attempt-01/request-00.json)
and [bug receipts](https://github.com/florinbrunner/python-test-anchoring/blob/600e6f9d5d8211f160057f39d9a6ee251ad5bfa1/records/curation/validation-mbpp4/supplement-01/attempt-01/request-01.json).
For the unchanged witness, this separate isolated run directly observed `[5, 5]`
from the reference and `[5, 1]` from the designated bug. Each implementation was
called once; both preserved the input and returned a new object. The value check
was the only bug failure. The probe and two request containers were cleaned up;
all 29 original evidence files and the shared-service baseline remained unchanged.
The original report still omits return values; its bytes have not been replaced.

The supplement binds to the unchanged candidate material digest
`d17673f905dc3befce4ccf1db39023270bffa866a3992ab922cc9a6892d2e782`.
It is curation evidence, not model output, a held-out result or human approval.
[Florin’s recorded first human review](https://github.com/florinbrunner/python-test-anchoring/issues/1#issuecomment-6711550421)
explicitly approves the specification, reference and defect witness for this digest,
with the original evidence limits understood. That comment transcribes Florin’s
explicit human answers; it is not an independent agent approval. A second distinct
human verdict was still required at that documentation handoff.

[Aarnav’s subsequent explicit approval](https://github.com/florinbrunner/python-test-anchoring/issues/1#issuecomment-6713315739)
records a guided review in his own chat: he answered the specification example,
accepted the displayed reference, identified the defective output and explicitly
approved the specification/reference and defect witness. He had prior exposure to
the defect explanation. The agent explained and summarized the retained execution
fields and evidence; this does not claim independent inspection of every linked
file, all 109 cases or a new execution by Aarnav. The linked transcription preserves
his actual answers and these limits for lead assessment.

The record now contains both distinct humans’ content-bound attestations with their
Issue evidence URLs. Only `reviews` changed; public/evaluator material and witness
bytes retain the same digest above. The loader’s data-approval predicate now passes,
but it does not establish lead acceptance, permission to launch a run, independent
replication or coursework submission. Lead review must assess the disclosed human
review evidence before completing T001.

## Selection, exposure and provenance

The source record is retained in
[mbpp-4-upstream.json](../../records/curation/mbpp-4-upstream.json). It was extracted
from the official [v0.2.0 asset](https://github.com/evalplus/mbppplus_release/releases/download/v0.2.0/MbppPlus.jsonl.gz),
whose SHA256 is stored in the task record. The release tag resolves to commit
`64fc4195b858a17cdfdb3324f0baf37939144e14`. The original bytes were decompressed
and traversed mechanically; only selected development records were inspected.
The retained JSON preserves the selected source fields and values, not original
serialization bytes. The bulk dataset was not retained.

The release repository's [Apache-2.0 license](https://github.com/evalplus/mbppplus_release/blob/64fc4195b858a17cdfdb3324f0baf37939144e14/LICENSE)
is retained as [MBPPPlus-LICENSE.txt](../../records/curation/MBPPPlus-LICENSE.txt).
The underlying [Google MBPP dataset card](https://huggingface.co/datasets/google-research-datasets/mbpp)
identifies the data as CC-BY-4.0. Preserve that attribution and the release
repository’s Apache-2.0 notice; release metadata does not establish relicensing of
upstream material. Credit Austin et al., *Program Synthesis with Large Language
Models* (2021), and Liu et al., *EvalPlus* (2023); the original
reference and test inputs belong to their respective authors. This private project
adds contract clarifications, an injected defect, witness, boundary code and tests
with Codex assistance. The broader license/literature audit belongs to T008.

No selection depended on model outputs. `Mbpp/2` was inspected first and rejected
because the set-to-tuple reference leaves output order unspecified. `Mbpp/3` was
also inspected while comparing simple candidates. `Mbpp/4` supplies a clear ordered
collection contract. The later T008 dataset-card license check also displayed a `Mbpp/601` excerpt.
These four task IDs are development-exposed permanently;
T011/T012 must exclude all four from evaluation, including rejected candidates.
`validate_disjoint` rejects duplicate identities, split mismatch and evaluation
IDs listed in development exposure records. It checks supplied records; later
curation must carry forward the complete exposure register, not omit rejected IDs.
This selection is one preparation candidate, not a frozen 20/100 sampling policy.

## Human review and revision procedure

1. Two different team members independently read the public specification and
   domain before using the defect explanation. Compare them with the retained
   upstream contract; consider duplicates, negatives, Boolean exclusion, `n`
   boundaries, descending order and input mutation. Reject unresolved ambiguity.
2. Each human independently checks the reference using retained base/plus tests
   through verified isolation, then verifies the compile-valid injected defect and
   an in-domain witness. Preserve actual execution evidence or record the blocker.
   An agent may prepare evidence but cannot impersonate either human.
3. Each human posts their own explicit specification/reference and witness verdict
   on Issue #1, identifying the material digest and evidence. If unavailable, leave
   the record pending. Do not infer approval from an agent comment or task claim.
4. After verifying the linked human evidence, add one review per person with their
   registered handle, `material_sha256`, `specification: true`, `witness: true` and
   project `evidence_url`. These are attestations, not cryptographic identity proof;
   the lead checks authorship/content of the linked evidence. Synthetic review
   fixtures in unit tests are never copied into the real record.
5. The digest covers version, public and evaluator records using sorted compact
   UTF-8 JSON, excluding only reviews. Any material change invalidates existing
   reviews and requires re-review. A rejected candidate stays in exposure history.
   Queue completion still belongs to the lead; an engineering PR alone does not
   satisfy the two-human acceptance criterion or authorize a research run.

Both humans’ linked explicit verdicts are recorded with the review-method limits
above; no model run or coursework submission is claimed by this packet.
Technical reference/witness execution is attributed to the retained lead evidence
above; no new execution occurred in this author update. Lead assessment of the
human evidence and separate research-run gates
must remain visible in its PR and Issue.
