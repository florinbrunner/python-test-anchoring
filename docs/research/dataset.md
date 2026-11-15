# Development curation and exposure

T011 prepares 20 development tasks separate from the 100 held-out evaluation tasks.
This first increment proposes a reproducible selection rule and records its full
identifier order before inspecting new task bodies. It is not a completed dataset,
a human-approved sampling freeze, evidence of reference correctness or a research
result. The lead must review this rule before candidate inspection proceeds.

## Source and reproducible order

Use the official EvalPlus MBPP+ v0.2.0 compressed asset and verify its entire bytes
against `evaluator.provenance.asset_sha256` in the existing
[Mbpp/4 record](../../records/curation/mbpp-4-development.json). That retained
provenance gives the exact release, URL, digest, source notices and changes. On
November 7, 2026 the author verified the compressed asset and mechanically
extracted 378 unique task IDs without displaying any new task body. The supplied
proposal remains unchanged. MBPP source material is attributed to Austin et al.;
EvalPlus to Liu et al. Preserve underlying MBPP CC-BY-4.0 attribution and the
retained [release Apache-2.0 notice](../../records/curation/MBPPPlus-LICENSE.txt).

The [candidate order](../../records/curation/development-v1/candidate-order.json)
contains identifiers only, not bulk dataset code, assertions or model outputs.
Rank each previously unexposed task by SHA256 of the exact UTF-8 text
`development-v1:42:` followed by its canonical task ID, breaking ties by task ID.
This makes order independent of source-file ordering and Python RNG versions.
The fixed rank label is a pre-inspection design choice, not a model seed or a
claim that the eventual feasible sample represents all Python functions.

Retain the already reviewed Mbpp/4 as one collection task; this is an explicit
legacy exception selected during T001. Mbpp/2 and Mbpp/3 were inspected then,
and Mbpp/601 appeared during the license audit. All four remain permanently
excluded from evaluation. The remaining identifier order excludes those four.
Merely enumerating an ID does not expose its specification or code; displaying or
semantically inspecting its body does, even if the candidate is later rejected.

## Proposed category and feasibility rules

The four designated-defect categories from the proposal are arithmetic, boundary,
collection and conditional. The proposed development balance is five tasks per
category, counting Mbpp/4 toward collection. This balance is a new operational
sampling choice, not a claim that the proposal specified equal development counts.
The lead reviews it before use; it does not alter the primary analysis or 20/100
split. Category describes the designated source change, not measured model errors:

| Category | Definition |
| --- | --- |
| Arithmetic | Incorrect arithmetic operator or operand in an otherwise unchanged computation. |
| Boundary | Incorrect endpoint, index, slice limit or strict/inclusive boundary. |
| Collection | Incorrect multiplicity, membership, ordering or collection transformation. |
| Conditional | Incorrect non-boundary logical predicate or branch choice. |

For overlapping descriptions, use boundary before conditional for comparison
endpoints, and collection before arithmetic when the designated mechanism changes
multiplicity or ordering. Otherwise record the ambiguity and reject until resolved;
do not choose labels to meet quotas. Retain one compile-valid designated defect
with a clear independent in-domain witness. Do not introduce defects until the
specification/reference review stage is complete. A passing model test or failure
rate is never a selection criterion.

Traverse the frozen order sequentially, inspecting only the next candidate, and
stop immediately when all four category quotas fill. Leave the remaining suffix
uninspected so it can remain eligible for later evaluation selection.
Before moving on, append its disposition to
[decisions.json](../../records/curation/development-v1/decisions.json), including
ID, retain/reject, category or null for unresolved classification, and a concrete
reason. Retain requires a deterministic function, explicit input/output domain,
clear source contract, feasible isolated reference validation and a single-category
witness plan. Reject unresolved ambiguity, unavailable rights/dependencies,
incompatible isolation or an already full category; keep the reason and exposure.
Do not silently skip, reshuffle or substitute tasks. If a retained candidate later
fails validation, stop and obtain a dated lead-reviewed amendment preserving the
original record; this first implementation does not support silent replacement.
Stop before another inspection would leave fewer than 100 unexposed source IDs.
If that limit is reached before all quotas fill, report selection infeasibility
without inspecting the reserved suffix. This minimum pool does not guarantee
100 feasible evaluation tasks. The selector returns no next candidate once the
roster is complete or only 100 candidates remain uninspected, and refuses surplus
decisions or decisions consuming that reserve. If a body was nevertheless observed, stop and record that exposure in a
dated lead-reviewed amendment; do not delete or conceal it to restore eligibility.

Every inspected candidate, including rejected ones, enters development exposure.
T012 must union this ledger with the four legacy exposures and all other project
exposure records before any held-out selection. A task need not be one of the final
20 to be excluded. No held-out bodies or model outcomes are read during selection.

## Review, validation and freeze gates

The [selection module](../../src/test_anchoring/data/development.py) validates an
ordered decision prefix, category quotas, rejected-task exposure and evaluation
exclusion. It refuses to finalize a partial roster or fewer than 20 distinct
approved development records. It does not authenticate human authorship, provide
a concurrent writer/lease, validate an arbitrary order's provenance, execute code
or grant a research-run permission. Callers must regenerate and compare the order
from the verified source IDs and preserve the durable ledger before advancing.
The checked-in proposed order and this rule need exact-head lead acceptance first.

Each retained task still needs its versioned public/evaluator record, source
provenance, explicit domain predicate and meaningful boundary tests, retained
reference/base/plus validation through verified isolation, independent witness,
and two distinct content-bound human verdicts verified by the lead. Displayed
implementation comments/docstrings are removed. Generation receives only the
existing public allowlist; reference source, upstream assertions, witnesses,
review labels, ledger reasons and results remain evaluator-only. No host execution
of stored research Python is permitted, including collection.

Only Mbpp/4 has those completed reviews and retained technical validation today.
The decision ledger for new candidates is empty. Nineteen further reviewed tasks,
any required domain extensions and isolated evidence remain outstanding. The
current contract supports only `integer_list_top_n_v1`; do not label unsupported
families ready merely because their records look plausible. A complete T011 freeze
must pin all 20 material versions, category assignments, exposure and rejection
history, source identity and the two-human evidence for each. T013 separately owns
full protocol/run freeze. Missing data or human review is a blocker, not approval.

Codex prepared this rule and inert selection tooling. Tests exercise refusal and
selection bookkeeping with synthetic metadata, not research execution or empirical
findings. Humans must understand their scientific and coursework contributions.
