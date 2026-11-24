# Dataset

**Start with the problem records below.** The study uses 20 development problems
and a separate 100-problem evaluation set from EvalPlus MBPP+.
The 12 provisional secondary-panel targets are a subset of those 100, not another dataset.
A problem being present here does not mean its scientific acceptance is complete.

## Evaluation: 100 problems

The evaluation packet is in [PR #207](https://github.com/florinbrunner/python-test-anchoring/pull/207), pending integration into `main`.
These links pin the inspected November 23 version so you can browse it now:

- **[Open all 100 problem files](https://github.com/florinbrunner/python-test-anchoring/tree/ae3411575d760fbba8334c30c9c114acc27b1eb4/records/curation/evaluation-v1/candidates)**.
- [Open the ordered index and material bindings](https://github.com/florinbrunner/python-test-anchoring/blob/ae3411575d760fbba8334c30c9c114acc27b1eb4/records/curation/evaluation-v1/materials-v1.json).
- **[Open the current Mbpp/116 v2 replacement](https://github.com/florinbrunner/python-test-anchoring/blob/ae3411575d760fbba8334c30c9c114acc27b1eb4/records/curation/evaluation-v1/mbpp-116-repair/primary-v2.json)**. This separate record supersedes its v1 reference for the proposed current packet; the original index and v1 files remain historical evidence. [Repair explanation](https://github.com/florinbrunner/python-test-anchoring/blob/ae3411575d760fbba8334c30c9c114acc27b1eb4/records/curation/evaluation-v1/mbpp-116-repair/README.md).
- [Open the 12 provisional secondary-panel targets](https://github.com/florinbrunner/python-test-anchoring/blob/ae3411575d760fbba8334c30c9c114acc27b1eb4/records/secondary-panel/evaluation-v1/panel-v1.json), with the [current Mbpp/116 v2 panel record](https://github.com/florinbrunner/python-test-anchoring/blob/ae3411575d760fbba8334c30c9c114acc27b1eb4/records/curation/evaluation-v1/mbpp-116-repair/panel-v2.json) replacing that task's v1 panel material.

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
from the held-out evaluation. Some acceptance and qualification work remains;
this index grants no run authority. Mbpp/429 retains its separate oracle-before-use gate.
Material acceptance follows the explicitly frozen methodology. Under the
[automated-validation amendment](amendments.md#automated-scientific-validation--november-24-2026),
complete automated qualification and agent assessments replace mandatory human reviews.
Historical human-review/quarantine policies and authentic verdicts stay intact;
preparation alone still does not authorize generation or final analysis.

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
