# All-feedback secondary methods and prompts

## Status and dated amendment

On November 7, 2026, T009 specifies `all-feedback-v1` in
[secondary.json](../../config/secondary.json), the
[standard instructions](../../prompts/standard-v1.json) and the
[offline preparation check](../../prompts/secondary.py). Lead acceptance and merge
freeze this method and wording before affected outputs. This is a method freeze,
not an executed experiment or a claim that actual materials fit the model. The
preparation tests use invented inert text and synthetic tokenizers. No held-out
task content, model output or actual tokenizer was inspected for this change.

The November 6 instruction to address all feedback remains in force. Primary A–D,
the primary A–B decision rule, 20 development tasks and 100 disjoint evaluation
tasks remain unchanged. The earlier engineering instruction record described any
implementation as belonging to the target interface. The versioned wording now
describes supplemental code or prose, so unrelated and neutral controls receive
accurate framing. T013 must freeze this one authoritative instruction record for
both T014 primary generation and the secondary panel: inject it into primary
`make_manifest` as well as secondary preparation. C/D alone append the unchanged
critical instruction. This records a pre-output wording amendment, not permission
to reuse pilot or other outputs made under different wording. No T014 output
exists at this amendment; the old engineering prompt is not the evaluation freeze.
Before any affected output, the same November 7 amendment also adds the full
restricted-pytest grammar appendix to these shared instruction bytes. It follows
the [approved permitted-suite decision](../../config/sandbox/permitted-suite-decision.json),
the [static admission contract](../operations/sandbox.md#candidate-static-admission-contract)
and its [current source](../../src/test_anchoring/execution/permitted.py), version
`restricted-pytest-v1-candidate`. The initial T009 head had a shorter format summary;
no output under that head is reusable under this expanded record. This correction
used only source inspection and authored parse-only fixtures; no research output
or held-out task content was exposed. Changing a synthetic test tokenizer to
accommodate the longer appendix supplies no evidence of actual model feasibility.

T012 must supply the actual panel, independent two-human B1/B2 validation, complete
donor texts and assignments, and the exclusion/replacement log. T027 must connect
the secondary preparation contract to runtime admission and raw-output reuse.
T013 must freeze actual tokenizer/model revisions, chat template, environment,
exact rendered requests and token IDs, both-order feasibility, request schedule,
scoring and approved budget before outputs. None of those stages is complete here.
No model download, GPU job, authorization or human signature follows from this file.

## Separate panel generation under the primary-first amendment

The [November 24 amendment](amendments.md#primary-first-held-out-generation--november-24-2026)
permanently excludes the deadline-priority primary run's outputs from panel
reuse. The exact-reuse counts below describe the earlier design. A prospective
panel uses its own A/B comparator runs, with up to 72 additional calls relative
to that design and 252 panel cells total. Freeze the actual eligible task and
donor versions, zero-residual tokenizer matches, balanced order, exact comparator
identities, seeds and all provenance before the first panel output. Keep separate
run and response identities. Human eligibility and donor judgments, isolation,
blind preparation and separate compute authorization still apply.

The separately authorized `all-feedback-v1` manifest version 2 schedules all
252 cells with fresh generation, including A and B1 for each task and seed.
It uses a distinct run ID and carries no primary response or reuse mappings.
Its `primary_exclusion` reference pins the original run ID, exclusion path and
file SHA-256, and the original primary generation authorization SHA-256.
Retain the original primary manifest and authorization as pre-output evidence
without granting access to its results. The original authorization binds
`config/freeze/primary-panel-reuse-exclusion.json`, with exactly `version: 1`,
`evidence_type: primary_panel_reuse_exclusion`, `run_id`, and
`manifest_sha256` (the canonical full primary manifest digest). The panel
authorization binds the same exclusion. Before any panel call, all 72 A/B
inputs must match their frozen task, material, condition mapping, seed, exact
messages, rendered prompt, token identity, model and settings. Only inputs
are compared. The panel generates and retains its own outputs under its own
request identities. The panel's generation authorization also pins separate
human eligibility and run approval at
`config/freeze/secondary/human-run-approval.json`. This version-1 evidence
record has `evidence_type: secondary_human_run_approval`, the panel manifest
file SHA-256 as `manifest_sha256`, and affirmative `human_validation_complete`
and `run_approved` fields. The lead verifies the underlying panel judgments
and run decision before publication. Legacy version-1 reuse refuses a source
with the primary exclusion, even when all prompt and model identities match.

## Panel and deterministic preparation

Use 12 tasks from the fixed 100-task evaluation roster, three per registered defect
category. B1 is each task's original designated defect. B2 must have a genuinely
different, independently validated faulty rule under the same public interface and
domain; its independent witness and reference stay evaluator-only. Different bytes
alone do not establish a different defect. The two reviewers must establish both
defects and the intended distinction before eligibility. Eligibility also requires
two full implementations, both controls at both doses, and both block orders to
fit and match under the actual tokenizer. Generation results, detection scores
and audit labels never enter selection.

Before selection, freeze the candidate roster, category labels, material versions,
donor candidate texts and semantic exclusions. Sort category labels and task IDs
by Unicode code-point order, with task IDs treated as opaque strings. Within each
category, take the first three feasible tasks. Record every rejected candidate and
the specific pre-output reason. A replacement is the next feasible candidate in
that same category order; recompute panel ranks and assignments before freezing.
If fewer than three remain in any category, stop and report infeasibility. Do not
reduce the panel or drop the two-implementation comparison. Once any panel output
exists, there is no outcome-driven replacement; a change needs a dated amendment
that retains the original population and outputs.

Unrelated donors are complete buggy Python listings from the separately approved
development material pool or independently reviewed authored donor pool. They
must not reveal the target algorithm, public interface, domain-specific edge-case
answer, reference, witness or hidden test. Neutral candidates are reviewed prose
without code, task-solving guidance or correctness cues. Neither donor pool may
come from held-out evaluator material. T012 records origin, permitted reuse,
content hashes and the human suitability decision outside the generation payload.
The preparation code can reject extra fields; it cannot establish semantic
unrelatedness or human approval from a string.

Freeze a finite candidate inventory with stable unique IDs before matching. Any
padding is part of a fully reviewed candidate text with its own ID, not a runtime
padding operation. Do not edit, truncate, regenerate or adapt it after assignment.
Enumerate distinct unrelated candidate pairs `(u1, u2)` lexicographically by IDs,
then distinct neutral pairs `(n1, n2)` the same way. Choose the first complete
assignment passing preparation for all three seeds, which exercises both orders.
Reuse the identical first canonical donor body at the one-block dose; this avoids
changing both donor texts when increasing dose. Donor reuse across tasks is allowed
and reported, so one task's feasibility does not change another's candidate pool.
Every candidate is actually rendered and tokenized; neither character counts nor
an assumption of one token per padding unit or monotone token growth is valid.
Exhausted matching is an exclusion, not permission for approximate matching. T012
preserves the full inventory, candidate ordering and unsuccessful matching evidence
so the finite choice can be replayed without outputs. T013 rechecks all assignments
with the actual frozen tokenizer; if this needs new material, return to T012 and
refreeze before any panel output.

## Conditions, framing and order

| Condition | Context |
| --- | --- |
| A | Specification and interface only; exact original A request |
| B1 | One relevant buggy implementation; exact original B request |
| U1 | One unrelated buggy listing, matched to B1 |
| N1 | One neutral prose body, matched to B1 |
| B2-context | Two alternative buggy implementations B1 and B2 |
| U2 | Two unrelated buggy listings, matched by canonical B1/B2 slot |
| N2 | Two neutral prose bodies, matched by canonical B1/B2 slot |

Each request is one fresh system/user exchange using the same standard instruction
bytes. No condition, correctness, donor or defect labels appear in the model's
messages. The public user bundle has exactly task ID, split, specification, entry
point, signature, imports, domain and output. The optional `implementation` field
contains supplemental text. Its name is retained for byte compatibility with the
primary renderer. Category, material provenance, reviewer records, witnesses,
references, hidden tests and execution feedback stay outside the bundle. Unknown
fields, including nested fields, are rejected before any tokenizer call.

Single-block conditions use the full body without added labels, preserving the
primary B rendering. Each double-block condition uses these exact separators,
with one blank line between blocks and no newline added after the second end label:

```text
<<<CONTEXT BLOCK 1>>>
{full body for displayed slot 1}
<<<END CONTEXT BLOCK 1>>>

<<<CONTEXT BLOCK 2>>>
{full body for displayed slot 2}
<<<END CONTEXT BLOCK 2>>>
```

These are alternative contexts, not duplicate definitions to execute. Tests import
the same neutral `implementation` module in every condition. Bodies containing
reserved separators are rejected. Block structure means the same number, labels,
separators and slot ordering at a dose; it does not mean forcing prose to imitate
Python statements. No source body is executed, repaired or shortened in preparation.

Assign zero-based category indexes in sorted order and task ranks within category.
For seeds 11, 22 and 33, use seed indexes 0, 1 and 2. Reverse the canonical B1/B2
order exactly when `(category_index + category_rank + seed_index) % 2 == 1`.
Apply that same permutation to U2 and N2. Across 36 task-seed pairs this gives
18 of each order; each task has both orders, with 2/1 rather than an impossible
equal split over three seeds. Each nine-cell category has a 5/4 split, alternating
which order is more common. Order therefore varies across seeds as well as tasks.
T012/T013 store the realized orders before outputs.

## Exact matching and request identity

`prepare_task` accepts only the public bundle and six lists of full context bodies,
plus purpose, frozen panel position, seed and a tokenizer implementing `render`
and `encode` as in primary preparation. It returns seven per-task/seed prompt
records, not a runtime manifest. It validates every supplied field before rendering
and keeps the standard system instruction identical across all seven conditions.
For each dose, control blocks must match the corresponding relevant block's exact
isolated token count, including displayed delimiters at the two-block dose. These
`isolated_block_tokens` are slot-balance diagnostics, not additive contributions to
the on-wire prompt. The authoritative exposure count is the fully rendered chat
count, which must also match, including JSON escaping, system text, chat template,
special tokens and generation prefix. Both checks are enforced because equal
whole-prompt lengths can hide unequal slots, and isolated equality does not imply
equality at embedding boundaries. Residual differences must be zero; a failed
check returns no prepared task. T013 uses the actual frozen tokenizer and records
exact token IDs and rendered bytes, not character counts or these tests' synthetic
counts. Its driver must not add special tokens twice.

Every prompt must fit 4,096 input tokens plus 4,096 output tokens within 8,192.
An overlong condition fails preparation. Never silently truncate, reduce the output
budget, omit a condition or shorten a relevant implementation. If the fixed
selection/replacement procedure cannot produce the complete balanced panel, report
the concrete feasibility failure for a reviewed secondary-only amendment before
outputs; primary settings remain unchanged.

The primary model and settings remain temperature 0.7, top-p 0.95 and seeds 11, 22
and 33. Twelve × 7 × 3 gives 252 cells: 72 exact A/B reuses and 180 additional
generations, at most 737,280 additional output tokens. This is a planning count,
not compute approval or a measured runtime estimate. `require_exact_reuse` checks
task, seed, complete messages, rendered prompt bytes/hash, exact token IDs/count,
model/tokenizer revisions, chat template, environment and settings. B maps only to
B1 and A only to A. T027 additionally verifies immutable original completion
receipts, maps each reused cell once, and keeps all 180 new calls explicit. Reuse
never fills an infrastructure failure with a new call. A different prompt or
model/settings/seed identity is not reusable; stop for the lead's pre-output plan
reconciliation rather than silently adding calls.

The restricted pytest contract stays identical across conditions: at most ten
collected cases, ordinary test functions/assertions and optional literal
parameterization, the canonical import, no fixtures/helpers/loops/reflection,
arbitrary imports or module-level execution. The authoritative permitted grammar
and sandbox remain unchanged. The common instruction appendix gives the complete
primitive scalar/container definition, fixed builtin and exception lists, exact
identifier/reserved-name rules, expression/statement subset, annotation/signature
restrictions, literal row arities and the narrow raises/approx forms, including
their prohibited keywords. T013 must bind this instruction record to the exact
grammar source, decision and evaluator image bytes in the final freeze. A changed
grammar requires a new reviewed pre-output amendment, not a silent wider subset.

Implementation eligibility remains separate from syntax admission. T012's existing
two-human task/defect review must establish manifest-pinned, deterministic curated
implementations whose inputs and outputs stay within the documented primitive
types and containers. Review excludes framework access, input-induced eval/exec,
imports, callbacks/reflection and capability-bearing non-primitive outputs. The
public interface must pass the source's `validate_public_functions` name rules,
including exclusions for test names, pytest hooks, collection/xunit controls and
reserved builtins/exceptions. A prompt, parser result or source hash cannot supply
these human eligibility checks. T013 retains the decision's exposure history and
records any later affected request IDs; prior fixed engineering fixtures are not
research generations. No examples, references or execution feedback enter
generation. Retain raw outputs and all planned denominators, including empty,
malformed or reference-failing suites. Preparation never repairs a generated suite,
resamples a weak output or runs stored Python on the host.

## Fixed secondary contrasts and interpretation

For each condition, report B1 detection as a fixed endpoint across all tasks/seeds.
Report B2 detection separately, then the equal-weight mean of B1 and B2 within each
task. These endpoints use the same validity and infrastructure distinctions as
primary scoring. They do not redefine its designated B1 endpoint. Average the
three fixed seeds within task, weight tasks equally, and resample tasks with all
their paired conditions and seeds retained. Use the registered 10,000 bootstrap
resamples, seed 42 and 95% confidence level; report unresolved infrastructure and
complete denominators instead of dropping missing or unfavorable cells.

For each endpoint, report signed detection differences B1 − A, B1 − U1, B1 − N1,
B2-context − U2 and B2-context − N2. Report the two differences in differences
`(B2-context − B1) − (U2 − U1)` and `(B2-context − B1) − (N2 − N1)`.
Positive values mean higher detection under the first named comparison. These
seven prespecified comparisons and all three endpoints are secondary, descriptive
estimates with intervals; they do not use or modify the primary decision rule.
One-to-two changes amount and defect diversity, so it is not a pure token-length
intervention. Neutral prose may also have semantic effects. Neither control nor
detection loss alone establishes anchoring.

Direct assertion evidence follows the separate
[assertion audit](assertion-audit.md): an in-domain expected value/exception must
contradict the independently checked specification/reference, agree with exposed
faulty behavior, exercise the defect and map to an identifiable faulty rule.
Two humans annotate independently with an ambiguous category and adjudication.
Preserve invalid outputs and full suite denominators, the frozen random sample
and candidate screening, and representative counterexamples. Passing buggy/failing
reference remains a screen. Assertion extraction never repairs or rescores a
primary suite. An optional later length-dose excerpt extension cannot displace
the required two-implementation panel.
