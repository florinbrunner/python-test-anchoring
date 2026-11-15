# Second reference-preparation increment, November 7, 2026

This continues the unchanged rule frozen at commit
`0d7110bdc50745a37dc56d6afef211a10c1fbf62`. The first four packets and the
[first preparation account](progress.md) remain unchanged. The lead found no
preparation blocker in those packets and registered T032 / Issue #99 for their
separate isolated reference-validation evidence. That task does not validate the
new packets automatically, nor authorize this author to change runner scope.

The next four bodies were inspected in exact prefix order. Each disposition was
recorded before inspecting the next body. No ninth body has been inspected.

| ID | Disposition | Category plan | Original cases | Proposed in-domain cases | Record |
| --- | --- | --- | --- | --- | --- |
| Mbpp/429 | Provisional retain | Collection | 116 | 114 after reviewed tuple reconstruction | [Elementwise bitwise AND](candidates/mbpp-429-reference-review.json) |
| Mbpp/57 | Provisional retain | Collection | 105 | 105 | [Largest digit arrangement](candidates/mbpp-57-reference-review.json) |
| Mbpp/226 | Provisional retain | Boundary | 107 | 107 | [Even-index characters](candidates/mbpp-226-reference-review.json) |
| Mbpp/773 | Reject | Unresolved | 105 | No curated domain approved | [Substring/regex ambiguity](candidates/mbpp-773-rejection.json) |

Mbpp/429's JSON arrays represent tuple arguments under its upstream contract.
Do not mistake those arrays for proof of runtime tuple inputs. The packet requires
an explicit reviewed reconstruction of the two top-level arguments inside verified
isolation, preserving equal lengths, exact output tuple type and element types.
Two original cases contain Boolean elements outside the proposed integer domain;
they remain retained and must be reported separately. The proposed XOR/arithmetic
identity oracle requires independent review. No tuple witness transport or domain
support is claimed implemented by this increment.

Mbpp/57 sorts its input in place. Its proposed specification explicitly permits
reordering; a later validator must not incorrectly impose non-mutation or compute
its oracle from post-call mutated input. The nonempty, at-most-100-digit restriction
is explicit and pending human approval; all original cases satisfy it, and no empty
case was dropped. A frequency/place-value oracle avoids relying on the same string
conversion and in-place sorting as the reference.

Mbpp/226 uses zero-based Python Unicode code-point indexes. Empty and singleton
strings are valid; byte indexing or grapheme-cluster assumptions are not equivalent.
It needs exact string-output checks and independently reviewed position controls.

Mbpp/773 is rejected before a defect is introduced: the original prose says
substring, while the reference treats the argument as a regex. The original simple
literal examples do not resolve metacharacters. No reviewed independent clarification
establishes the intended broader semantics. Its source and all 105 original cases
remain retained, and the rejected ID is permanently development-exposed. Do not
rewrite the task from its reference alone or restore held-out eligibility.

Across both increments, eight inspected IDs retain 871 original cases. Seven
provisionally retained new candidates have 766 original cases, including six
Boolean-containing cases outside the proposed domains, leaving 760 proposed-domain
cases; the rejected candidate has 105 cases without an approved curated domain.
These are metadata counts, not execution outcomes. The ledger currently has one
arithmetic, two boundary, and one conditional new candidate plus three collection
new candidates; legacy Mbpp/4 makes four collection slots. Twelve provisional slots
remain, and nineteen new tasks still need final validation and approvals before T011
can complete. The 100-ID evaluation reserve is intact. All eight inspected IDs,
including Mbpp/773, must be excluded from later evaluation alongside legacy exposure.

All source references were AST-parsed/compiled only. No stored source was executed,
no new defect or defect witness introduced, and no human review inferred. Every new
reference-stage packet is inactive with empty review/execution evidence. Two real
human specification/reference verdicts with actual isolated evidence precede defect
introduction; any later retained-candidate failure requires a dated reviewed
amendment. Additional runtime registration/validation must use separately reviewed
scope and verified isolation, without a host fallback or automatic retry.

Next: lead reviews the new contracts, reconstruction/domain clarifications and
bounded validation plans; coordinate their isolated reference evidence separately
from T032's existing four-candidate scope. Author preparation may continue at the
next frozen ID, preserving the ledger and reserved suffix. Keep November 19 readiness
and November 26 recovery targets visible. No model result, GPU launch, infrastructure
change or coursework submission occurred. Codex authored this preparation; preserve
Austin et al./Liu et al. attribution, underlying CC-BY-4.0 terms and the retained
MBPP+ release Apache-2.0 notice.
