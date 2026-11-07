# Scoring records and paired analysis

The scorer reads retained evaluator evidence and never executes generated Python.
The implementation and tests establish a software contract. They are fixture
evidence, not a development pilot or held-out research result. Evaluation remains
disabled under the [research contract](protocol.md) until the required freezes and
human reviews are complete.

## Scoring boundary

[`EvaluationRecord`](../../src/test_anchoring/scoring/records.py) identifies one
generation by `run_id`, `task_id`, `condition`, `seed`, `suite_sha256`, and a
`generation_record` reference. The referenced immutable generation record must
retain model/tokenizer revisions, prompt/protocol/environment hashes, source commit,
timestamp, and request/attempt provenance. `run_id` binds the record to its analysis
manifest; records from different model runs cannot be pooled. Digests refer to the
original bytes, including invalid output. The scorer does not repair or trim them.

`permitted` records the evaluator's completed protocol screening. An unresolved
screen is `null`; `false` means forbidden tests. An invalid triage record supplies
`invalid_reason` (`empty`, `malformed`, `forbidden`, `over_limit`, or `timeout`) and
omits execution evidence. It cannot simultaneously claim permitted execution.
The reference and designated defect use the same `ExecutionEvidence` fields:

| Field | Meaning |
| --- | --- |
| `status` | `passed`, `failed`, `invalid`, `timeout`, or `infrastructure_error` |
| `collected`, `passed`, `failed`, `skipped` | Nonnegative case counts, including parameterized cases |
| `trusted_outer_completion` | Completion established by the trusted outer runner |
| `suite_sha256`, `implementation_sha256` | Lowercase SHA256 digests of the retained inputs |
| `runtime_provenance` | Nonempty mapping linking the retained runner evidence and environment |
| `reason` | Required explanation for invalid, timeout, or infrastructure status |

A passed execution requires 1–10 collected cases, all passing, no skips, and trusted
outer completion. A failed execution needs a failed case and complete counts. A
process exit code alone is insufficient. The field names agree with T002, while
the scorer remains usable without importing an executor. These records do not
prove isolation; the runner must establish and retain that evidence separately.

A score of 1 requires permitted tests, every reference case passing, a failed
designated-defect execution with the same case count and no skips, and explicit
`designated_valid_input` attribution. `attribution_evidence` must identify the
reviewed valid input and designated faulty behavior. An unexpected exception on a
valid input can qualify under that same attribution rule. An unexplained failure
cannot qualify merely because the defect process failed.

Completed empty, malformed, forbidden, over-limit, timed-out, and reference-failing
suites score 0. A non-detecting defect execution or resolved `not_designated`
attribution also scores 0. Missing evidence, infrastructure failure, untrusted outer
completion, and unresolved attribution remain unresolved. They block an estimate;
we cannot silently convert them into model zeros or omit them from the denominator.
Confirmed invalid triage is already a completed model zero and needs no execution.

Keep raw attempts outside the scoring table. An infrastructure retry uses the same
stored output under the frozen retry policy. Select one resolved assessment for the
cell while retaining its retry history; duplicate rows are rejected, so retries
cannot become additional samples. No quality-based regeneration is permitted.

## Expected cells and the primary estimate

[`AnalysisManifest`](../../src/test_anchoring/analysis/paired.py) declares `run_id`,
`evidence_kind`, `model`, `task_ids`, `seeds`, and `provenance_record` before scoring.
The provenance reference links the frozen manifest and the full generation/evaluator
contracts. Declare expected tasks from the frozen selection, never from the records
that happened to finish. The manifest expands every task across A/B and every seed.
Missing cells, even an entirely missing task, block the final estimate. Duplicate,
unexpected, secondary-condition, or mixed-run records are errors.

`heldout_primary` requires exactly 100 tasks, seeds 11, 22, 33, and the registered
primary Llama model. `development` permits up to 20 tasks, including a one-task pilot.
`fixture` permits small known-answer examples. Development and fixture output always
states that it supports no held-out hypothesis conclusion, even if its numerical
decision rule is met. Supplying a label is not scientific validation: the selection,
development/evaluation separation, and freeze still need their required review.

BDR is the mean of all 300 binary outcomes per primary condition. Delta is A minus B
in percentage points. The estimator resamples 100 task clusters with replacement
10,000 times using a local `random.Random(42)` generator, retaining every seed and
both conditions together. Each task has the same number of repetitions; incomplete
tasks cannot receive a smaller denominator or different weight. Task IDs are sorted
before resampling, so row order does not change the result. Integer success counts
are summed before division to preserve the exact inclusive 5 pp threshold.

The 95% interval uses the 2.5th and 97.5th percentiles with linear interpolation at
index `(n - 1) * p` of the sorted bootstrap draws. Support requires delta >= 5 pp
and the lower confidence bound > 0. Otherwise the conclusion is “not supported”; a
zero-crossing interval does not establish equivalence. Detection loss alone does
not establish anchoring. C/D, model replication, real defects, mutation, and direct
assertion evidence remain separate analyses under the [feedback design](feedback-design.md).

## Use and failure handling

Both dataclasses accept JSON-compatible dictionaries through `from_dict`; use
`dataclasses.asdict` to serialize them. The records input is a JSON list, with one
`EvaluationRecord` per expected cell. From the repository root:

```sh
PYTHONPATH=src /absolute/path/to/primary/.venv/bin/python -m test_anchoring.analysis manifest.json records.json
```

The command only reads inputs and writes the estimate to stdout. Missing or
unresolved cells produce a structured `blocked` report on stderr and exit status 2,
with no partial estimate. Malformed inputs also fail with status 2. Save the output
alongside the exact input manifests and retained provenance; the command does not
overwrite any inputs. The estimate includes condition denominators, score reasons,
evidence kind, bootstrap settings, interval convention, and decision interpretation.

The manifest for a two-task fixture has this shape; its provenance reference is a
fixture label, not a claim that a model run occurred:

```json
{
  "run_id": "fixture-run",
  "evidence_kind": "fixture",
  "model": "meta-llama/Llama-3.1-8B-Instruct",
  "task_ids": ["fixture-1", "fixture-2"],
  "seeds": [11, 22, 33],
  "provenance_record": "fixture-only; no model output"
}
```

## Separate secondary summaries

[`secondary.py`](../../src/test_anchoring/analysis/secondary.py) exposes two independent
summaries. Neither modifies a primary record or contributes rows to its estimator.
The mutation summary covers one suite/task. It excludes the designated defect and
invalid/equivalent mutants with reasons, counts timeouts as observed non-kills, and
retains infrastructure missingness. Invalid or reference-failing suites score 0;
a task with no eligible mutants has no mutation score and an explicit exclusion
reason. Later cross-task analysis must retain task weighting and report exclusions.

The assertion summary takes the full expected suite population, the audited subset,
and adjudicated assertion labels. It reports both suite and assertion denominators,
including audited empty/invalid suites, unsampled suites, ambiguous labels, and
unauditable assertions. It does not annotate assertions or verify the required two
independent human reviews. Those obligations remain with T010/T018.

## Known-answer validation

`make check` discovers the nested scoring and analysis tests. The fixtures check
all invalid-suite reasons, trusted completion/counts, designated-defect attribution,
and unresolved infrastructure. The paired examples check sign, null interpretation,
exact 5 pp behavior, a zero lower bound, duplicate/missing pairs, whole missing tasks,
and repetition weighting. A two-task example has task differences of +2/3 and -1/3,
so its mean is 100/6 pp and its cluster-bootstrap endpoints are -100/3 and 200/3 pp.
These numbers are known answers for software validation only. No model output is
executed and no research conclusion follows from these fixtures.
