# One-task development pilot

## Actual result and limits

The genuine Mbpp/4 development pilot completed all six frozen requests: conditions
A and B, each with seeds 11, 22 and 33, using the pinned primary Llama model.
Continuation job `7003345;ice-slurm` completed with exit `0:0` on November 13 UTC.
Its actual allocation was 410 seconds; the earlier failed job consumed 2 seconds.
**Total actual GPU use was 412 seconds of the original 3,600-second budget.**
The 3,540-second continuation reservation was a limit, not consumed GPU time.
The unused budget does not authorize another launch or regeneration.

All six unchanged model outputs contain Markdown code fences. In the verified Mac
sandbox, the frozen grammar rejected every raw suite as `invalid / forbidden`
before pytest collection. No test cases were collected or executed. All six cells
remain in the denominator and score zero: **A: 0/3 valid; B: 0/3 valid**.
There is no observed valid-suite defect sensitivity or evidence of anchoring.
This is a completed development path with an unsuccessful suite-validity outcome,
not a held-out result, successful generated test suite or hypothesis test.

The lead did not remove fences, repair assertions, omit failures, select new seeds
or regenerate any output. Apparent out-of-domain cases in inert output text were
not separately executed. The grammar and scoring rules remain unchanged.

## Preserved evidence and accounting

The [inventory](../../records/pilot/retained-evidence-7003345.json) describes the
125,982-byte [evidence bundle](../../records/pilot/retained-evidence-7003345.tar.gz):
99 regular files, totaling 547,676 expanded bytes. It preserves exact raw suites,
attempts, backend outputs, generation receipts, manifests, authorization records,
original owner output and archive, scheduler logs, Mac outer receipts, review
reports and operational commands. Generated Python remains inert archived data;
repository checks do not parse or format it as maintained source.

The archive identity is
`sha256:67b3fbcc3cdb08b77c504202bdcd4d8872d44d34544c857e030d3d5351214a44`.
Its original returned PACE archive is also retained byte-for-byte inside the bundle.
The independent generation audit passed 43 checks, including original public-input
and environment identities, all ten checkpoint objects, both human material
approvals, request settings and all six attempt/output/receipt chains.

| Observation | Actual retained evidence |
| --- | --- |
| First GPU attempt | Job 6996949 failed after 2 allocated seconds, before checkpoint verification or generation; 0/6 attempted |
| Checkpoint content | CPU job 7002048 verified all six Git/config/tokenizer files and four LFS shards; see the [positive report](../../records/pilot/checkpoint-content-7002048.json) |
| Continuation source | Exact reviewed source `d2777b3bbdefd888c7789f26985594e63d7e7e49`; original run ID and public-input bytes unchanged |
| Queue | Submitted 05:04:51 UTC; started 07:04:46 UTC: 7,195 seconds waiting |
| Allocation | Started 07:04:46 UTC; ended 07:11:36 UTC: 410 seconds, one A100 80 GB PCIe, eight CPUs and 32 GiB |
| Runtime | Full checkpoint verification, installed inventory, tokenizer/template freeze and actual BF16 CUDA kernel passed |
| Generation | 6/6 completed, all finish reasons `stop`; 2,423 output tokens retained |
| Disconnect | SSH disconnected after the submission response; the same job was reconciled without resubmission |
| Final lookup | Completed accounting exited 0; the later live `scontrol` lookup reported an unavailable job ID, which does not contradict final accounting |

The [prior-attempt record](../../records/pilot/prior-attempt-6996949.json) retains
the initial failure and its original identities. The separate continuation intent
reserved 3,540 seconds plus the prior 2 within the same 3,600-second cap. Original
intents and allocation records were preserved; no automatic retry or budget reset
occurred. No reference, witness, hidden test or execution feedback entered generation.

## Verified isolated assessment and independent replay

The exact existing registry-bound sandbox image and source/profile identities were
verified against the live patched Mac runtime before execution. Each of the six
raw suites was paired with its approved reference and designated defect: 12
invocations, each preceded by a successful fresh boundary probe. All 24 probe/request
containers had distinct IDs and confirmed removal. Eight pre-existing shared
container identities were unchanged. No image build, download, shared-service
change or host execution fallback was used.

Both implementations received the same trusted forbidden outcome for each suite.
The full outer receipts retain raw reports, input delivery, configuration, boundary,
completion and cleanup evidence. The assessment index references these receipts;
suite stdout or claimed test success does not supply a score.

Fresh reviewer `58e0d629-9c69-4a4c-9284-5db804f6a891` independently checked the exact
plan and snapshot, all six cells, the 12 outer receipts and raw report classifications.
Two retained-artifact scoring replays agreed exactly; the lead's separate scoring
and bundle replay also matched. This engineering review is not another human's
scientific approval and does not complete the later human reproduction obligation.

The [read-only replay command](../../scripts/pilot/replay_retained.py) verifies the
externally reviewed archive identity and inventory, materializes exact bytes in a
fresh temporary directory, then calls the existing retained-evidence scoring API.
It does not import, parse, compile, collect or execute archived Python or call a model.
Use the archive hash from the exact reviewed evidence above as `BUNDLE_SHA`:

```sh
python -m scripts.pilot.replay_retained --root . \
  --reviewed-bundle-sha256 "$BUNDLE_SHA" > pilot-scores.json
```

Expect `evidence_kind: development`, six expected and scored cells, `complete: true`
and six forbidden zeros. The result does not activate held-out evaluation. Human
dataset/defect validation, full-study freezes, audit requirements and any future
compute authorization remain separate. November 19 readiness is off track;
November 26 remains an unconfirmed recovery target before December 3.

## Prospective-envelope follow-up: job 7122602

The separately owner-approved prospective run completed all six Mbpp/4 A/B
requests at seeds 11, 22 and 33. Its pre-output authorization included the frozen
`raw-or-single-fence-v1` policy. All six responses passed byte-envelope admission,
so their verified BODY bytes were assessed in isolation without editing the raw
responses. This protocol remains separate from the original and amended pilots.

The [reviewed assessment](../../records/pilot/prospective-7122602-review/actual-assessment.json)
scores **A: 0/3 and B: 0/3**. Five suites pass the restricted grammar but fail on
the reference. B at seed 11 is rejected by the restricted grammar before collection.
All six cells remain scored and none was lost to infrastructure failure. Because
no suite passes on the reference, the defect failures supply no valid-suite
sensitivity. Valid-input/assertion attribution remains unresolved for the five
reference-failing suites, so these scores do not establish anchoring.

One reviewed local attempt produced twelve complete reference/defect receipts,
with twelve fresh probes and twenty-four distinct containers whose boundaries and
cleanup were verified. Existing shared containers were unchanged. Independent raw
receipt review preceded the inert version 2 snapshot and scoring join. The
[custody and replay record](../../records/pilot/prospective-7122602-review/README.md)
binds the exact source, raw evidence, reviewed index, snapshot and scores while
keeping raw suites and runtime identifiers private. This is engineering evidence
for one development task, with no new human scientific verdict or held-out claim.

The PACE generation allocation consumed 298 GPU seconds. The 412 initial seconds
and 293 seconds for job 7076654 remain unchanged, giving 1,003 known seconds for
these three logical development runs. This is not a whole-project usage total or
remaining balance. All twelve historical zeros remain unchanged and separate from
the six prospective zeros. No run, retry or regeneration is authorized by this result.

A separate [post-run engineering diagnostic](../../records/pilot/prospective-7122602-review/diagnostic.json)
explains fifteen failed reference tests: twelve expected exceptions outside the
declared input domain, and three used wrong expected outputs on valid inputs.
Correct values were derived from the frozen specification and reference source;
they were not newly observed runtime outputs. Each executable suite also contains
one valid duplicate-value assertion that passes on the reference and fails on the
defect, but the other failures keep the whole-suite score at zero. The formal
assessments and unresolved attribution remain unchanged. These observations do
not indicate a reference/harness fix or justify repairing and rescoring suites.
Integration and already-planned technical material preparation can proceed under
their existing gates without requiring a positive pilot score.
