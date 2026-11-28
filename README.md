# Buggy Implementation Context in Python LLM Test Generation

Does showing an LLM buggy Python code make its generated tests less effective?
We compare tests generated from a specification alone (A) with tests generated
from the same specification plus a buggy implementation (B). Llama 3.1-8B-Instruct
is the primary model; Mistral 7B-v0.3 is the planned second model family.

## Start here

- **[Open the dataset](docs/research/dataset.md)** — direct links to the 20 development problems, 100 evaluation problems and 12 provisional secondary-panel targets.
- **[See actual results](docs/research/pilot.md)** — completed development pilots and their limitations.
- **[Understand the experiment](docs/research/protocol.md)** — conditions, scoring and the primary comparison; [secondary controls](docs/research/feedback-design.md) are separate.

## Preliminary NVIDIA API results — November 28, 2026

A separate hosted experiment used **NVIDIA Nemotron 3.5 Lightning 30B A3B** on
99 evaluation tasks, with three requested seeds per condition: **594 generated
suites and 1,188 isolated reference/bug checks**. All 594 suites received a score;
there were zero infrastructure failures.

| Generation condition | Suites detecting the designated bug on valid inputs | Rate |
| --- | ---: | ---: |
| A: specification and interface | 183 / 297 | **61.6%** |
| B: same specification and interface plus buggy implementation | 141 / 297 | **47.5%** |

Detection was **14.1 percentage points lower with buggy context**. The paired
95% confidence interval for A minus B was **5.7 to 22.9 percentage points**, using
10,000 bootstrap resamples over tasks with all three seeds and both conditions
kept together (bootstrap seed 42).

These are **preliminary supplementary results**. Detection loss alone does not
establish anchoring; an independent assertion audit and scientific validation
remain necessary. The six planned Mbpp/56 calls are absent, so this is a
99-task comparison, not the complete 100-task primary study. The hosted model's
weight revision and tokenizer parity were not verified, and the scoring setup
was prepared after API collection. Keep these scores separate from the original
PACE/Llama experiment.

[Per-suite scores](records/reproduction/nvidia-api-2026-11-28/scores.csv) ·
[Full result and method notes](records/reproduction/nvidia-api-2026-11-28/README.md) ·
[Machine-readable summary](records/reproduction/nvidia-api-2026-11-28/summary.json)

## What has been done

The repository contains development materials, the generation
and isolated scoring pipeline, and retained evidence from three one-problem
Mbpp/4 development runs. Each run generated six suites: A/B at three seeds.
All three runs scored **A: 0/3, B: 0/3**; the initial two rejected all suites
under their frozen grammar, and the third produced no suite that passed the reference.
These pilots establish an exercised pipeline, not an anchoring finding.
The [initial run](docs/research/pilot.md#actual-result-and-limits),
[amended run](docs/research/pilot.md#verified-isolated-assessment-and-independent-replay),
and [prospective-envelope run](docs/research/pilot.md#prospective-envelope-follow-up-job-7122602)
retain their separate evidence and response policies.

The original 100-task material adoption is recorded on `main` in the
[primary adoption manifest](records/curation/evaluation-v1/primary-adoption-v1.json).
Its separately retained [original A/B assessment](records/reproduction/released-prospective-assessment/original-20261128.md)
and [Mbpp/56 successor assessment](records/reproduction/mbpp-56-successor-assessment/november-28-2026.md)
document the PACE/Llama run. Their evidence and scientific interpretation remain
separate from the supplementary NVIDIA result above.

## Run and reproduce

For local development, use Python 3.12:

```sh
make bootstrap
make check
make audit
```

These commands check the software; they do not run the research experiment.
[Reproduction instructions](docs/operations/reproduction.md) cover scoring retained
artifacts and a labelled fixture rehearsal. Real runs need the frozen inputs,
private artifacts, approved compute and verified isolation.

## Working on this project

See [contributing](CONTRIBUTING.md) for development and PR instructions,
[open work](https://github.com/florinbrunner/python-test-anchoring/issues) for assignments,
and the [owner register](docs/operations/owners.md) for responsibilities.
Research records live under `records/`; operating instructions live under `docs/operations/`.

Private Georgia Tech CSE 8803 project, Team 18: Aarnav Parikshat Sawant,
Christopher Blanchard Linder Jr., and Florin Dominik Brunner.
[Requirements and deliverables](docs/research/requirements.md) · [AI attribution](records/ai-use.md).
Supplied course files remain private and unchanged; third-party materials retain their original terms.
