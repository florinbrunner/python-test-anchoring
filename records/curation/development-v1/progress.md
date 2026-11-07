# Reference-stage preparation, November 7, 2026

The lead froze the selection rule at commit
`0d7110bdc50745a37dc56d6afef211a10c1fbf62` in the dated
[PR #98 decision](https://github.com/florinbrunner/python-test-anchoring/pull/98).
The frozen policy/order files remain byte-identical. Their statements about the
empty ledger describe that freeze point; this record describes later preparation.

The first four candidate bodies were inspected in exact prefix order. Each
provisional retain disposition was appended before inspecting the next body.
No next candidate has been inspected. The 100-ID evaluation reserve is intact.
These are preparation candidates, not approved scientific tasks or a complete set.
All inspected IDs are excluded from evaluation even if later rejected.

| ID | Planned category | Original cases | Proposed in-domain cases | Reference packet |
| --- | --- | --- | --- | --- |
| Mbpp/555 | Arithmetic | 106 | 104 | [Sum of cubes minus sum](candidates/mbpp-555-reference-review.json) |
| Mbpp/77 | Conditional | 119 | 117 | [Divisibility by 11](candidates/mbpp-77-reference-review.json) |
| Mbpp/100 | Boundary | 105 | 105 | [Strict next palindrome](candidates/mbpp-100-reference-review.json) |
| Mbpp/567 | Collection | 108 | 108 | [Nondecreasing list predicate](candidates/mbpp-567-reference-review.json) |

The original parsed source records, including every base/plus input and assertion,
are retained next to the packets. All 438 original inputs remain present. Four
Boolean inputs across Mbpp/555 and Mbpp/77 fall outside the proposed exact-integer
domains; their positions/values and reasons are retained. They are not silently
removed or counted as model failures. The intended isolated validation will retain
all original reference outcomes and separate curated-domain versus upstream-only
cases. Mbpp/100's proposed 100-digit bound and Mbpp/567's explicit ascending and
comparable-element contract require human review; no domain restriction is treated
as approved merely because it is documented.

Source references were syntax-parsed/compiled only, never executed. The hand-derived
examples and mathematical/source accounts are not execution results. No designated
bug source or defect witness has been introduced for these four candidates. The
specification/reference stage, including verified isolated evidence and two real
human verdicts, must precede that step. Reference-stage packets are deliberately
not `DataTask` generation records; their `approval` fields are false, with empty
human-review and execution-evidence lists. They cannot activate generation.

Next action: lead reviews the explicit contracts and bounded isolated-validation
plans, coordinates narrowly scoped implementation/source registration and execution
through the existing verified runner, then two humans review the specification and
reference evidence. Domain predicates and any extra isolation tooling require their
own meaningful checks and reviewed scope; T011 does not authorize changes to runner
configuration or execution code outside its allowed paths. After that stage, prepare
and validate designated defects/witnesses and collect their human verdicts. A retained
candidate failure requires a dated reviewed amendment; do not silently replace it.
Further candidate preparation can follow the next uninspected frozen ID while these
reference-stage prerequisites are reconciled, preserving every disposition.

Only legacy Mbpp/4 is fully validated and human-reviewed. The four new candidates
have no execution evidence or human approvals. Fifteen additional provisional
slots remain after these candidates plus Mbpp/4; there are still nineteen new tasks
to finish validating and approving before T011 can complete. Preserve November 19
readiness and November 26 recovery targets. No model outputs, GPU launches, shared
infrastructure changes or coursework submission occurred.

Codex authored these preparation packets and the source-based explanations. Retain
Austin et al. MBPP and Liu et al. EvalPlus attribution, underlying CC-BY-4.0 terms
and the MBPP+ release Apache-2.0 notice; provenance remains in the legacy record.
