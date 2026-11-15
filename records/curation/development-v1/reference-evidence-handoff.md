# First four references: evidence and human review

This is the dated revision of the four reference-stage packets requested by the
lead after T032 completed. Only their stage and execution-evidence links/counts
changed. Their proposed specification/domain, source reasoning, examples, original
inputs, source bytes and human-review lists are unchanged. No defective source or
defect witness has been introduced. These remain inactive reference-stage packets,
not approved generation records. Existing candidate material and actual human
verdicts for legacy Mbpp/4 are unchanged.

The lead's [PR #103](https://github.com/florinbrunner/python-test-anchoring/pull/103)
merged at commit `3b28e19bbaf78643ecb404a2b6ef3ee0a4580399`. Review its pinned
[validation account](https://github.com/florinbrunner/python-test-anchoring/blob/3b28e19bbaf78643ecb404a2b6ef3ee0a4580399/docs/operations/curation-validation.md),
[summary](https://github.com/florinbrunner/python-test-anchoring/blob/3b28e19bbaf78643ecb404a2b6ef3ee0a4580399/records/curation/development-reference-validation/attempt-01/summary.json)
and [retained plan](https://github.com/florinbrunner/python-test-anchoring/blob/3b28e19bbaf78643ecb404a2b6ef3ee0a4580399/records/curation/development-reference-validation/attempt-01/plan.json).
Each packet now links its own exact request receipts at that same immutable commit.

| Packet and proposed behavior | Proposed-domain originals | Upstream-only Booleans | Separate controls | Passed authored cases |
| --- | ---: | ---: | ---: | ---: |
| [Mbpp/555: sum of cubes minus sum](candidates/mbpp-555-reference-review.json) | 104 | 2 | 5 | 111 |
| [Mbpp/77: divisibility by 11](candidates/mbpp-77-reference-review.json) | 117 | 2 | 5 | 124 |
| [Mbpp/100: strict next palindrome](candidates/mbpp-100-reference-review.json) | 105 | 0 | 10 | 115 |
| [Mbpp/567: nondecreasing list](candidates/mbpp-567-reference-review.json) | 108 | 0 | 7 | 115 |
| Total | 434 | 4 | 27 | 465 |

All 438 original cases retain order and duplicates. The plan has 49 request
receipts and a successful preceding isolation probe. The lead retained 50 distinct
cleaned container identities and unchanged shared services. This author checked
receipt identities, successful authored outcomes, boundary and cleanup indicators;
no execution was repeated. Generic same-call actual-return diagnostics are absent:
these are outcomes of fixed authored checks, not raw displayed return values or
proof of all-domain correctness. They are curation evidence, not model results.
Do not rerun or overwrite the completed attempt.

## What each human reviews

Two distinct people must assess each task's specification/domain and reference
against these records before any defect is prepared. Read the proposed public
contract first, then its source and the corresponding retained evidence. Form
an individual judgment; disclose prior exposure or guided assistance. An agent's
engineering review or a passing test cannot supply a human verdict.

- Mbpp/555: check the requested sum-of-cubes-minus-sum meaning, zero case, exact
  nonnegative integer domain and explicit Boolean exclusion. Compare its formula
  with the independent bounded sum oracle and distinguish the two upstream-only
  Boolean cases from the 104 proposed-domain originals.
- Mbpp/77: check divisibility over signed integers, including zero, the exact Boolean
  output type and Boolean-input exclusion. Inspect the noniterative quotient/multiple
  oracle and the two upstream-only cases separately.
- Mbpp/100: check strict increase for an already-palindromic input, zero, odd/even
  digit lengths, carry and all-nines behavior. Assess the explicit proposed
  100-digit bound. Original inputs have a finite search ceiling; separate controls
  cover large digit and carry cases. They do not exhaust that domain.
- Mbpp/567: check ascending non-strict order, duplicates, empty/singleton lists,
  numeric versus string comparison, finite-float and Boolean exclusions, and
  non-mutation. Unsorted lists are valid inputs with a False result, not out-of-domain.

Post each person's own verdict on [Issue #11](https://github.com/florinbrunner/python-test-anchoring/issues/11),
identifying task ID, exact packet commit, evidence inspected, prior exposure/review
method, reasoning, unresolved concerns, and approve/reject/unresolved for the
specification/reference stage. Separate four task verdicts even if posted in one
comment. A transcription must preserve actual human answers and their limits and
must be authenticated under the lead's intake rules; do not infer approval from
silence or an agent summary. No verdict is filled in by this handoff.

This is not the later defect/witness verdict, a review of the remaining candidates,
a complete T011 acceptance, or compute/protocol approval. Once both real reference
verdicts are verified, the author may prepare the corresponding defect and witness
under the unchanged category rules, then obtain their validation and required
human verdicts. A rejected retained candidate requires a dated reviewed amendment;
never silently replace it or erase its development exposure. November 19 readiness
and November 26 recovery remain targets. Codex prepared this evidence index and
review prompts; no human approval is claimed here.
