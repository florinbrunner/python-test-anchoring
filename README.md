# Buggy Implementation Context in Python LLM Test Generation

Does showing an LLM buggy Python code make its generated tests less effective?
We compare tests generated from a specification alone (A) with tests generated
from the same specification plus a buggy implementation (B). Llama 3.1-8B-Instruct
is the primary model; Mistral 7B-v0.3 is the planned second model family.

## Start here

- [Dataset and frozen evaluation materials](docs/research/dataset.md)
- [Study protocol and scoring rule](docs/research/protocol.md)
- [Reproduction instructions](docs/operations/reproduction.md)
- [Development pilots](docs/research/pilot.md)

## Results in the report

In the registered Llama 3.1-8B-Instruct comparison, tests detected the designated
bug in 59 of 300 suites with the specification alone and 37 of 300 suites with
buggy implementation context. The difference was 7.33 percentage points
(95% task-paired interval 2.33–12.33).

The report also gives a separate exploratory hosted Nemotron comparison. The
original run had 139 detections among 299 resolved specification-only requests
and 103 among 300 buggy-context requests. One specification-only request timed
out. Across the planned 300 requests per arm, the missing outcome bounds the
gap at 12.00–12.33 percentage points. A separate retry sensitivity gives a
12.00-point gap. These comparisons measure detection. The proposed mechanism
requires separate evidence.

## Run and reproduce

Extract the submitted `Team-18-Reproduction.zip`, open the extracted folder in
a terminal and run the command below with Python 3.12.

```sh
python3.12 replay.py
```

The archive includes the evidence and the replay driver, so this route works
offline. Open `replay/replay-summary.json` for the checks and
`replay/results/` for the results. The
[reproduction instructions](docs/operations/reproduction.md#offline-replay-for-graders)
explain the quick replay and the full registered scorer option.

For local development, use Python 3.12 and run `make bootstrap`, `make check`
and `make audit`.

## Working on this project

See [contributing](CONTRIBUTING.md) for development and PR instructions,
[open work](https://github.com/florinbrunner/python-test-anchoring/issues) for assignments,
and the [owner register](docs/operations/owners.md) for responsibilities.
Research records live under `records/`; operating instructions live under `docs/operations/`.

Private Georgia Tech CSE 8803 project, Team 18: Aarnav Parikshat Sawant,
Christopher Blanchard Linder Jr., and Florin Dominik Brunner.
[Requirements and deliverables](docs/research/requirements.md) · [AI attribution](records/ai-use.md).
Supplied course files remain private and unchanged; third-party materials retain their original terms.
