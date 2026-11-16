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
first contract's `integer_list_top_n_v1` predicate retains its original behavior.
The finite registry below extends the boundary for already exposed development
proposals; each additional family still needs its own complete, reviewed record.

## Finite development domains and witness transport

[domains.py](../../src/test_anchoring/data/domains.py) registers only the following
families. Input predicates inspect values, arity and exact types; they do not check
whether a result is scientifically correct. Output predicates enforce result types,
not ordering, non-mutation or reference correctness. Unknown or malformed domain
IDs fail closed. Except for the preserved legacy predicate's container acceptance,
listed containers and primitive values require exact Python types.

The engineering inputs are the already exposed public proposals at retained T011
head `88410065b75f5a89703b6a9e9841646299bf21d6`, in
[`development-v1/candidates`](https://github.com/florinbrunner/python-test-anchoring/tree/88410065b75f5a89703b6a9e9841646299bf21d6/records/curation/development-v1/candidates).
The table identifies each `mbpp-N-reference-review.json` public proposal. Membership
was bounded by the retained proposed implementation registries for the first
reference batch, batch 02 and batch 03. No evaluation bodies, new candidates or
reference outcomes supplied predicate semantics. The first four added IDs retain
T011's proposed names; the remaining six name the corresponding exposed proposals.

| Predicate ID | Proposal | Accepted runtime arguments | Output type |
| --- | --- | --- | --- |
| `integer_list_top_n_v1` | Existing Mbpp/4 record | Integer list and integer `n`, with `0 < n < len(nums)`; excludes Boolean values | Integer list |
| `natural_cubes_difference_v1` | Mbpp/555 | One integer `n >= 0`, without a mathematical upper bound | Integer |
| `integer_divisible_by_11_v1` | Mbpp/77 | One integer, including zero and negatives | Boolean |
| `next_palindrome_v1` | Mbpp/100 | One integer `0 <= n < 10**100` | Integer |
| `sorted_comparable_list_v1` | Mbpp/567 | One list of strings, or one list of integers and finite floats; includes empty, unsorted and mixed numeric lists | Boolean |
| `digit_list_maximum_v1` | Mbpp/57 | One list of 1–100 integer digits from 0 through 9 | Integer |
| `odd_values_string_v1` | Mbpp/226 | One string, including empty and Unicode strings | String |
| `bounded_pair_products_v1` | Mbpp/308 | Two lists of at most 100 Boolean, integer or finite float values with absolute value at most 1,000,000; integer or Boolean `N` with `0 <= N <= len(left)*len(right)` | List of integers or finite floats |
| `integer_tuple_and_v1` | Mbpp/429 | Two equal-length tuples of integers, including empty tuples and negative integers | Integer tuple |
| `odd_integer_list_v1` | Mbpp/554 | One integer list, including empty lists and duplicates | Integer list |
| `remove_first_last_character_v1` | Mbpp/11 | Nonempty string and a string containing exactly one Unicode code point | String |

T049 adds eight families from only the `public_proposal` fields at retained T011
head `ee370e7c2001350f28a997ff37d9a2e6f74e057c`, in
[`development-v1/candidates`](https://github.com/florinbrunner/python-test-anchoring/tree/ee370e7c2001350f28a997ff37d9a2e6f74e057c/records/curation/development-v1/candidates).
These proposed curated bounds remain subject to actual human review. Registration
is engineering preparation toward November 19 readiness and November 26 recovery;
it supplies no reference execution, scientific approval or final dataset record.

| Predicate ID | Proposal | Accepted runtime arguments | Output type |
| --- | --- | --- | --- |
| `bounded_bell_number_v1` | Mbpp/608 | One exact integer `0 <= n <= 108` | Integer |
| `bounded_pair_differences_v1` | Mbpp/282 | Two equal-length exact lists of 1–100 exact integers or finite floats, each with absolute value at most 1,000,000; excludes Boolean values | List of exact integers or finite floats |
| `bounded_lucas_number_v1` | Mbpp/389 | One exact integer `0 <= n <= 33` | Integer |
| `bounded_doubling_sequences_v1` | Mbpp/239 | Two exact integers, each from 1 through 202 | Integer |
| `bounded_odd_interval_sum_v1` | Mbpp/797 | Two exact integers satisfying `0 <= l <= r <= 100001` | Integer |
| `bounded_special_character_replacement_v1` | Mbpp/732 | One exact string of at most 4,096 Unicode code points, including empty | String |
| `bounded_integer_min_heap_v1` | Mbpp/751 | One exact list of at most 100 exact integers, each with absolute value at most 1,000,000; includes empty, duplicate and non-heap inputs | Boolean |
| `bounded_first_odd_integer_v1` | Mbpp/807 | One exact list of 1–100 exact integers, each with absolute value at most 1,000,000, containing at least one odd integer | Integer |

The eight additions reuse the unchanged plain-JSON witness transport and existing
output kinds. Input membership does not evaluate a reference or require a heap to
be valid. Numeric-list outputs require exact integer or finite-float elements,
excluding Boolean values; output checks do not establish positional correctness,
non-mutation, output length or a signed-zero scoring policy. In particular, the
input magnitude limit does not impose that same limit on a subtraction result.

T053 registers `bounded_builtin_equality_v1` for Mbpp/284 from only the
`public_proposal` at T011 PR #154 head `c8067b72ae285448147adc51d9fe99b177bce045`, in
[the pinned proposal packet](https://github.com/florinbrunner/python-test-anchoring/blob/c8067b72ae285448147adc51d9fe99b177bce045/records/curation/development-v1/candidates/mbpp-284-reference-review.json).
It accepts exactly two arguments: an exact list `list1` of at most 100 items and
an `element`. Every item in `list1` must have the same exact top-level built-in
type as `element`. An empty `list1` is allowed for any bounded element. Accepted
values contain only exact lists, strings, integers, finite floats, Booleans and
`None`; nested lists may mix those types. Strings have at most 4,096 Unicode code
points, and integer and float magnitudes are at most 1,000,000. Outputs are exact
Booleans. Membership checks types and bounds without evaluating equality or
calling a reference; it does not determine whether all items equal `element`.

Each argument root has depth 0. The `list1` container itself counts, so its items
start at depth 1; every list edge adds one level, and no node may exceed depth 8.
The list or tuple holding the two runtime arguments is a vector, outside both the
depth and node counts. Count every primitive and list occurrence across both
arguments toward one limit of 1,000 nodes, including empty lists and repeated
occurrences of the same object. Shared acyclic subtrees are allowed and counted
again on every visit. An active-path identity set rejects cycles; a shared subtree
that is no longer on the active path is not a cycle. Traversal checks depth and
the remaining budget before descending, and rejects a list whose children alone
would exceed that budget before iterating over them. Subclasses, custom objects,
tuples within either value, mappings, NaN and infinity fail closed without custom
equality, truthiness or coercion.

Only this family selects the domain-specific plain-JSON witness path that permits
`None` and these deeper trees. Encoding validates the complete argument pair
before copying or converting the argument vector to a JSON array; decoding
requires an exact array and validates it before copying. Only exact Boolean
witness outputs are accepted. Structural values, exact primitive types and signed
float zero survive a JSON roundtrip without mutating the source; alias identity
is outside the value contract and need not survive serialization. The existing
`_bounded_json` limits, tuple tags and legacy material identity are unchanged.

This registration supplies engineering preparation only, toward November 19
readiness and November 26 recovery. Source ownership was coordinated with stopped
PR #154 in [Issue #11](https://github.com/florinbrunner/python-test-anchoring/issues/11#issuecomment-6911549735).
T011 retains every source, proposal, exposure record and human verdict. Actual
two-human reviews, scientific domain adoption, isolated reference evidence, later
defect/witness validation and final records remain outstanding. Authored inert
boundary tests and stub records supply no scientific approval or run authority.

Boolean values never substitute for integers except in the explicitly proposed
Mbpp/308 input semantics. Mbpp/284 permits Booleans as their own exact type;
its top-level type rule distinguishes them from integers. Multiplication of the
Mbpp/308 inputs produces integer or float
results, so Boolean result elements are rejected. Unicode positions and character
length count Python code points, including the distinction between one code point
and a combining sequence. Mathematical input domains and witness transport bounds
are separate: registering a nonnegative integer domain does not promise executable
resource bounds for every integer in it.

Except for Mbpp/284's domain-specific path above, new witnesses use a JSON array
of at most three arguments. Each list or tuple has
at most 10,000 elements, strings have at most 10,000 code points, integers have at
most 4,096 magnitude bits and floats must be finite. Plain JSON witnesses permit
at most two list nesting levels; domain and output checks then reject unsupported
structure, primitives and containers. Nulls, dictionaries and implicit coercions
are rejected. These limits apply to new witness transport, not to the unchanged
legacy Mbpp/4 witness validation or its material identity.

Only `integer_tuple_and_v1` selects tuple reconstruction. Its stored witness arguments
are exactly two objects such as `[{"tuple": [1, -2]}, {"tuple": [3, 1]}]`, and each
stored output is an object such as `{"tuple": [1, 0]}`. The only key is `tuple`, and
its value must be a bounded array of exact integers. Untagged arrays cannot stand in
for runtime tuples; tags in other domains, unknown tags, extra keys, nested tags
and Boolean tuple elements are refused. The argument vector itself remains a JSON
array. No arbitrary recursive tuple conversion or stored-record normalization occurs.

`encode_witness(domain_id, value, arguments=True)` and
`decode_witness(domain_id, value, arguments=True)` prepare or recover the argument
vector; omit `arguments=True` for each output. `DataTask.in_domain` checks actual
runtime types, while its constructor decodes the evaluator-only witness before
checking the input domain and registered result types. Evaluator bundles preserve
the original encoding and digest; consumers must explicitly select the decoder
before using a tuple witness in separately authorized isolation. Generation bundles
never contain witness values, tags or reconstruction metadata.

New witness distinction compares primitive and container types as well as values, so
Python's `True == 1` and `1 == 1.0` do not erase a declared type distinction. Every
record still requires independent witness reasoning and two distinct, content-bound
human attestations before the generation gate opens. Inert regression fixtures
exercise all families, boundaries, type refusals and transport roundtrips. They do
not validate a reference or introduce an approved scientific defect. T011 retains
all candidate, source, exposure and human-review custody. This preparation changes
no retained proposal, legacy record, approval, scientific acceptance or run authority.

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
