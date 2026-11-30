# Registered Llama A/B replay

T072 verified all **600 scored cells** for the held-out Llama 3.1 8B Instruct
comparison. Each of the 100 tasks contributed both arms at seeds 11, 22 and 33.

| Arm | Designated defects detected | Detection rate |
| --- | ---: | ---: |
| A, specification only | 59 / 300 | 19.67% |
| B, specification plus buggy implementation | 37 / 300 | 12.33% |

The A minus B estimate is **7.33 percentage points**, with a 95% interval of
**2.33 to 12.33 points**. The registered bootstrap used 10,000 task-cluster
resamples with seed 42, retaining both arms and all three seeds within each
task. The contrast meets the registered 5-point minimum and strictly positive
lower-bound rule. These scores measure designated-defect detection. T010's
blinded assertion audit is separate evidence about faulty-logic imitation.

## Accounting

The seven released original allocations contributed 594 cells (36, 96, 96,
96, 96, 96 and 78). The separate Mbpp/56 v2 successor supplied six cells for the
same logical slots, three per arm. The superseded v1 slots stayed held. The
full parent manifest retains all 1,200 planned requests. Its 600 C/D cells are
outside this estimate and retain their separate campaign and release rules.

The seven original release states bind the same 20 development versions verified
by [T093](../../curation/development-review-reconciliation/README.md). The replay
checked the exact approved qualification and flag dispositions, plus the
original attempt, campaign, admission and execution bindings before scoring. The six successor cells used their own material version,
authorization and release receipts. There were 600 unique digest-verified
generation attempts, 600 completed generation receipts and no missing or
infrastructure-unresolved A/B cells in the scoring frame.

| Recorded reason | A | B |
| --- | ---: | ---: |
| Designated defect on valid input | 59 | 37 |
| Defect passed | 1 | 0 |
| Forbidden | 108 | 137 |
| Malformed | 2 | 1 |
| Reference failed | 130 | 124 |
| Reference timeout | 0 | 1 |
| Total | 300 | 300 |

The completed reference timeout contributes a zero under the scoring rule.
Original isolated results and retained attribution records supply the scores.
No generated suites were executed in this replay.

## Reproduction and custody

| Item | Exact identity |
| --- | --- |
| Source commit | `fd796b3a8cb02d87e87999c781b248d2d8b11e5a` |
| Private primary ZIP SHA-256 | `2b7e1af683c1484da6c9d17626a7a2b1081c5ac3848cccda969511b8571b1371` |
| Joined campaign SHA-256 | `1d0db49fb4fa0d27e94f9c95df6dbdb91a3edcd4e8c9cdb6d8f246db4857f1b3` |
| Parent manifest SHA-256 | `d65a93b84bbd0a791c8df4c2a34b9abc5f097e72e02de04fca4900bb181914be` |
| Successor manifest SHA-256 | `f03eb5116bd6467acbe79a77e916e2b0828a728c7e623524e6460ad362e18bbf` |
| Registered replay output SHA-256 | `90980ebf38cfc41efa9ea2900798bf2b7c22601be84b241246f786cf4b0b1c64` |

The read-only replay ran from a clean detached source checkout on macOS 15.3.1,
arm64, with Python 3.12.16. The registered command took 1,223.66 seconds.
The replay verified the primary ZIP and 6,764 primary input
and provenance member hashes before use. It ran the registered scorer directly,
with the exact version-2 campaign under the extracted evidence root.

```sh
python3.12 -E -B -S -m scripts.reproduce --root "$EVIDENCE_ROOT" \
  --campaign "$CAMPAIGN_PATH" --reviewed-campaign-sha256 "$CAMPAIGN_SHA256"
```

The output matched the sealed expected result byte for byte. A separate
receipt-level reconstruction recovered every binary score, confirmed the
600 logical cells and independently recomputed the totals and paired interval.
The [aggregate estimate](../../analysis/primary-ab/estimate.json) is the
`estimate` object from that registered output. Full snapshots, generated
source and raw receipts remain in the approved private packet.

Christopher Linder personally replayed the primary A/B checks with Python 3.12.3
on macOS 14.6 (23G80), arm64. His recorded outer packet SHA-256 is
`d6250094c0652239b034b2c24ece5f6e817f82a6eed3a47c2cc342e824d9bf78`.
The inner primary ZIP and primary result hashes match the identities above.
[Christopher's personal replay receipt](https://github.com/florinbrunner/python-test-anchoring/issues/21#issuecomment-7289363096)

Use the [current private replay handoff](https://github.com/florinbrunner/python-test-anchoring/issues/21#issuecomment-7289156294)
to locate the exact packet. To check A/B separately, use the verified inner
primary ZIP wrapper with `--only primary` and `--checkout` pointed at a fresh
checkout of the source commit above. The [second agent's replay receipt](https://github.com/florinbrunner/python-test-anchoring/issues/21#issuecomment-7249389037)
reports the same registered result hash. Whole-package verification and
grader-role access remain tracked through T021 and T079.

Codex ran the retained-evidence replay, reconstructed the scores and documented
the receipt. The work involved no model call, GPU launch, T010 audit, release
or coursework submission.
