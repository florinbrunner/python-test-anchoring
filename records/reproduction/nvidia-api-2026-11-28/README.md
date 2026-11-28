# Preliminary NVIDIA API results

On November 28, 2026, Aarnav's explicitly requested standalone experiment scored
all 594 available NVIDIA Nemotron 3.5 Lightning 30B A3B suites. Generation used
99 adopted evaluation tasks, A/B conditions and requested seeds 11, 22 and 33.
Six Mbpp/56 cells remain missing because the exact qualified v2 material was
unavailable in this checkout. Those missing cells have not been scored zero or
replaced with v1 material.

## Results

| Outcome | A: specification only | B: specification plus buggy code |
| --- | ---: | ---: |
| Detects designated bug on valid inputs | 183 / 297 (61.6%) | 141 / 297 (47.5%) |
| Fails on the correct reference | 78 / 297 | 120 / 297 |
| Rejected by the restricted evaluator | 36 / 297 | 36 / 297 |
| Unresolved | 0 | 0 |

The A-minus-B difference is 14.1414 percentage points. Its percentile 95% interval
is 5.7239 to 22.8956 percentage points, from 10,000 task bootstrap resamples with
seed 42. Each resampled task retains its paired conditions and all three seeds.
The comparison covers the 99 available complete tasks. It is not a complete
100-task primary estimate and does not by itself establish anchoring.

Input-domain violations were observed in 16 A suites and 34 B suites. The main
score requires a valid-input failure in at least one test case; invalid calls in
other cases remain flagged in the per-suite records. Requiring every observed
call in a detection suite to be in-domain leaves 175 A detections and 131 B
detections. This stricter count is a sensitivity check, not the primary score.

## Scoring method and execution

A score of one requires a permitted suite that passes every case on the correct
reference, then fails a case on the designated buggy implementation. That failed
case must call the public function at least once, and every observed call in that
case must satisfy the registered input domain in both executions. Case sets must
match, with no skips. Incorrect reference assertions, forbidden syntax and lack
of an attributable valid-input failure score zero. Infrastructure failures remain
unresolved rather than becoming model zeros.

The unchanged generated suites ran in fresh containers under the repository's
restricted grammar, explicit seccomp profile, read-only root, no network or host
mounts, UID/GID 65532, no capabilities, one CPU, 256 MiB memory, 32 processes,
16 MiB temporary storage, ten collected cases and a ten-second outer deadline.
A separate per-test call observer checked input domains without editing the tests
or implementation bytes. The evaluator used Python 3.12.16 and pytest 9.2.0.

A fresh boundary probe and four known-answer fixtures passed before generated
code ran: reference success, known bug failure, out-of-domain call detection and
forbidden-source rejection. Scoring checks covered missing receipts, missing
cleanup, reference failure, non-detection and invalid-input attribution. All
1,188 implementation receipts were subsequently hash-verified, with confirmed
outer completion and container cleanup, zero domain-audit errors and zero
infrastructure failures. These are agent-performed checks, not an independent
engineering review or human scientific approval.

## Interpretation limits

This hosted API experiment is supplementary to the original PACE/Llama study.
Do not pool its outputs with that study. The provider model ID is
`nvidia/nemotron-3.5-lightning-30b-a3b`; its served weight revision and tokenizer
parity were not verified. Requests used temperature 0.7, top-p 0.95, max output
4,096 tokens and thinking disabled. Provider seed determinism is not established.

The repository's existing raw-or-single-fence response policy was reused after
API collection: 426 responses were raw and 168 had one Python fence. Raw
responses were retained unchanged. The standalone scoring setup and input-domain
audit were prepared after collection, with no claim of a new prospective freeze.
Only the first six responses had been manually inspected before this setup.
Independent human assertion review and remaining scientific validation have not
been completed or inferred from the detection-rate difference.

## Committed artifacts and private custody

- [scores.csv](scores.csv): all 594 per-suite scores, reasons, statuses and domain flags.
- [scores.json](scores.json): the same scores with valid failed-case identities.
- [summary.json](summary.json): condition totals and paired bootstrap output.
- [run.json](run.json): all request IDs, task/seed/condition bindings, settings and source identities.
- [evaluator-provenance.json](evaluator-provenance.json): image, dependency, source, profile and qualification identities.
- [evaluator-changes.patch](evaluator-changes.patch): the standalone input-domain observer and report-validation changes relative to the recorded source commit.
- [execution-receipt-hashes.json](execution-receipt-hashes.json): identities of all 1,188 retained raw execution receipts.
- [verification.json](verification.json): final local verification and original artifact identities.
- [artifact-manifest.json](artifact-manifest.json): committed-file identities and their private originals.

Raw provider outputs, generated suite bytes, reference/defect sources, build
contexts, evaluator scripts and execution receipts remain in private local custody
under primary `.agent-state/api-experiment/`, outside Git. This result package is
not a standalone replay archive without those private artifacts. Credentials are
stored separately and are not part of this package. No keys, weights, bulk raw
outputs or executable generated tests are committed.

JSON SHA-256 values use the `sha256:<hex>` notation and source commits use
`git:<hex>`; CSV suite digests retain unprefixed hex. CSV line endings are normalized to LF; cell values are unchanged.
The prefix changes no digest bytes. Verification records bind the
original private representation, and the artifact manifest separately binds the
committed representation. All numerical outcomes are unchanged.

Codex assisted Aarnav with API collection, evaluator setup, isolated execution,
scoring and this documentation. NVIDIA Nemotron generated the evaluated suites.
Human verification and revision remain required before coursework submission.
