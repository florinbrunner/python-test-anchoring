# Buggy Implementation Context in Python LLM Test Generation

Does showing an LLM buggy Python code make its generated tests less effective?
We compare tests generated from a specification alone (A) with tests generated
from the same specification plus a buggy implementation (B). Llama 3.1-8B-Instruct is the registered primary
model. This repository is the source snapshot for Team 18's course submission.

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

The report also gives a separate exploratory hosted Nemotron comparison using
a shorter system prompt. Tests detected the designated bug in 171 of 300
specification-only suites and 134 of 300 buggy-context suites. The difference
was 12.33 percentage points (95% task-paired interval 4.67–20.33). Appendix C
reports a separate 252-response context-control panel. The Mistral replication
was incomplete at the cutoff, with 324 of 600 requests scored.

These comparisons measure detection. The proposed mechanism requires separate
evidence.

## Run and reproduce

Extract the course-provided `Team-18-Reproduction.zip` and run this command
from the extracted folder on macOS, Linux, or Windows Subsystem for Linux.

```sh
sh run-replay.sh
```

The launcher sets up Python 3.12 if needed and starts the full CPU replay.
Runtime setup may need internet access. The replay uses the four bundled
evidence archives and runs offline. For a quicker check of the saved scores
and statistics, run `sh run-replay.sh --quick`.

Open `replay/replay-summary.json` for the completed checks and
`replay/results/` for the results. The
[reproduction guide](docs/operations/reproduction.md#offline-replay-for-graders)
describes the outputs and shows how to trace individual saved responses.

## Source and provenance

Research records live under `records/`. The [contribution and checkout
instructions](CONTRIBUTING.md) describe the repository checks.

Georgia Tech CSE 8803, Team 18: Aarnav Parikshat Sawant, Christopher Blanchard
Linder Jr., and Florin Dominik Brunner.
[Requirements and deliverables](docs/research/requirements.md) · [AI attribution](records/ai-use.md).
Supplied course files remain private and unchanged; third-party materials retain their original terms.
