# Buggy Implementation Context in Python LLM Test Generation

Does showing an LLM buggy Python code make its generated tests less effective?
We compare specification-only prompts with prompts that also contain a buggy
implementation. A successful suite must pass on the correct implementation and
expose the designated defect on a valid input.

## Results

| Experiment | Responses | Detection rates | Conclusion |
| --- | ---: | --- | --- |
| Llama 3.1-8B A/B, registered | 600 | Specification: 19.67%; buggy context: 12.33% | A minus B: 7.33 percentage points, 95% CI [2.33, 12.33] |
| Llama critical-instruction controls | 600 | C: 15.00%; D: 14.33% | Gap: 0.67 points, 95% CI [-4.67, 6.00] |
| Llama twelve-test-cap sensitivity | Same 600 saved responses | A: 21.00%; B: 15.00% | Gap: 6.00 points, 95% CI [1.00, 11.00] |
| Nemotron A/B, fresh exploratory collection | 600 | Specification: 57.00%; buggy context: 44.67% | Gap: 12.33 points, 95% CI [4.67, 20.33] |
| Nemotron seven-condition exploratory panel | 252 | Mean detection across target defects: 47.22%–61.11% | All planned contrast intervals include zero |

Buggy context reduced detection in the two larger A/B settings. The small
context-control panel did not establish why. Detection loss alone does not prove
anchoring. The models, experimental runs and analysis denominators remain separate.
The seven-condition panel is preliminary: its required independent material
reviews remain incomplete. It uses a documented exploratory full-prompt-length
matching amendment, rather than completing the stricter registered panel.

## Reproduce the results

You need **Python 3.12** and the four private ZIP files listed in the
[reproduction guide](docs/operations/reproduction.md#download-the-evidence).
Replaying saved results needs **no GPU, API key, Docker or paid service**.

Put the ZIPs in `artifacts/downloads`, then run from this repository:

```sh
python3.12 scripts/reproduce/saved.py \
  --archives-dir artifacts/downloads \
  --output-dir artifacts/replay --analyses-only
```

The script verifies archive checksums, extracts into a new directory, invokes the
pinned replay tools, and checks their expected outputs. This statistical replay took about one minute on the project Mac. It recomputes
the A/B headline as part of the paired four-arm analysis, while skipping the
slow original registered scorer. The guide also gives the deeper 20–40 minute
registered-scorer check.
Success produces `artifacts/replay/replay-summary.json` with `"status": "pass"`.
Use a new output directory when repeating a run. Results and error logs remain
under that directory if a check fails.

**[Exact downloads, per-experiment commands and expected outputs](docs/operations/reproduction.md)**

This recomputes results from saved outputs and execution evidence. It does not
produce new model responses or rerun generated tests. The guide explains those
separate paths and the evidence available for each experiment.

## Read the study

- [Report, slides and private evidence](https://github.com/florinbrunner/python-test-anchoring/releases/tag/untagged-fd17cd83a68412898a6e). The release is a private draft; see the guide if you cannot download its assets.
- [Dataset: 20 development and 100 evaluation tasks](docs/research/dataset.md).
- [Experiment protocol](docs/research/protocol.md) and [secondary-control design](docs/research/feedback-design.md).
- [Original development pilots](docs/research/pilot.md), separate from the held-out results above.
- [AI attribution](records/ai-use.md) and [third-party licenses](docs/research/licenses.md).

## Develop the software

```sh
make bootstrap
make check
make audit
```

These are development checks, not experiment reproduction. See
[contributing](CONTRIBUTING.md) for the collaboration process and
[replay internals](docs/operations/reproduction-internals.md) for the lower-level
campaign commands.

Private Georgia Tech CSE 8803 project, Team 18: Aarnav Parikshat Sawant,
Christopher Blanchard Linder Jr., and Florin Dominik Brunner.
