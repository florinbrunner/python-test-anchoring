# Reproduce the experiments

The simplest route recomputes the reported results from **saved model outputs,
scored dispositions and execution receipts**. It runs offline on a CPU using
Python 3.12 and its standard library. No GPU, API key, Docker, model download or
Python package installation is needed for this route.

This guide covers the final paper's completed experiments and packaged analyses.
Historical runs remain separate; running a replay does not supply missing human
validation or authorize a new experiment.

## Download the evidence

Use the [existing private draft release](https://github.com/florinbrunner/python-test-anchoring/releases/tag/untagged-fd17cd83a68412898a6e).
Download these **exact filenames** to `artifacts/downloads`:

| ZIP file | Contents |
| --- | --- |
| `team18-reproduction-packet-e37baae7.zip` | Llama A/B, critical prompting, twelve-test sensitivity, assertion/error analyses, one-task context pilot, and a separate archived Nemotron analysis |
| `Nemotron-100-task-private-replay.zip` | Fresh 600-response Nemotron A/B run used in the updated report, including raw responses and 1,200 final execution receipts |
| `Nemotron-context7-private-quarantined-replay.zip` | Exploratory 252-response panel, 756 execution receipts and 21 endpoint/contrast summaries |
| `Team-18-report-source-Nemotron-context7-v3.zip` | Paper source and the reference-complexity analysis used by the Llama replay |

A draft release may be unavailable to graders even if they can read the repository.
If a download fails, ask the team to provide these exact ZIPs through the approved
private course handoff. Do not substitute an older similarly named archive.
The team must verify grader access before submission. Do not publish private task
materials or change repository permissions just to make a download work.

If your GitHub account already has access, the following downloads the files:

```sh
mkdir -p artifacts/downloads
gh release download untagged-fd17cd83a68412898a6e \
  --repo florinbrunner/python-test-anchoring \
  --pattern team18-reproduction-packet-e37baae7.zip \
  --pattern Nemotron-100-task-private-replay.zip \
  --pattern Nemotron-context7-private-quarantined-replay.zip \
  --pattern Team-18-report-source-Nemotron-context7-v3.zip \
  --dir artifacts/downloads
```

The [replay script](../../scripts/reproduce/saved.py) pins each ZIP's SHA-256 and
checks all required ZIPs before running bundled code. A checksum mismatch stops
the replay. Keep the ZIPs unchanged. The archives contain trusted replay scripts
alongside inert experimental evidence; only the pinned replay scripts run.

**Blinded material reviewers:** do not open the panel's outcomes ZIP. Use
`Nemotron-context7-materials-review-v2.zip` first. The panel's outcomes were
included at the author's explicit request as preliminary findings; two independent
material-review verdicts are not established as complete. Existing archival
quarantine flags remain unchanged.

## Quick statistical replay

From the repository root:

```sh
python3.12 scripts/reproduce/saved.py \
  --archives-dir artifacts/downloads \
  --output-dir artifacts/replay --analyses-only
```

This path took about one minute on the project Mac. It recomputes the A/B
counts and task-paired interval from the saved score frame as part of the
four-arm comparison, and checks all the packaged secondary analyses. It skips
the original registered scorer's slower, repeated authority-chain validation.
The result records `"primary_scorer_included": false`; this is a statistical
replay, not a new full registered-scorer verification.

For the additional full registered-scorer check, omit `--analyses-only` and
choose a new output directory:

```sh
python3.12 scripts/reproduce/saved.py \
  --archives-dir artifacts/downloads --output-dir artifacts/full-replay
```

Allow roughly 20–40 minutes. Each child command has a 30-minute limit. On a
slower machine, pass `--timeout 3600` to allow an hour per command. The script
never silently retries failed checks or changes experimental responses.

Read `artifacts/replay/replay-summary.json`. A successful run has
`"status": "pass"`; each step's output and stderr are in `results/`.
The script refuses an existing output directory. For a repeat, choose a fresh
name such as `artifacts/replay-2` so previous evidence is preserved.

## Run one experiment group

Use the same script with `--experiment`:

```sh
# Llama A/B, critical prompting, sensitivity and supporting analyses.
python3.12 scripts/reproduce/saved.py \
  --archives-dir artifacts/downloads --output-dir artifacts/llama \
  --experiment llama

# The fresh 600-response Nemotron A/B study used in the updated paper.
python3.12 scripts/reproduce/saved.py \
  --archives-dir artifacts/downloads --output-dir artifacts/nemotron \
  --experiment nemotron

# The 252-response, seven-condition exploratory panel.
python3.12 scripts/reproduce/saved.py \
  --archives-dir artifacts/downloads --output-dir artifacts/context7 \
  --experiment context7
```

Nemotron-only runs need only their corresponding ZIP. Llama needs the Llama
packet and paper-source ZIP. `--analyses-only` skips the expensive registered A/B
scorer while recomputing headline statistics from the saved A/B score frame
and checking the packaged audit and secondary analyses. It must not be
described as a new full registered-scorer verification.

## Expected results

| Output in `results/` | What it checks | Expected result |
| --- | --- | --- |
| `llama-primary-and-audit.json` (full mode) | Registered 100-task A/B result and exploratory assertion audit | A 59/300; B 37/300; gap 7.33 points; 95% CI [2.33, 12.33] |
| `llama-critical.json` | Paired A/B/C/D statistics from saved scored dispositions | A 59/300; B 37/300; A/B gap 7.33 points. C 45/300; D 43/300; C/D gap 0.67 points; CI [-4.67, 6.00]. Reduction relative to A/B: 6.67 points, CI [-0.33, 13.67] |
| `llama-cap12.json` | Same generated A/B outputs, evaluated with twelve rather than ten cases | A 63/300; B 45/300; gap 6.00 points |
| `llama-failure-modes.json` | Figure 2 from the original A/B scores | A leads on 27 tasks; B on 9; 64 ties |
| `llama-exception-and-omissions.json` | Exception-rejection audit and omission of one task/seed at a time | Exact match to the packet's `expected-followups.json` |
| `llama-category-and-output-length.json` | Defect-category and generated-output-length summaries | Exact match to the packet's expected JSON |
| `llama-input-length.json` | Descriptive split by added input length | Median added length: 34 tokens; separate task groups, not a controlled length ablation |
| `llama-reference-complexity.json` | Reference decision-point groups | Gaps of 10.00, 3.70 and 7.07 points for zero, one and two-or-more decision points |
| `llama-one-task-context-pilot.json` | Four-condition Mbpp/135 pilot, 12 responses | 0/3 detections in each condition |
| `nemotron.json` | Fresh 100-task Nemotron A/B replay with raw-output/receipt bindings | A 171/300; B 134/300; gap 12.33 points; CI [4.67, 20.33] |
| `context7.json` | Panel bindings, 504 endpoint cells and all 21 contrast estimates/intervals | 252 responses; 756 receipts; all checks pass |

For the context panel, inspect
`context7/quarantined-scores/summary.json` under the chosen output directory.
Mean detection across the two target defects is A 52.78%, B1 52.78%, U1 48.61%,
N1 47.22%, two relevant implementations 50.00%, U2 61.11% and N2 52.78%.
Each condition has 36 suites. The two defect endpoints share those suites;
they are not independent extra generations. All planned intervals include zero.

The Llama packet also retains an **additional, separate Nemotron run** with
599 originally observed scores plus a one-request retry sensitivity. The helper
checks these as `archived-other-nemotron.json` and
`archived-other-nemotron-retry.json`: A has 139 observed detections and B 103.
Those results are not the fresh 171/134 run used in the updated paper. The older
594-response run with 183/297 versus 141/297 is also historical and is not pooled
with either run. Keep run identities and denominators separate.

## What a replay establishes

The script checks the immutable evidence and recomputes the saved analyses.
It does not call a model, import a generated suite, or rerun reference/buggy code.
Some exploratory audits statically inspect saved source syntax. That is distinct
from executing generated tests.

Evidence depth varies. The Llama primary and fresh Nemotron archives retain
extensive response and execution provenance. The C/D comparison and one-task
pilot in the outer packet use saved scoring dispositions or projected receipt
fields; their complete underlying execution archives remain in private team
custody. A successful statistical replay is not a fresh end-to-end execution
or an independent human material review.

## Generate fresh responses or rerun generated tests

These are separate operations, not prerequisites for reproducing the published
numbers. Fresh responses will not generally match saved responses byte for byte.

- **Llama:** follow the pinned model, tokenizer, runtime, prompts and request
  schedule in [inference](inference.md), the [run ledger](../research/run-ledger.md)
  and each retained archive's manifests. New inference needs an authorized GPU
  environment, model access and the recorded dependencies.
- **Nemotron:** the private replay ZIPs retain the exact request plans, collection
  scripts and sampling settings. New collection needs an authorized NVIDIA API
  key and budget. Do not put a key in Git or pass it in a command-line argument.
  Hosted weights/tokenizer revisions and seed determinism were not fully pinned,
  so identical historical outputs cannot be guaranteed.
- **Execution:** generated tests, including collection, must run in the
  [verified sandbox](sandbox.md) with the pinned evaluator source, image,
  domain rules and resource limits. Never run the generated `.py`/`.py.txt`
  files directly on your computer.

Historical development pilots are documented separately in
[the pilot record](../research/pilot.md). Mistral replication, BugsInPy and
additional hidden-mutant studies are not presented here as completed results.

## Troubleshooting and further detail

- **Python version error:** use Python 3.12, rather than changing the archived tools.
- **Missing archive / HTTP 404:** confirm private access and the exact filenames.
- **Checksum mismatch:** obtain the pinned original ZIP; do not edit the expected hash.
- **Existing output directory:** select a new directory; do not overwrite prior evidence.
- **Replay failure:** inspect `results/<step>.stderr.txt`. Preserve the failed output
  and report the exact archive, command and error rather than repairing model tests.

The [campaign internals](reproduction-internals.md) preserve the original
low-level scoring/fixture commands and scientific release requirements.
[Artifact scoring](artifact-scoring.md) covers strict input contracts.
[Repository standards](repository-standards.md) cover development checks.
