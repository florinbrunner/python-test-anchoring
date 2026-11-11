# Offline generation

T003 prepares requests and captures raw model output. Its tests use fake tokenizers
and backends; they establish engineering behavior, not model access or research
results. T001 supplies generation-only data, T004 supplies compute evidence, and
T006 assembles the approved development pilot. Completing these engineering tasks
does not by itself authorize a run.

## Preparation

`src/test_anchoring/inference/manifest.py` accepts only T001's public fields:
task ID, split, specification, entry point, signature, imports, domain and output.
B and D additionally receive the designated implementation. References, witnesses,
hidden tests and evaluator metadata are rejected before tokenization. The required
interface is `from implementation import <entry_point>`, matching T002. Each task's
public contract and material digest agree across conditions; B and D have identical
implementation bytes. C and D append the same critical instruction.

Call `make_manifest` with explicit model and tokenizer commit revisions, the chat
template SHA256, frozen environment SHA256, instruction record and sanitized
bundles. Each bundle row has `condition`, `material_sha256` and `bundle`. T001's
default `generation_bundle` gate must supply approved bundles for a real run;
its preparation mode is exclusively for engineering checks before human validation.
The material digest is provenance for the complete curated record and never exposes
its evaluator content to the model. Hashes do not authenticate human approval.

The manifest sorts task IDs, then A/B/C/D, and schedules all three registered seeds
(11, 22 and 33) for every included cell. Shard size is explicit and immutable.
Request IDs include run, task, condition and seed. Each request contains exactly one
fresh system/user exchange, rendered prompt bytes and SHA256, exact token IDs and
their count. Prompt plus output must fit 8,192 tokens; excess input is rejected,
never truncated. Settings remain temperature 0.7, top-p 0.95 and 4,096 output tokens.

`config/inference/prompt-contract.json` is a proposed engineering prompt contract
for the approved restricted pytest language. It is not a frozen research prompt.
The lead must review and record the exact prompt wording before affected runs;
T009 freezes the evaluation prompt. No examples or execution feedback are inserted.
The primary adapter accepts A/B/C/D only. The separate secondary path below uses
T009's versioned preparation contract and its own reviewed manifest and launch
records; it cannot silently map a control onto a primary condition.

## Admission and runtime

No activation records are included in this implementation. The trusted lead/run
driver publishes reviewed records at these fixed paths:

| Purpose | Manifest | Authorization |
| --- | --- | --- |
| Development pilot | `records/pilot/generation-manifest.json` | `records/pilot/generation-authorization.json` |
| Evaluation | `config/freeze/generation-manifest.json` | `config/freeze/generation-authorization.json` |

Authorization has exactly `version: 1`, `purpose`, `manifest_sha256`,
`research_sha256` and `evidence`. Manifest and research hashes cover the exact file
bytes. Each evidence reference has `path` and `sha256`; at least two distinct reviewed
records are required, under `records/` or `config/freeze/`. Exactly one is a
`compute_preflight` record with `launch_authorized: true`. A no-go record, including
`records/compute/2026-11-07-preflight.json`, cannot activate generation. Historical
records remain historical: a future go requires a new reviewed, hash-bound record.
The remaining evidence must establish the actual data/human approval and run budget.
Its scientific meaning is checked by the lead before publishing authorization,
following T002's reviewed-record boundary, rather than inventing agent signatures.

Admission checks record hashes, approved checkpoint, registered settings and task
split. Evaluation additionally requires `evaluation_enabled: true`. The manifest
hash binds environment, tokenizer, instruction and schedule provenance. Required
licenses, current access, two-human dataset validation, model cache integrity,
actual environment and wall-time/GPU budget still need real verified evidence.
The current one GPU-hour pilot ceiling is not permission to bypass those gates.

`run_shard(root, purpose=..., shard=..., backend_factory=...)` admits one fixed shard.
The factory is called lazily, only after current authorization passes and a durable
attempt is reserved. The trusted run driver must enforce the approved Slurm resource
and time limits and construct the engine from verified local files. There is no
model-loading command, download, remote API call or GPU launcher in this package.

The injected `VllmBackend` accepts an already configured engine, `ChatTokenizer`
and `SamplingParams` constructor. The driver must use pinned local model/tokenizer
snapshots, frozen environment, bfloat16, no quantization, `max_model_len=8192` and
`generation_config="vllm"`. The latter avoids model-repository generation defaults
silently changing settings. Remaining sampling defaults come from the frozen runtime
version. The adapter sets one output, temperature, top-p, token limit and seed for
each request; it checks the live chat rendering/token IDs before generation and sends
the exact IDs to vLLM. It never adds chat history or special tokens a second time.
See the [vLLM offline inference documentation](https://docs.vllm.ai/en/stable/getting_started/quickstart/)
and [LLM API](https://docs.vllm.ai/en/stable/api/vllm/entrypoints/llm/).

## Output, replay and evaluation handoff

Artifacts live under `records/pilot/generations/<manifest-hash>/` for development
or `records/runs/generations/<manifest-hash>/` for evaluation. The directory name
uses the canonical manifest SHA256; authorization separately records the file SHA256.
Each ordinal has `attempt.json`, raw `backend-output.json`, `receipt.json` and,
when generation completes, exact `suite.py` bytes. Infrastructure errors also retain
`failure.json`. These files are artifacts to register in the storage ledger, not
an instruction to commit bulk output. Never execute or import `suite.py` on the host.

One nonblocking filesystem lock serializes writers for a manifest on the same POSIX
filesystem. Files publish atomically without replacement. Run each manifest from one
approved output filesystem; copying it onto another machine is not distributed locking.
Remote queue ownership and the approved run driver prevent competing launchers.

Completion replay verifies attempts, receipts and raw output hashes, then reuses them
without backend calls. An incomplete attempt stops replay before model construction;
an infrastructure failure is retained and stops the shard. Neither causes implicit
resampling. The lead must reconcile an interrupted or failed attempt and document any
authorized infrastructure retry as a separate attempt/run while retaining the original
denominator. Never remove an attempt to make replay continue. Reauthorization occurs
before each new request, so changed or withdrawn records stop further generation.

Empty, malformed and fenced responses are completed outputs and remain byte-for-byte
intact. No extraction, suite repair, quality check or execution happens here. Raw token
IDs, finish reason and stop reason are retained. T002's execution-input index can refer
to the receipt's `request_id` and `suite_sha256`; an infrastructure receipt with a null
suite hash is unresolved, not a completed zero-score test suite. T006 constructs and
reviews that index separately and performs all generated-code collection/execution
inside verified isolation.

## Secondary freeze and admission

[`secondary.py`](../../src/test_anchoring/inference/secondary.py) consumes T009's
[`prepare_task`](../../prompts/secondary.py) contract. `make_secondary_manifest`
accepts 12 public panel entries, each with `public`, `contexts`, `category_index`,
`category_rank` and `material_sha256`. It checks every entry before calling the
supplied tokenizer. Four categories each contain three tasks in task-ID order;
the complete schedule retains all seven conditions and seeds 11, 22 and 33.
Exact block and rendered counts must match within each dose. Token IDs, prompt
bytes, block orders and the fixed 4,096 + 4,096 context budget are retained.

T013 freezes this schedule before primary outputs exist. The manifest therefore
pins the exact primary evaluation manifest file and canonical hashes, plus the
original request ID and ordinal for every A/B reuse. It does not require receipts
at preparation time. `primary_manifest_file_sha256` covers the actual serialized
primary file bytes, which may differ from its canonical object hash. Both are
verified at admission. Every A maps to primary A and every B1 maps to primary B,
with exact task, seed, public material, messages, rendered prompt, token IDs,
model/tokenizer/environment and sampling identity. The primary model is used;
`research.secondary_model` belongs to the separate second-model replication.

After T014, the lead publishes the secondary launch records at these fixed paths:

| Record | Path |
| --- | --- |
| Frozen secondary manifest | `config/freeze/secondary/generation-manifest.json` |
| Secondary authorization | `config/freeze/secondary/generation-authorization.json` |
| Reviewed original receipt inventory | `config/freeze/secondary/reuse-receipts.json` |

The authorization uses the existing version-1 schema and `purpose: evaluation`.
The same approved-model, registered-settings, affirmative compute-preflight,
research hash and `evaluation_enabled` checks apply. Its hash-bound evidence must
contain at least four distinct, canonical paths: the preflight, actual secondary
freeze, receipt inventory and human/run approval evidence. Exactly one record
has `evidence_type: secondary_freeze`, `method_id: all-feedback-v1`, `frozen: true`
and `manifest_sha256` equal to the secondary manifest's file hash. This record
binds the actual T012/T013 materials and tokenizer/environment freeze; the method
and template alone are insufficient. As on the primary path, the lead reviews
the scientific meaning of these records, including two-human validation,
licenses, actual feasibility and the inclusive run budget. No activation records
are added by this implementation.

The receipt inventory has `version: 1`, `secondary_manifest_sha256` and
`primary_manifest_sha256` (both canonical manifest hashes), and `receipts` with
exactly 72 entries. Each entry contains `request_id` and `receipt_sha256`, binding
the exact bytes of an original completed receipt. `authorize_secondary` verifies
all 72 sources before admitting any shard, including sources outside that shard.
It derives source paths from the validated primary manifest hash and ordinal,
checks the original attempt, raw output and suite, and rejects path aliases and
symlinked parents. Missing, interrupted, changed or infrastructure-failed sources
stop admission; they never become extra calls. Empty and malformed completed
outputs remain eligible for exact reuse. They are not repaired or executed.

`run_secondary_shard(root, shard=..., backend_factory=...)` uses the existing
immutable writer and rechecks admission before each new call. The 252 scheduled
cells comprise 72 reuses and 180 explicit new calls. A reused result has the
secondary cell's `request_id`, the original `generation_request_id`, `status:
reused`, the unchanged `source_receipt` and its `source_receipt_sha256`. It creates
no new generation attempt or suite. Consumers count each secondary cell once
and use the original generation ID when deduplicating generations or assertion
audit samples. New calls retain their frozen secondary ordinals and use
`records/runs/secondary-generations/<canonical-manifest-hash>/`; their receipts
and interrupted/failure behavior are the same as on the primary path. A shard
containing only reuses never constructs a backend.

The integration tests use synthetic tokenizers, authored inert text and temporary
review records. They establish engineering behavior only; actual tokenizer
feasibility, human validation, approved compute and the T013 freeze remain required.

## Prepared PACE pilot runtime

T029 supplies [`scripts/slurm/pilot.py`](../../scripts/slurm/pilot.py), an inertly
validated primary Llama driver, and a held
[Slurm script](../../scripts/slurm/pilot.sbatch). Neither has been run on PACE.
The [environment plan](../../records/compute/inference-environment-plan.json) pins
Python 3.11, Linux x86-64 with glibc at least 2.31, and the complete wheel-only
inference lock. Development and ordinary CI remain on Python 3.12. The Python 3.12
runtime candidate was rejected because its vLLM dependency constraints forced a
setuptools version with current advisories; no vulnerability was suppressed.

The inference lock has already resolved every target marker. Its advisory audit
checks every pinned distribution even on this Mac, after refusing markers and
index/include options that could hide packages. This is package-advisory coverage,
not Linux ABI, CUDA linking or GPU proof. The required dependencies CI check also
runs the target audit with Linux Python 3.11. Actual PACE glibc, CUDA driver and
runtime imports remain unverified. Install later with hashes, binary wheels and
`--no-deps` into a separate course environment without pip or user-site extras;
freeze the actual Python version, glibc version, prefix, complete installed package
map and lock hash. The driver compares that map against every target lock pin and
the live metadata. The exact environment-record file hash is the manifest's
`environment_sha256`.

The active driver and Slurm template use the approved home namespace
`/home/hice1/fbrunner3/python-test-anchoring`, matching T030's course layout:
`checkouts/pilot-home-v1` for a new versioned checkout and `venvs/inference` for the separate
interpreter. Preserve the original `checkouts/pilot` export; do not overwrite it.
The earlier scratch paths in the retained runtime and environment
plans are historical. They must not be copied into an active authorization. Before
launch, bind the actual home checkout, interpreter prefix, environment record and
script bytes in the reviewed runtime authorization. The home-path adaptation is
engineering preparation; it establishes neither installation success nor permission
to submit or release a GPU job. Existing data, model, compute and inclusive
one-GPU-hour gates still apply.

The concrete [runtime plan](../../records/compute/pilot-runtime-plan.json) proposes
one A100, eight CPUs, 32 GiB host RAM and at most one hour. A100 product memory is
at least 40 GB, but that does not establish current availability or the allocated
GPU's usable memory. The lazy factory checks one visible A100, at least
40,000,000,000 bytes and BF16 support. It preserves the approved dtype, context and
sampling settings. Mistral's native format remains outside this first driver.

Before launch, the lead binds the complete generation manifest to a reviewed
`records/pilot/runtime-authorization.json`. No affirmative record is shipped.
The record's exact fields are validated by `admitted_runtime`: course root and
checkout, job identity/resources, the inclusive budget, full shard schedule, expiry,
checkpoint provenance and environment reference. It must be included by hash in
`generation-authorization.json` evidence, alongside the existing human/run and
compute evidence. `environment` is a `path`/`sha256` reference to the frozen record;
its fields are `version`, `python`, `platform`, `machine`, `prefix`, `glibc`,
`lock_sha256` and the complete `packages` map.

`checkpoint` contains `snapshot`, `blob_root`, `upstream_revision_url` and a `files`
map. Each file carries its expected byte count, SHA256, independently verified
upstream object ID and `kind` (`git` or `lfs`). The driver checks Git blob identity
for small files and LFS SHA256 for weights, resolves only links directly into the
approved model blob directory, and verifies the index names every weight shard.
The complete observed ten-file Llama snapshot is required; missing or additional
files stop loading. Expected upstream identities must come from the pinned entitled
repository revision before activation; filling them from local bytes alone would
not establish provenance. Model/config/tokenizer files remain read-only. Writable
Hugging Face, CUDA, Torch/Inductor, Triton, vLLM, XDG configuration and temporary
caches go under the course root before any heavyweight import.

The operational sequence is deliberately one job: review the concrete plan, persist
its launch intent and budget reservation, submit the held script once, reconcile
its returned job ID, bind that ID in the reviewed runtime record, then release only
that held job. After updating the runtime authorization with the exact returned or
reconciled job ID and rebinding the generation authorization to its byte hash, run
`python -m scripts.slurm.pilot bind --root CHECKOUT`. `bind` writes the immutable
`state/pilot-allocation.json` first, then requires exactly one scheduler row for
that ID, the reviewed owner/name/resources/budget, `JobState=PENDING`, and
`Reason=JobHeldUser`. It never submits or releases. Only after it succeeds may the
lead release that exact ID. If verification fails after the allocation receipt
has been published, the held job remains available to
`python -m scripts.slurm.pilot cancel --root CHECKOUT`; cancellation rechecks the
recorded ID/name/principal before `scancel` and does not require active generation
authorization. Failures before receipt publication, including missing generation
authorization, do not provide this cancellation path. Pre-publication and lost
submission-identity recovery remain unfinished launcher work. A retry of `bind` is
idempotent for the same runtime/job/budget and refuses a different record. If the
`sbatch` response is lost, do not resubmit:
reconcile the unique job name and principal, proceed only with one exact matching
job ID, and stop with the job held if zero or multiple candidates remain. The
script's `#SBATCH` values
are literal, and `--no-requeue` prevents hidden restart allocations. `--export=NIL` avoids
Slurm's implicit login-environment import; the script sets `/usr/bin:/bin` as PATH
and uses an absolute course interpreter. The prepared driver uses
`/usr/bin/scontrol` and `/usr/bin/scancel`; verify these exact scheduler binaries
in the actual PACE preflight before launch. No T+ID environment is inherited. These are lead
integration steps under the existing budget, not extra human approval rounds.

Run the driver from the approved checkout with the course interpreter:

```sh
python -s -m scripts.slurm.pilot run --root /home/hice1/fbrunner3/python-test-anchoring/checkouts/pilot-home-v1
```

The driver checks actual `scontrol` job metadata, not just Slurm environment
variables. It requires the exact user, name, account/QoS, one-GPU allocation,
CPU/RAM/time limit and zero restarts/requeue. It reserves the immutable
`state/pilot-allocation.json` under a lock. The same bound job may replay retained
receipts; another job, changed or partial record stops for reconciliation. It cannot
submit jobs. The initial plan conservatively reserves all 3,600 GPU-seconds, including
startup, validation, failed attempts and model loading. Any manual partial-budget
retry needs retained accounting and a reviewed replacement plan; deleting the record
is never recovery.

A local deadline uses the earlier of runtime-authorization expiry and the
allocation remainder; a wrapper also rechecks permission before every generated
request, including requests using a cached engine. Slurm remains the hard
bound if native model code does not promptly process Python signals. Exceptions keep
partial attempts and failure receipts, with a nonzero CLI exit status on
infrastructure failure. Completed replay avoids model construction,
checkpoint hashing and GPU imports. Cancellation uses the same bound record and
fresh scheduler identity check. Expired/revoked generation permission and changed
resource limits do not prevent cancellation of the retained, exactly owned job:

```sh
python -s -m scripts.slurm.pilot cancel --root /home/hice1/fbrunner3/python-test-anchoring/checkouts/pilot-home-v1
```

The preparation tests use inert byte strings and synthetic scheduler/approval records.
Actual scheduler output compatibility, checkpoint integrity, environment imports and
GPU feasibility must be observed before the affirmative run record is approved.

The next compatibility/provisioning step is tracked in T030's
[partial plan](../../records/compute/pace-provisioning-plan.json) and
[manual collection instructions](compute-preflight.md#t030-compatibility-collection-and-provisioning-boundary).
It uses the known system Python candidate without activating a T+ID environment.
No current runtime proof, CPU allocation, package installation or pilot launch is
claimed. Actual observations must precede any evidence-driven dependency/path
adaptation; the T029 pins and research settings remain unchanged.
