# Development curation and exposure

T011 prepares 20 development tasks separate from the 100 held-out evaluation tasks.
The provisional roster now contains all 20 slots under the unchanged selection rule
frozen at commit `0d7110bdc50745a37dc56d6afef211a10c1fbf62`. This is preparation,
not a completed dataset, evidence of reference correctness, a human-approved
material freeze or a research result. Actual human scientific reviews remain separate.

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
The lead accepted this rule before inspection; it does not alter the primary
analysis or 20/100 split. Category describes the designated source change, not measured model errors:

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
The order and selection rule retain their accepted frozen bytes, including the
order file's historical proposal-status label. This acceptance covers the selection
procedure, not the scientific correctness of the resulting tasks.

Each retained task still needs its versioned public/evaluator record, source
provenance, explicit domain predicate and meaningful boundary tests, retained
reference/base/plus validation through verified isolation, independent witness,
and two distinct content-bound human verdicts verified by the lead. Displayed
implementation comments/docstrings are removed. Generation receives only the
existing public allowlist; reference source, upstream assertions, witnesses,
review labels, ledger reasons and results remain evaluator-only. No host execution
of stored research Python is permitted, including collection.

As of November 15, 2026, the frozen prefix has 26 dispositions: 19 new provisional
retains and seven rejects. Legacy Mbpp/4 supplies the twentieth roster slot.
All four category quotas are full, so `inspect_progress` returns no next candidate
and inspection stopped immediately. The remaining 349 candidate IDs have not been
inspected in this selection pass; the 100-ID reserve remains intact. The exposure
union contains 30 IDs: all 26 inspected candidates and the four legacy exposures.
T012 must still reconcile other project exposure before held-out selection.

| Category | Provisional roster, including legacy Mbpp/4 | Slots |
| --- | --- | --- |
| Arithmetic | Mbpp/555, Mbpp/308, Mbpp/608, Mbpp/282, Mbpp/389 | 5 |
| Boundary | Mbpp/100, Mbpp/226, Mbpp/11, Mbpp/239, Mbpp/797 | 5 |
| Collection | Mbpp/4, Mbpp/567, Mbpp/429, Mbpp/57, Mbpp/732 | 5 |
| Conditional | Mbpp/77, Mbpp/554, Mbpp/284, Mbpp/751, Mbpp/807 | 5 |

The November 15 continuation filled nine remaining slots after 15 sequential
inspections. Each exact source packet and dated disposition was committed before
the next body was read. The six new rejects remain permanently exposed: Mbpp/84
and Mbpp/86 have full arithmetic categories; Mbpp/626 has a full boundary category;
Mbpp/579 has a full collection category and unresolved set-derived output order;
Mbpp/247 has an empty-string source/domain mismatch; Mbpp/558 has unresolved
unequal-width digit alignment. The earlier Mbpp/773 rejection is unchanged.
No retained candidate, including deferred Mbpp/429, was replaced or relabeled.

All 2799 original base/plus cases from the 26 inspected packets are preserved in
original order and types. The 19 new retained packets contain 1986 originals;
14 are explicitly outside their proposed domains, leaving 1972 proposed-domain
cases. Rejected packets retain 813 originals without an approved curated-domain
denominator. The nine November 15 retains add 903 originals, including seven
Boolean cases outside their proposed exact-integer domains. These are metadata
counts, not execution outcomes or approved domain choices.

Only Mbpp/4 has completed human reviews and final task material. All 19 new retained
packets have empty human-review arrays and `approval: false`. Nine earlier packets
link retained isolated reference evidence; Mbpp/429 remains deferred. The nine new
packets have empty execution-evidence arrays and were inspected only as inert text:
no reference parsing, compilation, import, collection or execution occurred in this
continuation. Separately reviewed engineering preparation in
[PR #167](https://github.com/florinbrunner/python-test-anchoring/pull/167)
now provides nine inactive plans preserving all 903 originals, with 69 separate
controls and 143 serial requests. Their independent checks specify subtraction
binary64/type/signed-zero semantics and universal equality's bounded built-in domain.
Lucas recursion retains a concrete resource-qualification gate; sufficiency under
the unchanged sandbox is unmeasured. These plans supply no observed execution
results or human verdicts. Proposed domains still require human scientific assessment.

T011 remains incomplete. All 19 new retained tasks still need reference review by
two distinct humans, any missing isolated reference evidence, final task records,
and later designated-defect/witness preparation and validation. No actual defect
or defect witness was introduced for the nine November 15 packets.

As of November 16, 2026, the [domain registry](../../src/test_anchoring/data/domains.py)
implements 20 families: legacy `integer_list_top_n_v1`, the ten earlier retained
proposals and all nine November 15 additions. Reviewed engineering work
in [PR #157](https://github.com/florinbrunner/python-test-anchoring/pull/157)
registered Mbpp/608, Mbpp/282, Mbpp/389, Mbpp/239, Mbpp/797, Mbpp/732,
Mbpp/751 and Mbpp/807, with their output checks and bounded witness transport.
[PR #166](https://github.com/florinbrunner/python-test-anchoring/pull/166)
adds Mbpp/284's nested-value domain and witness support, with explicit depth,
node-occurrence, `None`, cycle and shared-subtree conventions.
These registrations do not validate the retained references, approve their proposed
domains scientifically or resolve Mbpp/429's separate oracle-before-use gate.
The nine new packets still have no isolated reference evidence, and all 19 new
retained tasks still need two actual human reference verdicts. A reference packet
or registered predicate supplies no execution authority. A complete T011 material
freeze must pin all 20 versions, category assignments, exposure/rejection history, source
identity and two-human evidence. T013 separately owns the protocol/run freeze.

Aarnav's earlier Codex preparation and retained evidence links are preserved.
Florin owns the November 15 engineering continuation; Aarnav remains the human
scientific owner. Codex prepared the new static packets and this progress account.
Austin et al./Liu et al. source attribution and the source licenses remain intact.
Codex also prepared the rule and inert selection tooling. Tests exercise refusal and
selection bookkeeping with synthetic metadata, not research execution or empirical
findings. Humans must understand their scientific and coursework contributions.
