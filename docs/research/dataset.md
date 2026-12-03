# Dataset

**Start with the problem records below.** The study uses 20 development problems
and a separate 100-problem evaluation set from EvalPlus MBPP+.
The 12 provisional secondary-panel targets are a subset of those 100, not another dataset.
A problem being present here does not mean its scientific acceptance is complete.

## Results and reproduction

The registered Llama A/B comparison and its critical-instruction follow-up are
complete. The [reproduction guide](../operations/reproduction.md) covers their
saved-result replay and the separate exploratory Nemotron studies.
The original registered secondary-panel inventory below is distinct from the
later seven-condition Nemotron adaptation; its incomplete approval status is
not a claim that no exploratory panel was run.

## Evaluation: 100 problems

The [primary adoption index](../../records/curation/evaluation-v1/primary-adoption-v1.json)
lists all 100 current problems in frozen order and binds their technical evidence.

- [Open the historical v1 problem files](../../records/curation/evaluation-v1/candidates).
- [Open the historical v1 inventory](../../records/curation/evaluation-v1/materials-v1.json).
- **[Open the current Mbpp/116 v2 record](../../records/curation/evaluation-v1/mbpp-116-repair/primary-v2.json)**.
  The [repair explanation](../../records/curation/evaluation-v1/mbpp-116-repair/README.md)
  gives the lineage. The ordered index uses this replacement at the original position.
- [Mbpp/56 v2 successor](../../records/curation/evaluation-v1/mbpp-56-repair/README.md):
  six held primary A/B slots were replaced under a separate freeze. The
  [registered replay accounting](../../records/reproduction/primary-ab/replay.md)
  gives the exact 594-original-plus-six-successor lineage.
- [Open the 12 provisional secondary-panel targets](https://github.com/florinbrunner/python-test-anchoring/blob/ae3411575d760fbba8334c30c9c114acc27b1eb4/records/secondary-panel/evaluation-v1/panel-v1.json)
  and the [separate Mbpp/116 v2 panel record](https://github.com/florinbrunner/python-test-anchoring/blob/ae3411575d760fbba8334c30c9c114acc27b1eb4/records/curation/evaluation-v1/mbpp-116-repair/panel-v2.json).

The proposed panel adds a second buggy implementation for its targets.
The final eligible panel still requires material validation, donor matching,
realized assignments and the pre-output freeze.
[Donor candidates](https://github.com/florinbrunner/python-test-anchoring/blob/ae3411575d760fbba8334c30c9c114acc27b1eb4/records/secondary-panel/evaluation-v1/donor-candidates-v1.json)
include buggy-code and neutral-prose candidates for control conditions, not
additional target problems. Suitability, including unrelatedness, must be assessed
for each target; this inventory is not an approved set of matches.
The [donor guide](https://github.com/florinbrunner/python-test-anchoring/blob/ae3411575d760fbba8334c30c9c114acc27b1eb4/records/secondary-panel/evaluation-v1/donor-inventory-review.md)
explains the inventory; it is not an assigned reviewer worksheet.

## Development: 20 problems

These are the actual problem records already on `main`, listed once per task.
Development problems are used to build and debug the experiment and are excluded
from the held-out evaluation. The [T093 reconciliation](../../records/curation/development-review-reconciliation/README.md)
corrects the retained selection count to 26 dispositions and verifies all 20
material versions under the approved A/B and C/D flagged-case policy. Mbpp/429
retains its separate oracle-before-use requirement. Historical human verdicts
and applicable evaluation quarantine and release rules retain their scope.
This index grants no run authority.

| Problem | Material |
| --- | --- |
| Mbpp/4 | [Open problem record](../../records/curation/mbpp-4-development.json) |
| Mbpp/11 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-11-development.json) |
| Mbpp/57 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-57-development.json) |
| Mbpp/77 | [Open problem record](../../records/curation/development-small-batch-01/mbpp-77-development.json) |
| Mbpp/100 | [Open problem record](../../records/curation/development-small-batch-01/mbpp-100-development.json) |
| Mbpp/226 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-226-development.json) |
| Mbpp/239 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-239-development.json) |
| Mbpp/282 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-282-development.json) |
| Mbpp/284 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-284-development.json) |
| Mbpp/308 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-308-development.json) |
| Mbpp/389 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-389-development.json) |
| Mbpp/429 | [Open problem record](../../records/curation/development-materials-mbpp429/mbpp-429-development.json) |
| Mbpp/554 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-554-development.json) |
| Mbpp/555 | [Open problem record](../../records/curation/development-small-batch-01/mbpp-555-development.json) |
| Mbpp/567 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-567-development.json) |
| Mbpp/608 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-608-development.json) |
| Mbpp/732 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-732-development.json) |
| Mbpp/751 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-751-development.json) |
| Mbpp/797 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-797-development.json) |
| Mbpp/807 | [Open problem record](../../records/curation/development-materials-batch-02/mbpp-807-development.json) |

## What is inside a problem file?

- `public`: the specification, function interface and allowed input domain.
- `evaluator`: the reference solution, deliberately buggy solution, a distinguishing example and provenance.
- `reviews`: recorded verdicts where present; an empty list is not approval.

Only the allowed public information and condition-specific context go to the model.
Reference solutions, distinguishing examples and hidden checks stay out of generation prompts.
MBPP and EvalPlus attribution and source terms are retained in the records and the
[MBPP+ license notice](../../records/curation/MBPPPlus-LICENSE.txt).

## Why are there so many development folders?

They record successive preparation and checking of the **same development set**:

| Folder name | What it contains |
| --- | --- |
| `development-small-batch-01` | Three problem records: Mbpp/555, Mbpp/77 and Mbpp/100 |
| `development-materials-batch-02` | Fifteen more complete problem records |
| `development-materials-mbpp429` | The separate Mbpp/429 record |
| `development-reference-*` | Earlier reference preparation and checks |
| Names ending in `validation`, `qualification` or `admission` | Evidence about checks and acceptance, not extra problems |
| `sources`, `image-materials` and `superseded` | Provenance, bound execution copies and earlier versions |

Mbpp/4 is the remaining standalone record. Use the links above rather than counting
folders or copies. Existing evidence paths are retained because manifests bind their
exact paths and bytes; this index does not relocate or rewrite the data.

[Back to the project](../../README.md) · [Completed development pilots](pilot.md).
