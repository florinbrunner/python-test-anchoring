# Development material reconciliation

## Selection count correction

The T060 [technical closure](../development-technical-closure/technical-disposition.json)
records `47` at `selection.source.ordered_dispositions`. The
[decision array at the exact #154 source head](https://github.com/florinbrunner/python-test-anchoring/blob/530299cfe6f33a37b74dd2fe745765f7bff72be2/records/curation/development-v1/decisions.json)
has **26** unique entries, in the same order as the first 26 IDs in the
[pinned candidate order](https://github.com/florinbrunner/python-test-anchoring/blob/530299cfe6f33a37b74dd2fe745765f7bff72be2/records/curation/development-v1/candidate-order.json).
Both files match the byte digests in T060.

| Quantity | Reconciled count |
| --- | ---: |
| Retained decisions in the array | 19 |
| Rejected decisions in the array | 7 |
| Total ordered dispositions | **26** |
| Separate legacy exposures | 4 |
| Unique permanent development exclusions | 30 |
| Final development materials, including legacy Mbpp/4 | 20 |
| Candidate IDs beyond the inspected prefix | 349 |

The archived T060 preparation record shows `47` in the draft technical
summary. The exact-head replay checked materials, witness outcomes and evidence
hashes. It did not verify this scalar against the decision array. The surviving
records do not explain how the value was first derived. Treat it as a summary
metadata error and use **26** when reporting the number of ordered dispositions.

The four legacy exposures are Mbpp/2, Mbpp/3, Mbpp/4 and Mbpp/601. None occurs in
the 26-entry array. The 19 retained IDs and legacy Mbpp/4 reproduce the ordered
20-material roster, with five tasks in each category. The seven rejected IDs
match T060 in order. The 30-ID exclusion set has zero overlap with the 100 unique
IDs in the [primary adoption index](../evaluation-v1/primary-adoption-v1.json)
and the corresponding qualification projection.

This record corrects the count alongside the original. The closed #154 branch,
source and decisions, T060 closure bytes, historical verdicts, and run manifests
are preserved. The correction changes no roster, material identity, exposure
decision or scoring denominator.

## Version-bound disposition

The [approved qualification projection](../automated-review-amendment/qualification.json)
holds each task's exact `version`, `material_sha256`, `evidence_sha256` and result.
Its byte digest matches the [A/B decision](../automated-review-amendment/decision.json).
The separately approved [C/D scope](../../runs/heldout-llama-cd-2026-11-28/readiness.md)
reuses the bound qualification evidence. The table follows the T060 selection
order. Each evidence group identifies the corresponding references in the T060
`evidence_index`.

| Task | Version | Automated disposition | T060 evidence group |
| --- | ---: | --- | --- |
| Mbpp/4 | 1 | Qualified | Legacy Mbpp/4 |
| Mbpp/555 | 1 | Qualified | T063 small batch |
| Mbpp/77 | 1 | Qualified | T063 small batch |
| Mbpp/100 | 1 | Qualified | T063 small batch |
| Mbpp/567 | 1 | Qualified | T065 batch 02 |
| Mbpp/429 | 1 | Qualified | Mbpp/429 reference and witness |
| Mbpp/57 | 1 | Qualified | T065 batch 02 |
| Mbpp/226 | 1 | Qualified | T065 batch 02 |
| Mbpp/308 | 1 | Qualified | T065 batch 02 |
| Mbpp/554 | 1 | Qualified | T065 batch 02 |
| Mbpp/11 | 1 | Qualified | T065 batch 02 |
| Mbpp/608 | 1 | Qualified | T065 batch 02 |
| Mbpp/282 | 1 | Qualified | T065 batch 02 |
| Mbpp/389 | 1 | Qualified | T065 batch 02 |
| Mbpp/239 | 1 | Qualified | T065 batch 02 |
| Mbpp/797 | 1 | Qualified | T065 batch 02 |
| Mbpp/732 | 1 | Qualified | T065 batch 02 |
| Mbpp/284 | 1 | Qualified | T065 batch 02 |
| Mbpp/751 | 1 | Qualified | T065 batch 02 |
| Mbpp/807 | 1 | Qualified | T065 batch 02 |

The byte replay verified all 20 material records and canonical material digests,
all 80 allowlisted generation bundle digests, and all 14 T060 evidence files.
The 100 adopted held-out records matched the corresponding versions and review
digests in the qualification projection. This was a metadata check. It involved
no new candidate inspection, stored Python execution, or model output access.

All 20 development versions matched the approved evidence. There are **zero
unresolved development material flags** in this reconciliation. A missing,
changed, failed, ambiguous or conflicting binding still requires a blinded human
disposition under the relevant policy. For Mbpp/429, the separate
[isolated witness record](../development-technical-closure/mbpp429-witness-result.json)
binds a passing reference witness and the designated bug's intended assertion
failure. The separate oracle-before-use requirement continues to apply.

T072 can use this development disposition for its approved A/B campaign replay.
Applicable historical review and quarantine rules, held-out material release,
and the registered results and denominators retain their scope. T010's random
sample and screen-positive assertion audit remain separate. This reconciliation
grants no execution, compute, release or submission authority.

Codex performed the inert replay and documented the reconciliation. Original
MBPP and EvalPlus attribution remains in the bound materials.
