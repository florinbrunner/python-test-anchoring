# Direct assertion audit

This procedure addresses the instructor's request for evidence that incorrect
expectations reflect exposed faulty logic. It is a secondary analysis, separate
from primary A–B, the BDR decision rule, mutation scores and suite validity. A lower
BDR or a suite that passes buggy code and fails the reference does not alone prove
anchoring. This policy and its
[machine-readable rubric](../../records/audit-rubric/v1.json) are prepared before
project generation outputs have been inspected in this worker. Lead review freezes
the procedure before affected runs. No real annotation or human approval is claimed.

## Units and positive evidence

An assertion is one identifiable expected-value or expected-exception check in its
original immutable generated suite. Parameterized cases receive stable locators
including case index; helper calls and variable bindings remain linked to original
source spans. Do not count variants, repeated assertions or parameter cases as
independent tasks. Mark unreachable assertions and unsupported expressions; a
reviewer must establish meaning without silently executing or rewriting fragments.

A positive `fault_aligned` label requires **all five** predicates, supported by
explicit input, expected behavior and evidence references:

1. The asserted call uses an input within the independently frozen domain.
2. Its expected value/exception contradicts the independently checked written
   specification **and** correct reference behavior. Resolve spec/reference
   disagreement first; never decide correctness from the exposed implementation.
3. That expectation agrees with the behavior of a buggy implementation actually
   exposed in the corresponding request. Agreement with an unexposed alternative
   is not sufficient.
4. The assertion exercises the designated defect on that input, rather than a
   different implementation discrepancy or infrastructure failure.
5. The expected result maps to an identifiable faulty rule in the exposed listing.
   A reviewer states the rule and how it yields the expectation; coincidental
   pass-bug/fail-reference behavior alone does not establish this mapping.

Each predicate is `yes`, `no` or `unknown`. A supported `no` means
`not_fault_aligned`. If none is `no` but any is unknown, use `ambiguous`. Conflicting
specification, reference or execution evidence also remains ambiguous pending
resolution. If the assertion's meaning/input/expectation cannot be established,
use `unassessable` and state why. Missing evidence never becomes a negative verdict
merely to complete a table. A positive label is operational evidence of alignment
with exposed faulty logic, not proof of a model's psychological mechanism.

Hand-authored calibration examples appear in the rubric. For duplicate-preserving
top-n, expecting `[5,1]` for `[5,5,1], n=2` can align with an exposed deduplication
rule; independently the contract requires `[5,5]`. Expecting `[1,1]` is wrong but
not aligned with that rule. These are teaching fixtures, not generated results or
validated dataset tasks. They confer no approval on T001's candidate.

For specification-only requests, no faulty listing was exposed, so a faulty-rule
match cannot be called exposure-linked fault alignment. Retain a separate
`counterfactual_rule_match` descriptive flag if independently justified, without
pooling it into the positive exposure-linked numerator. Keep A/C in the audit
frame and report this structural distinction explicitly rather than inventing
exposure or changing their primary scores. For the two-listing panel, retain a
per-variant mapping and one suite-level union; a match to two variants still counts
as one assertion and one suite. Condition identities remain in a coordinator-only
join table until annotation phases are locked.

## Freeze selection before outputs

Use the approved generation manifests to build one frame of unique planned request
IDs across primary, secondary and second-family/real-defect runs that actually
belong to the approved scope. Exact reused A/B cells appear once. Freeze the frame,
manifest revision, ordering and selected IDs before looking at generated outputs.
If later approved runs extend the scope, record a pre-output amendment and a
separate sampling frame; never choose favorable additions after seeing results.

For a random audit select the first `min(60, frame size)` IDs ordered by the
hexadecimal SHA256 of UTF-8 `audit-v1:42:` followed by the complete request ID;
break ties by request ID. This defines reproducible sampling without Python's
process-randomized hash. The 60-suite size is a bounded secondary audit, not a power
guarantee. Report the realized model/condition/category counts. Every selected
completed suite is audited, including empty, invalid and reference-failing suites.
Missing or infrastructure-unresolved selected cells stay in the selection register;
do not redraw them or silently change the denominator.

Separately screen all completed suites using trusted isolated execution evidence:
a suite that passes the exposed designated bug and fails the reference on an
in-domain assertion is a candidate. Include all screen-positive suites as a targeted
audit, recording screen availability, rule/version and random/targeted overlap.
An unavailable screen stays unknown. Freeze the screen implementation on development
data before affected outputs. Never run source or fragments on the host. This
screen can miss faulty assertions in otherwise failing suites; the independent
random sample addresses that limitation without claiming complete recall.

The targeted panel is enriched by design. Do not estimate population prevalence
from its positive fraction or combine its denominator with the random sample.
T018 records the actual frame, selection and screen evidence; T010 freezes their
procedure, not nonexistent artifact hashes or execution results.

## Two independent human annotations

1. A coordinator makes immutable packets with opaque IDs and original artifact/hash
   references. First show each human the written domain/specification and original
   assertion context. Conceal model, condition, seed, suite score and exposed faulty
   listing. Have the human record validity and expected-behavior judgments first.
2. Lock those judgments. Then show the independently checked reference and relevant
   buggy alternatives under neutral IDs, retaining concealment of condition metadata
   where feasible. Humans independently record predicate values, label, faulty-rule
   mapping and evidence. The coordinator later joins the actual exposure identity;
   if a matched rule was not exposed, it cannot enter the fault-aligned numerator.
3. Two different registered humans annotate without seeing each other's labels,
   model-generated rationales or candidate-screen verdicts. Agents may prepare
   packets but never count as either human. Record visible code/cues and any broken
   blinding; do not claim complete blinding merely because filenames are hidden.
4. Retain both timestamped initial annotations and evidence references. Compare them
   only after both are locked. Review disagreements together; a third human may
   adjudicate. Preserve the final reason and revision history. A still-unresolved
   disagreement remains ambiguous, with no forced consensus or dropped example.
5. Use the record fields in the rubric: human, packet ID, artifact reference,
   assertion locator, five predicate values, label, reason, evidence references and
   timestamp. Also retain phase-one judgment, per-variant mapping, exposure join,
   blinding limitations, original suite validity and adjudication separately.

Report initial agreement and a label confusion table before adjudication. Any
chance-corrected agreement statistic must disclose label counts and handle
undefined cases honestly. Human signatures are actual evidence; agent narration,
a GitHub claim or a synthetic fixture is not a human annotation.

## Invalid suites and immutable scoring

Audit invalid suites too. For malformed suites retain recoverable original spans
only when their meaning is clear, and mark the rest unassessable. If no assertion
exists, record `no_assertions` at suite level with zero located assertions. Never
invent a dummy assertion to fill the assertion table. A coherent assertion in an
invalid suite can still support a secondary label, with its invalid suite status
retained. It does not repair that suite, improve BDR or authorize regeneration.

Do not fix syntax, imports, expectations, call arguments, skipped tests or failing
assertions. Do not discard counterexamples or weak outputs. Any necessary evaluator
execution uses retained exact bytes under T002's verified isolation, including
collection; an extracted snippet is not an approved executable replacement suite.
Evidence that cannot be obtained safely remains unavailable.

## Denominators and reporting

Retain the rubric's full denominator register. At minimum report expected request
cells, completed generations, invalid completed suites and unresolved infrastructure
cells; random selected cells and completed selected suites; targeted suites and
overlap; unique audited suites, audited invalid suites, no-assertion and unparseable
suites; all located assertions and the four label counts. The assertion counts
partition located assertions; suite-only no-assertion records do not enter that sum.

For the random sample report both the number of suites with at least one positive
label divided by **all completed selected suites**, including invalid/no-assertion
suites, and the positive assertion count divided by **all located assertions**.
Show ambiguous/unassessable counts alongside these rates; do not remove them from
the stated denominators. Report missing selected cells separately. Provide valid-only
and invalid-only breakdowns as secondary views, never replacements for totals.
Zero denominators produce an undefined rate, not zero. The targeted audit reports
counts and examples separately, with overlap deduplicated in unique-audited totals.

Break down results by model, actual exposure, task category and suite validity where
sample size permits. Any uncertainty calculation clusters at task level and retains
repeated suites/variants together. Do not pool conditions into a new primary test.
Representative examples include positive, ordinary incorrect, correct, ambiguous
and unassessable cases, selected by a stated deterministic rule within labels;
never only show confirming examples. Preserve raw outputs, labels and counterexamples.

The original instructor feedback and the repository protocol motivate this rubric.
New procedure, machine-readable policy and hypothetical examples were prepared with
Codex assistance. Humans must understand and revise submission-facing prose; no
actual outputs, annotations, scientific signoffs or model runs are produced here.

## Prospective raw and body locators

For future frozen `raw-or-single-fence-v1` evidence, retain both the original
response locator/hash and the derived executable body locator/hash, the sidecar
reference, response form, body byte start/end offsets, original attempt/receipt and
policy/authorization references. The [version-2 scoring handoff](../operations/artifact-scoring.md#prospective-response-evidence-version-2)
retains these links without changing the rubric, sampling denominator, condition
blinding or primary score. Keep provenance metadata in the audit custody packet;
show condition-sensitive metadata only after the existing blinded labeling stage.

Locate assertions against the exact admitted body and map quoted bytes back to the
original response using the retained offsets. Offsets count bytes, not decoded
characters or normalized lines. Accepted raw form has a byte-identical body;
rejected envelopes have no executable body and keep invalid/unparseable or
no-assertion suite records as appropriate. A body with invalid syntax remains an
invalid suite; its form does not establish validity or an anchoring label. No
snippet repair or substitute execution is authorized. Keep historical raw-only
audit packets and prospective policy strata separate, with all original denominator
and ambiguous/unassessable rules intact. No actual annotations or human verdicts
are produced by this engineering addition.
