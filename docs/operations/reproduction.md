# Reproduction from retained artifacts

## Offline replay for graders

Extract the submitted `Team-18-Reproduction.zip` and open `START-HERE.md`.
The four evidence archives and the replay driver are bundled. From the
extracted folder, run this command with Python 3.12.

```sh
python3.12 replay.py
```

The quick run checks the archive hashes and recalculates the report statistics
from saved evidence. Open `replay/replay-summary.json` for the completed checks
and `replay/results/` for the results. `hosted-nemotron.json` checks the
600-response A/B study. `hosted-nemotron-context-panel.json` checks the
252-response Appendix C panel. To also run the original registered Llama A/B
scorer, use a fresh output directory and allow more time.

```sh
python3.12 replay.py --full --output-dir full-replay
```

Both modes use Python's standard library and work offline. Their scope is the
retained evidence from the original model generation and isolated assessment.
The checkout commands below cover the underlying scorer and development
workflow.

The [archived grader runner](grader-replay.py.txt) preserves the exact bytes of
`replay.py` from the grader ZIP. To rebuild a package, copy it as
`replay.py` next to the four evidence archives in the package's `archives/`
directory. Use the submitted `Team-18-Reproduction.zip` for grader replay.

### Trace a saved Llama response

After the replay, run this from the same folder to find the backend response
and its receipt for task `Mbpp/56`, condition `A`, seed `11`. Set `root` to
your replay output folder if you used a different name. Change `suffix` to
look up another task, condition, and seed.

```sh
python3.12 - <<'PY'
from hashlib import sha256
from pathlib import Path
import json

root = Path("replay/evidence/primary/evidence")
suffix = "/Mbpp/56/A/11"
for response in root.rglob("backend-output.json"):
    receipt = response.with_name("receipt.json")
    record = json.loads(receipt.read_text())
    if record["request_id"].endswith(suffix):
        if sha256(response.read_bytes()).hexdigest() != record["backend_output_sha256"]:
            raise SystemExit(f"Response checksum differs from receipt: {response}")
        print(record["request_id"], response, receipt, sep="\n")
        break
else:
    raise SystemExit(f"No saved Llama response for {suffix}")
PY
```

Open the response JSON as text and look at its `text` field to see the original
model response. The last parts of the receipt's `request_id` identify the task,
condition, and seed.

For the full evaluation roster, see the [dataset index](../research/dataset.md).
The [Mbpp/56 v2 repair record](../../records/curation/evaluation-v1/mbpp-56-repair/README.md)
and [replay accounting](../../records/reproduction/primary-ab/replay.md)
explain how six successor requests joined the 594 original requests.

### Trace a saved Nemotron response

After the quick or full replay, run this from the extracted grader ZIP folder
to find `Mbpp/612`, condition `A`, seed `33` in the hosted A/B study. For the
Appendix C panel, use `hosted-nemotron-context-panel Mbpp/268 U1 11` in place
of those four arguments. Change `Path("replay")` if you used another output
directory.

```sh
python3.12 - hosted-nemotron Mbpp/612 A 33 <<'PYTHON'
from hashlib import sha256
from pathlib import Path
import json
import sys

study, task, condition, seed = sys.argv[1:]
seed = int(seed)
root = Path("replay") / study
requests = json.loads((root / "prepared-plan.json").read_text())["requests"]
matches = [
    (index, row["request_id"])
    for index, row in enumerate(requests)
    if (row["task_id"], row["condition"], row["seed"]) == (task, condition, seed)
]
if len(matches) != 1:
    raise SystemExit(f"Expected one saved request, found {len(matches)}")
index, request_id = matches[0]
cell = root / "nvidia-responses" / f"{index:04d}"
response = cell.with_suffix(".response.json")
receipt = cell.with_suffix(".receipt.json")
record = json.loads(receipt.read_text())
if record["request_id"] != request_id:
    raise SystemExit(f"Receipt has a different request ID: {receipt}")
if sha256(response.read_bytes()).hexdigest() != record["response_sha256"]:
    raise SystemExit(f"Response checksum differs from receipt: {response}")
print(request_id, response, receipt, sep="\n")
PYTHON
```

Open the response JSON as text and read `choices[0].message.content` for the
provider's original completion. The adjacent receipt identifies the request
and records the returned model, usage, and finish reason.

## Replay from a source checkout

The inexpensive path reads retained JSON and raw suite bytes; it never executes
research code or calls a model. Follow the external review prerequisite in
[artifact scoring](artifact-scoring.md). For one fully resolved primary manifest:

```sh
python -m scripts.reproduce --root "$ARTIFACT_ROOT" \
  --plan plan.json --reviewed-plan-sha256 "$PLAN_SHA" \
  --snapshot snapshot.json --reviewed-snapshot-sha256 "$SNAPSHOT_SHA" \
  > primary-estimate.json
```

The command delegates to the existing paired task-cluster bootstrap and registered
A minus B decision rule. It refuses all missing/unresolved cells in the selected
manifest, including C/D cells when present. It refuses secondary-panel manifests;
their eventual analyses belong to T019. Held-out primary estimates require the
registered primary model, 100 tasks and all three seeds. A separate Mistral run
is not relabelled the primary estimate. Repeating the command on the same reviewed
bytes produces the same output and does not modify artifacts.

## Held-out primary A/B headline

Add `--primary-ab-only` to the replay command to report the registered A/B
estimate while C/D scoring or secondary analyses are pending. This mode requires
the original prospective version-3 held-out Llama plan with all 1,200 frozen
cells, current batch release and current two-human material acceptance on all
120 frozen tasks, including development. All 600 A/B cells must resolve. The
output records the full manifest identity and denominator alongside the scoped
headline. The existing metric, seed pairing, bootstrap and interpretation rule
apply. T072 covers independent A/B replay. Assertion audit, C/D and secondary
analyses, the final package and sign-off have their own requirements.

For the specifically registered November 27 prospective Llama A/B run, use a
version-3 scoring plan with the version-2 review timing freeze and current
version-2 disposition snapshot. The snapshot identifies the same frozen
automated qualification or exact blinded flag resolution used for generation.
The collector checks the entire frozen allocation before accessing backend
output or suites. An eligible allocation must replay against its own original
generation authorization from its retained checkout. Keep other allocations'
artifacts outside that snapshot. A partial replay cannot produce the 600-cell
headline.

To replay a complete November 27 prospective campaign retained in separate
allocation checkouts, use the independently reviewed campaign index.

```sh
python -m scripts.reproduce --root "$CAMPAIGN_ROOT" \
  --campaign campaign.json --reviewed-campaign-sha256 "$CAMPAIGN_SHA256"
```

The campaign root contains the index and its distinct, nonnested allocation
directories. A version-1 campaign index has these fields.

- `version` is 1. `manifest_sha256` is the canonical SHA-256 of the full
  1,200-request prospective manifest.
- `review_timing` contains the exact `freeze` and current `state` file references
  shared by the scoring plans in all listed checkouts.
- `allocations` lists the retained checkouts in frozen batch order. Each entry
  has a campaign-relative `checkout`, its exact `shards` list, and `plan` and
  `snapshot` references relative to that checkout. `execution` is null when
  the snapshot has no assessments. Otherwise it contains the original
  `authorization` and `inputs` file references for evaluation execution.

All file references contain `path` and `sha256`. Verify original custody and
publication authority before accepting the index. The reader checks every
selected checkout, release, shard group and attempt before opening outcomes.
The execution schedule must bind the frozen reference and defect. Every indexed
input must match the selected response admission and suite digest, and execution
receipts must match that checkout's authorization and input index. Omitting a
held or missing allocation still leaves its cells
in the fixed denominator and blocks the headline. The replay cannot execute
suites or activate research. The reported result binds the campaign and
manifest digests and uses the existing paired estimator.

### Mbpp/56 successor replay

Use the same command with a reviewed version-2 campaign index for the approved
Mbpp/56 repair. The top-level `manifest_sha256` and `review_timing` pin the
original campaign. `allocations` lists the seven released original scopes in
frozen order and omits the held Mbpp/56 v1 shard. The `successor` object holds
its own `manifest_sha256`, `review_timing` and a single `allocation` in the
same format as the original entries. Its checkout retains the separately
frozen six-cell Mbpp/56 v2 run with its exact qualification, disposition,
generation and assessment evidence.

Replay requires 594 original A/B cells and the six corresponding successor
cells. Every other original task, including development, must meet its
original release requirement. The successor must meet its own release
requirement. The replay returns the two source manifest and allocation
identities and the six request and material replacements alongside the same
600-cell primary estimate. A missing or unresolved cell blocks the estimate.

## Inert fixture rehearsal

Use the pinned development environment described in
[repository standards](repository-standards.md). These commands create a **new**
directory with synthetic receipts and deliberately non-executable suite text.
The helper reuses regression fixtures; it does not simulate a real PACE run, human
review or trusted execution. Only for this labelled fixture may the helper's hashes
stand in for the reviewed index:

```sh
REHEARSAL=$(mktemp -d)
python -m scripts.reproduce.fixture --directory "$REHEARSAL/artifacts" \
  > "$REHEARSAL/identities.json"
PLAN_SHA=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["plan_sha256"])' "$REHEARSAL/identities.json")
SNAPSHOT_SHA=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["snapshot_sha256"])' "$REHEARSAL/identities.json")
python -m scripts.scoring --root "$REHEARSAL/artifacts" \
  --plan plan.json --reviewed-plan-sha256 "$PLAN_SHA" \
  --snapshot snapshot.json --reviewed-snapshot-sha256 "$SNAPSHOT_SHA" \
  > "$REHEARSAL/cells.json"
python -m scripts.reproduce --root "$REHEARSAL/artifacts" \
  --plan plan.json --reviewed-plan-sha256 "$PLAN_SHA" \
  --snapshot snapshot.json --reviewed-snapshot-sha256 "$SNAPSHOT_SHA" \
  > "$REHEARSAL/estimate.json"
python -m unittest tests.scoring.test_artifacts tests.reproduction.test_cli -v
```

Expect six scored fixture cells, one completed invalid zero and three observations
per condition. The estimate remains explicitly labelled fixture evidence. The
regressions also cover partial sets, attribution gaps, changed inputs, foreign and
duplicate IDs, execution identity, secondary reuse and repeatable output.

For a clean temporary checkout, clone the exact reviewed implementation commit into
another new temporary directory, check out that commit detached, and repeat these
commands there using the existing pinned environment. Record the actual commit,
commands and outcome in the task PR. Do not describe this engineering rehearsal as
the T021 headline reproduction or independent human verification.

## Research handoff still required

T021 later requires a fresh checkout, retained real evidence and checksummed private
artifact access for graders, verified by a human other than the original implementer.
Keep actual reproduction receipts under that task's ownership. T018/T019 must first
resolve the full planned workload and analyses; passing this fixture does not complete
those tasks or replace the November 19 readiness / November 26 recovery decisions.

Generation reproduction is a separate, expensive path through the frozen generation
manifest, exact model/tokenizer/environment revisions, approved licenses and compute
budget, with authorized isolated evaluation. Neither command above grants permission
for downloads, GPUs, retries, new execution, review waivers or source repair. Preserve
raw artifacts, failed attempts and the original denominators throughout.
