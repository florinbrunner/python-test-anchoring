# Frozen evaluation runtime

T041 and T047 prepare an offline command around the existing [primary and secondary
adapters](inference.md). It supplies no activation records and establishes no actual
Mistral runtime compatibility. No job, download, license acceptance, model load or
generated Python execution was performed for this preparation. The tests use trusted,
authored inert fixtures; their text is retained as data and never executed.

## Admission and layout

Run the command from its reviewed course checkout using the separately frozen
inference interpreter:

```sh
python -s -m scripts.evaluation.run check --root /home/hice1/fbrunner3/python-test-anchoring/checkouts/evaluation-RUN
python -s -m scripts.evaluation.run run --root /home/hice1/fbrunner3/python-test-anchoring/checkouts/evaluation-RUN
```

`check` validates records without importing GPU libraries, testing compatibility,
reserving compute or generating text. `run` additionally requires its exact Slurm
job (or a pre-authorized startup binding) and performs the runtime checks. Neither command submits or controls jobs.
These are prepared commands, not permission to activate evaluation.

The lead must validate the meaning and provenance of the evidence before publishing
activation records. Hash agreement binds bytes; it does not authenticate human
approval or prove a scientific freeze. T013, required two-human dataset/defect
validation, affirmative compute evidence, model licensing and a separately approved
inclusive evaluation budget remain required. The shared future prompt instruction
record is preparation input; it authorizes no run and does not change historical
pilot inputs or results.

The runtime uses the existing adapter gates without modifying their validators:

| Route | Generation gate | Model and retained output |
| --- | --- | --- |
| `primary` | `config/freeze/generation-authorization.json` | Registered Llama; `records/runs/generations/<manifest-hash>/` |
| `second-model` | Same fixed gate, in a separate reviewed course checkout | Registered Mistral; separate manifest and output identity |
| `secondary` | `config/freeze/secondary/generation-authorization.json` | Registered primary Llama; `records/runs/secondary-generations/<manifest-hash>/` |

The primary and second-model manifests must contain every frozen evaluation task,
condition and seed specified by the bound research configuration. Each allocation
selects an explicit reviewed nonempty shard subset. Selection does not shrink the
full population. The secondary adapter retains its full 252-cell schedule: 72 exact
primary A/B receipt reuses and 180 explicit calls across the seven conditions. It
verifies all original source receipts before any new call. Every reused cell has
its own panel identity and one original generation identity; no new suite or attempt
is created for it. Mistral cannot replace the primary model in that panel.

## Required runtime records

The selected generation authorization must bind the exact file hash of
`config/freeze/evaluation-runtime.json` in its `evidence`, alongside the existing
affirmative compute preflight and human/run evidence. The runtime has exactly these
fields; this document is a contract, not a shipped approval record:

| Field | Required meaning |
| --- | --- |
| `version`, `approved` | Integer `1` for an exact job or `2` for startup binding; affirmative lead-published approval |
| `route` | `primary`, `secondary` or `second-model` |
| `course_root`, `checkout` | Exact course namespace and this ordinary, canonical checkout |
| `environment` | `{path, sha256}` for the existing frozen environment format; matches the manifest model digest |
| `checkpoint` | Exact format, course snapshot, upstream revision URL and complete file inventory described below |
| `compatibility` | Separate `{path, sha256}` reference, also bound by generation authorization |
| `budget` | Separate `{path, sha256}` reference, also bound by generation authorization |
| `job` | Exact job identity or explicit startup template, with bounded resources described below |
| `shards` | Sorted unique subset of the unchanged manifest's shard numbers |
| `expires_at` | Future integer Unix timestamp; checked again before new effects |

The compatibility record must exactly contain `version: 1`,
`evidence_type: evaluation_runtime_compatibility`, `verified: true`, and the exact
`model`, `checkpoint`, `environment` and `hardware` objects. Hardware is
`{gpu_type: a100, gpus: 1, cpus: 8, memory_mb: 32768}`. Actual CUDA visibility must
show one A100 with at least 40 GB and BF16 support. The existing environment verifier
checks the actual course interpreter, Linux/x86_64, glibc, lock and complete installed
distribution inventory before heavyweight imports. A boolean alone is not evidence
of a real verification: the lead must review the underlying experiment and provenance.
No such Mistral verification is supplied here.

Two explicit checkpoint formats are prepared. Both require separately bound actual
model/layout/environment/hardware compatibility; selecting a format grants no access,
license, download, copy, export or run permission.

- `huggingface-safetensors-export-v1` retains an ordinary, flat course directory named
  for the exact pinned model/tokenizer revision. `upstream_revision_url` identifies
  the corresponding Hugging Face revision. `files` maps every filename to
  `{sha256, bytes, upstream_oid, kind}`. Every byte and Git/LFS object identity,
  exact membership, safetensors index and Llama/Mistral architecture are checked.
  Required files are `config.json`, `tokenizer.json`, `tokenizer_config.json` and
  `model.safetensors.index.json`, plus indexed shards. Only JSON, safetensors and
  optional `tokenizer.model` files are admitted. Symlinks are refused.
- `llama-pinned-huggingface-cache-v1` adds `blob_root` and reuses the unchanged
  [pilot verifier](../../scripts/slurm/pilot.py) for the already observed Llama
  snapshot. Its sole admitted model root is
  `/storage/ice1/6/2/fbrunner3/tid-lab/cache/huggingface/hub/models--meta-llama--Llama-3.1-8B-Instruct`,
  with `snapshots/0e9e39f249a16976918f6564b8830bc894c89659` and its model-local
  `blobs` directory. The complete six metadata files and four pinned shard names
  are required. The helper validates all bytes, upstream objects and stable opened
  file/link identities, admitting only model-local links and the four exact observed
  shared-store targets. The checkpoint and shared store are read-only. Primary and
  secondary Llama routes can use this cache without an additional course export.

Unknown roots, revisions and formats, native Mistral layouts, changed bytes and
escaping or substituted links fail closed. Actual Mistral native layout and runtime
compatibility remain unverified; flat-route fixtures supply no such evidence.

The budget record has exactly `version: 1`, `evidence_type: evaluation_budget`,
`approved: true`, `inclusive: true`, positive integer `total_gpu_seconds` and
nonnegative integer `prior_gpu_seconds`. It is separate from the pilot budget and
must cover startup, failed allocations and all selected evaluation allocations.
All three routes share this budget and the same course state directory. An uncertain
or changed budget requires lead reconciliation; the command never grants more time.

A successor with retained reservations under an earlier budget uses budget
version 2. It has the same fields and a nonempty `predecessor_accounting` list
of ordinary `{path, sha256}` evidence references. T013 independently reviews
and binds every referenced record to the successor generation authorization.
Each record has `version: 1`, `evidence_type: evaluation_reservation_accounting`,
`approved: true`, `job_id`, `reservation_sha256`, `scheduler_accounting_sha256`,
`terminal_state`, `exit_code`, `elapsed_seconds` and `reserved_gpu_seconds`.
The scheduler digest identifies the independently checked terminal Slurm
accounting kept in private custody. The reservation digest covers the exact
retained file, including its original job, runtime and budget identities.

Under the existing course lock, every earlier-budget reservation must match
one reviewed record. Each contributes its full reserved seconds, including
failed allocations. `prior_gpu_seconds` covers separately reviewed charges
outside the retained reservations. Include each charge once. The runtime
checks the same approved budget digest under the lock before reserving any
successor time. Keep all predecessor files in place.

After staging approved successor records, run the metadata-only check under
the existing read-only course lock before owner submission.

```sh
python -m scripts.evaluation.run check-reservations --root "$EVALUATION_CHECKOUT"
```

For primary and second-model checkouts, this reports prior, retained,
proposed and inclusive limit seconds. It reads the existing lock and fails
while a writer holds it. The panel uses its existing admission path, which
can examine retained suites for reuse. Job startup repeats the budget check
under the exclusive lock and publishes the new reservation if it passes.

## Ordinary bounded batch execution

The prepared [batch file](../../scripts/evaluation/evaluation.sbatch) requests one
A100, 8 CPUs, 32 GiB and at most 1 hour under `coc` / `coc-ice` / `coc-gpu` on
`ice-slurm`, with no requeue and the common `team18-evaluation` job name with Slurm's
singleton dependency. It is an ordinary non-held batch option. `job` contains `id`,
`cluster`, `principal`, `name`, `seconds`, `partition`, `account`, `qos` and the four
hardware fields above. `principal` is `fbrunner3`; `seconds` is 60 through 3600 and
must match the actual scheduler limit. A full-study fit within 1 hour is not assumed.

For version 2, the frozen, affirmatively approved runtime must set `job.id` to the
literal `bind-at-startup`. All other scope, manifest, input, environment, checkpoint,
compatibility, budget, shard and finite expiry bindings remain frozen before any
submission. The existing T013 generation authorization must bind those exact raw
runtime bytes. Preparation flags and task completion create no missing approvals.
After those separate gates, the ordinary prepared command is:

```sh
sbatch scripts/evaluation/evaluation.sbatch \
  /home/hice1/fbrunner3/python-test-anchoring/setup-43838b0c-e985-46aa-a423-e0c4e4b83b94/inference/bin/python \
  /home/hice1/fbrunner3/python-test-anchoring/checkouts/evaluation-RUN
```

This documents a future authorized owner action; T047 performs no submission. A
late queue start past `expires_at` refuses rather than extending approval. At startup,
the runtime selects the observed `SLURM_JOB_ID`, reserves the full allocation under
the common lock and exclusively publishes
`config/freeze/evaluation-job-binding.json` in that checkout. The binding retains the
raw runtime hash, raw generation-authorization hash, canonical manifest hash and
actual job profile. It never rewrites the frozen template or authorization. Read-only
scheduler checks then verify actual identity, ownership, resources and zero restarts
before any model construction. The same raw runtime identity is retained across
requests; current binding and authority bytes are rechecked before each new call.

An existing binding refuses every restart or job substitution. If publication stops
after the reservation but before the binding, that template's retained reservation
also refuses retry or another job. Neither failure refunds time. Reconciliation and
any later allocation need a separate reviewed checkout/scope; no controller submits,
retries or repairs jobs. Version 1 exact-ID records remain supported: use the same
batch file with `sbatch --hold`, bind the actual held ID in reviewed authority, and
release only under separately authorized lead integration. No release or cancellation
command is supplied here.

The command retains a single shared course lock throughout execution and refuses
another active writer. Before observing the actual allocation or constructing a
model, it publishes `state/evaluation-job-JOB.json` exclusively. This reserves the
job's entire wall time against the inclusive budget, including startup and failures.
Existing reservations are counted across every route. The existing read-only Slurm
check verifies ownership, exact resources, no restart and actual remaining time.
The command starts its monotonic observation clock before the scheduler query and
uses the actual remaining time and expiry to enforce a monotonic deadline
before constructing the backend and before every new call. Slurm enforces the hard
allocation limit. The runtime rechecks current frozen authority at every new call.
An observation failure retains the reservation and stderr; it never enables a retry.

Raw suites, attempts, backend output, failures and receipts retain the adapters'
exclusive publication and input checks. Malformed or empty output is retained;
quality never triggers repair or regeneration. Completed and reused artifacts replay
without model construction through the adapters. The same allocation cannot invoke
the runtime twice. A later separately authorized job can process other reviewed
shards or replay unchanged completed cells; any infrastructure receipt or unresolved
attempt remains retained and cannot become a favorable retry.

`state/evaluation-result-JOB.json` retains the exact job, full `expected_cells`,
`selected_cells`, returned/reused/completed/failed counts and receipts. `missing_cells`
is the full population absent from this invocation's returned receipts, including
unselected shards; `missing_selected_cells` counts only selected cells not returned.
These reports describe one allocation, not the completed study. Downstream scoring
uses the original full manifests and all raw receipts; it must not treat partial
allocation reports as reduced research denominators. An interrupted process may leave
only its reservation and partial adapter receipts; the original manifest still fixes
the full denominator. The CLI fails on a selected-cell shortfall or infrastructure error.

The batch stdout/stderr are `logs/evaluation-JOB.out` and `.err`; stdout includes
job identity and the ordinary scheduler description. After termination, the prepared
[accounting command](../../scripts/evaluation/accounting.sh) accepts that exact job
ID and retains `logs/evaluation-JOB.accounting.txt` and `.accounting.err` exclusively.
It queries accounting only. Preserve the terminal job/step states, exit codes,
elapsed time and allocated resources with all failure logs. If accounting is pending
or fails, retain that uncertainty for lead reconciliation. The conservative reservation
is not silently refunded or replaced by a successful-job-only total.

## Verification status

The [inert regressions](../../tests/inference/test_evaluation_runtime.py) exercise
the real admission and adapter routes with authored byte fixtures and an injected
backend. They check the complete panel mapping, exact second-family identity, raw
receipt replay, missing/no-go/disabled authorization, separate budget and compatibility
gates, partial populations, allocation charges, one-writer exclusion, actual scheduler
resource rejection, shard selection and deadline refusal. They also verify flat checkpoint content/upstream identities, native Llama delegation,
escaping/changed links, immutable startup bindings, partial-publication refusal and
canonical shared-lock refusal. The real model/environment and
cluster checks remain future authorized evidence, distinct from these fixtures.
Checkpoint identity excludes access time, so an ordinary read changing atime is
accepted while inode, size, modification time, change time and content changes
are refused.
