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

You need **Python 3.12**. The four pinned evidence ZIPs are included in this
checkout under [saved evidence](records/reproduction/saved-evidence/README.md).
Replaying saved results needs **no GPU, API key, Docker or paid service**.

From the repository root, run:

```sh
python3.12 scripts/reproduce/saved.py \
  --archives-dir records/reproduction/saved-evidence \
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

**[Evidence files, per-experiment commands and expected outputs](docs/operations/reproduction.md)**

This recomputes results from saved outputs and execution evidence. It does not
produce new model responses or rerun generated tests. The guide explains those
separate paths and the evidence available for each experiment.

### View the metrics

`replay-summary.json` reports which checks passed; the numerical results are
in the files below. These commands use `artifacts/replay`, matching the command
above. If you chose another `--output-dir`, replace that prefix in every path.

```sh
# Llama A/B and critical-instruction counts, contrasts and confidence intervals.
python3.12 -m json.tool artifacts/replay/results/llama-critical.json

# Fresh 600-response Nemotron A/B counts and paired estimate.
python3.12 -m json.tool artifacts/replay/results/nemotron.json

# Seven-condition panel rates and planned contrasts.
python3.12 -m json.tool artifacts/replay/context7/quarantined-scores/summary.json

# List the supporting analysis outputs and their error logs.
ls artifacts/replay/results/
```

Expected headline detections: **Llama A 59/300, B 37/300; Nemotron A 171/300,
B 134/300**. The panel has 36 suites per condition; all planned contrast
intervals include zero. `results/context7.json` is a replay log containing
multiple JSON records; use the panel's `summary.json` above for its metrics.

### Inspect the original responses (TA / grader)

The replay extracts the original evidence without modifying it. Open these files
as text; **do not run the generated Python suites**. Only the trusted replay
scripts should execute on your computer.

| Study | Raw evidence under `artifacts/replay/` | How to identify a response |
| --- | --- | --- |
| Llama A/B, 600 responses | `llama/primary/evidence/**/backend-output.json` | The `text` field is the original backend response. The adjacent `receipt.json` has a `request_id` ending in task/condition/seed. Adjacent `suite.py` is the extracted suite, not the original response envelope. |
| Fresh Nemotron A/B, 600 responses | `nemotron/nvidia-responses/NNNN.response.json` | The original API envelope contains `choices[0].message.content`. The matching `NNNN.intent.json` identifies task/condition/seed through `request_id`; `prepared-plan.json` retains the request messages. |
| Nemotron seven-condition panel, 252 responses | `context7/nvidia-responses/NNNN.response.json` and `context7/collected-outputs.jsonl` | Original API envelopes are retained. Each JSONL row also records `request_id`, `task_id`, `condition`, `seed`, `content` and provenance hashes. |

`NNNN` denotes the zero-padded request index; `**` denotes nested directories.
For a quick read-only preview of one original response from each study:

```sh
python3.12 - <<'PY'
import json
from pathlib import Path

root = Path("artifacts/replay")  # Change this if you chose another output directory.
index = 0  # Change to 1, 2, ... to inspect other responses in each study.

llama = sorted((root / "llama/primary/evidence").rglob("backend-output.json"))[index]
receipt = json.loads(llama.with_name("receipt.json").read_text())
print("\nLLAMA:", receipt["request_id"], "\nFile:", llama)
print(json.loads(llama.read_text())["text"])

for study in ("nemotron", "context7"):
    folder = root / study / "nvidia-responses"
    response = sorted(folder.glob("*.response.json"))[index]
    intent = response.with_name(response.name.replace(".response.json", ".intent.json"))
    print("\n" + study.upper() + ":", json.loads(intent.read_text())["request_id"])
    print("File:", response)
    print(json.loads(response.read_text())["choices"][0]["message"]["content"])
PY
```

These previews read saved responses; they do not call a model or execute test code.
For scored Nemotron outcomes by request, inspect
`artifacts/replay/nemotron/standalone-scores/scores.csv`. Raw responses and
scoring outcomes are separate evidence. The additional Nemotron run under
`llama/nemotron` is historical, not the fresh 171/134 study above.

The C/D and one-task pilot analyses in this packet use scored dispositions or
projected receipt fields; their complete raw execution archives remain in private
team custody. See the [evidence-depth explanation](docs/operations/reproduction.md#what-a-replay-establishes).
For blinded panel material review, use the materials-only review package before
opening outcomes; replay does not complete the outstanding human reviews.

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
