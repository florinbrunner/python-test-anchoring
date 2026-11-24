# Buggy Implementation Context in Python LLM Test Generation

Does showing an LLM buggy Python code make its generated tests less effective?
We compare tests generated from a specification alone (A) with tests generated
from the same specification plus a buggy implementation (B). Llama 3.1-8B-Instruct
is the primary model; Mistral 7B-v0.3 is the planned second model family.

## Start here

- **[Open the dataset](docs/research/dataset.md)** — direct links to the 20 development problems, 100 evaluation problems and 12 provisional secondary-panel targets.
- **[See actual results](docs/research/pilot.md)** — completed development pilots and their limitations.
- **[Understand the experiment](docs/research/protocol.md)** — conditions, scoring and the primary comparison; [secondary controls](docs/research/feedback-design.md) are separate.

## Methodology

Future runs may use the [automated-validation amendment](docs/research/amendments.md#automated-scientific-validation--november-24-2026): recorded technical checks and agent assessments replace mandatory scientific human reviews. Existing human reviews and pilot results retain their original status. Frozen inputs and approved compute remain necessary before an experiment runs.

## What has been done

As of November 23, 2026, the repository contains development materials, the generation
and isolated scoring pipeline, and retained evidence from three one-problem
Mbpp/4 development runs. Each run generated six suites: A/B at three seeds.
All three runs scored **A: 0/3, B: 0/3**; the initial two rejected all suites
under their frozen grammar, and the third produced no suite that passed the reference.
These pilots establish an exercised pipeline, not an anchoring finding.
The [initial run](docs/research/pilot.md#actual-result-and-limits),
[amended run](docs/research/pilot.md#verified-isolated-assessment-and-independent-replay),
and [prospective-envelope run](docs/research/pilot.md#prospective-envelope-follow-up-job-7122602)
retain their separate evidence and response policies.

The 100-problem evaluation packet is prepared in **[PR #207](https://github.com/florinbrunner/python-test-anchoring/pull/207)**
and is not yet on `main`. Prepared materials are not a completed evaluation:
material acceptance, the final freeze, held-out generation and scoring remain separate.
There is no held-out headline result reported here.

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
