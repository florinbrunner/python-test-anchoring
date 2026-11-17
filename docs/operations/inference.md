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

Future preparation uses the single shared [`prompts/standard-v1.json`](../../prompts/standard-v1.json)
record, including the complete grammar and the human-approved common no-fences
reminder. Both `scripts/pilot/one_task.py prepare` and secondary preparation read
that record. Its schema remains version 1; its content identity is the SHA256 in the
[November 14 amendment](../research/amendments.md#shared-prompt-application--november-14-2026-utc).
C/D still append the unchanged critical instruction after the common base.
`make_manifest` callers must pass this same record for future primary preparation;
the low-level API continues to accept explicit frozen instructions for replay.
The old `config/inference/prompt-contract.json` is retained as the historical
engineering prompt used by the six-request pilot, not an alternative future default.

Preparation embeds the selected instruction values in write-once `inputs.json`;
runtime freezing reads those saved values, never substitutes the current prompt.
Retained historical inputs, requests, source packages and scores remain unchanged.
The historical T006 continuation package builder and its inherited 18-source-file
inventory are retired for future preparation: that list omits the shared record.
Any future reviewed source package must include `prompts/standard-v1.json`, pin its
exact bytes/hash and source commit in its inventory, and bind the newly prepared
input/manifest identities. Do not amend or reuse a historical package identity.

This application permits future preparation only. Actual tokenizer feasibility,
matched-context token checks, reviewed run authorization and the T013 evaluation
freeze remain required before affected runs. No new output or run is produced by
this change, and no examples or execution feedback are inserted into the prompt.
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

## Standard course environment setup

The active CPU setup is [T043's standard pip/venv job](compute-preflight.md#current-cpu-setup--november-11-2026),
replacing the unmerged T030 installer. Florin removed its artificial storage caps,
reserves, entry limits, per-wheel allocation predictions, custom transport and
command-expiry/authority callbacks on November 11. Native PACE quotas and the
approved CPU allocation still apply; the historical T029 storage layout is not
an active setup requirement.

[`install.sbatch`](../../scripts/slurm/install.sbatch) takes the SHA-verified
source directory and one fresh course-owned `setup-<UUID>` prefix. Standard
`venv` bootstraps a separate tools environment, then the registered
[`installer.txt`](../../requirements/installer.txt) fixes pip at the already
reviewed version. Pip's documented `--python` option installs the existing
inference lock into a separate `--without-pip` target, with required wheel hashes,
`--only-binary=:all:`, `--no-deps`, `--no-cache-dir` and `--no-compile`.

The [freeze helper](../../scripts/slurm/freeze_environment.py) runs with `-I -S`
and reads distribution metadata at that explicit target prefix. Python 3.11
leaves `sys.prefix` at the base interpreter under `-S`, so the helper records the
supplied venv prefix after checking its layout. This avoids executing installed
`.pth` startup files or importing model packages. The pilot subsequently compares
its ordinary live `sys.prefix`, interpreter/platform, complete distribution map
and lock hash against that record. The tools venv's pip is excluded from the
inference inventory.

The pilot batch template accepts the actual frozen interpreter path as its first
argument, rather than assuming `venvs/inference`. Both the driver and launcher
use the approved `/home/hice1/fbrunner3/python-test-anchoring` course root. Keep
all failed setup prefixes untouched. Owner-supplied output now records successful
CPU job `6973085;ice-slurm` in 4 minutes 3 seconds, with all 198 normalized lock
pins matching exactly. The [retained installation observation](../../records/compute/2026-11-12-standard-cpu-install/observation.json)
separates this actual owner-reported result from offline fixture tests.

The installed inference interpreter is
`/home/hice1/fbrunner3/python-test-anchoring/setup-43838b0c-e985-46aa-a423-e0c4e4b83b94/inference/bin/python`.
Its displayed freeze reports Python 3.11.9, Linux x86-64 and glibc 2.34, without
pip extras. Use that actual prefix in the later reviewed runtime record and
launcher argument. Full pip reports and native quota/filesystem contents remain
remotely retained; their printed hashes do not establish storage headroom. No
GPU/model imports, loading or scientific generation are established by CPU setup.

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
runs the target audit with Linux Python 3.11. CPU installation now reports glibc
2.34 and the complete pinned distribution map. CUDA driver compatibility and
runtime imports remain unverified. Installation used hashes, binary wheels and
`--no-deps` in a separate course environment without pip or user-site extras;
the freeze retains Python version, glibc version, prefix, complete installed
package map and lock hash. The driver compares that map against every target lock
pin and the live metadata. The exact environment-record file hash is the manifest's
`environment_sha256`.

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
for small files and LFS SHA256 for weights and verifies the index names every
weight shard. Model-local blob links remain supported. The four pinned Llama
shards may also follow their observed model-local links into the same Hugging Face
hub shared store, only at the exact reviewed revision, filenames, upstream identities
and shared target paths. This is a layout exception, not a content-identity exception.
The helper opens the resolved regular file without following another final symlink,
streams every byte, and checks file and link identities before and after hashing.
Errors identify the filename and failed condition. The index is parsed from the
verified opened bytes rather than reopening its link.
The complete observed ten-file Llama snapshot is required; missing or additional
files stop loading. Expected upstream identities must come from the pinned entitled
repository revision before activation; filling them from local bytes alone would
not establish provenance. Model/config/tokenizer files remain read-only. Writable
Hugging Face, CUDA, Torch/Inductor, Triton, vLLM, XDG configuration and temporary
caches go under the course root before any heavyweight import.

The operational sequence is deliberately one job: review the concrete plan, persist
its launch intent and budget reservation, submit the held script once, reconcile
its returned job ID, bind that ID in the reviewed runtime record, then release only
that held job. A lost submission response requires looking up the unique name and
principal; it does not authorize a second submission. The script's `#SBATCH` values
are literal, and `--no-requeue` prevents hidden restart allocations. `--export=NIL` avoids
Slurm's implicit login-environment import; the script sets PATH explicitly
and uses an absolute course interpreter. The prepared driver uses
`/opt/slurm/current/bin/scontrol` and `/opt/slurm/current/bin/scancel`, the paths
reported in the retained November 7 compatibility metadata. The batch launcher
prepends the actual inference interpreter directory to its own and its children's
PATH so installed tools such as `ninja` are available; it does not activate or
modify another environment. No T+ID environment is inherited. These are lead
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

## Separately approved amended-prompt development follow-up

T046 prepares one fresh Mbpp/4 A/B development diagnostic with seeds 11, 22 and 33.
It reuses the approved Llama snapshot, successful course interpreter and original
sampling settings. The shared prompt includes the approved no-fences reminder.
This is a post-output development check, not a replacement for the six original
format-invalid outputs or evidence of anchoring. T011's new packets and evaluation
materials are outside this run.

From a clean committed source checkout, prepare a local package with:

```sh
python3 -m scripts.pilot.followup --root "$PWD" \
  --upstream /absolute/path/to/retained/model-info.json \
  --environment /absolute/path/to/retained/environment.json \
  --output /absolute/path/to/new-package
```

The package contains immutable public inputs, committed source, the shared prompt,
source inventory and a pending approval template. Its manifest identifies every
member and the compressed source archive. No owner activation record is shipped.
The lead reviews those exact bytes and obtains Florin's explicit decision for that
run and an additional inclusive ceiling of 3,600 GPU seconds. The original pilot's
412 actual allocated GPU seconds remain separate historical usage; they are not
refunded, replaced or reset. Hashes bind the decision's scope but do not authenticate
its human author; the lead verifies the original human answer.

After that decision, the lead supplies the exact affirmative template values and
original decision source in `records/pilot/owner-run-approval.json`. The pending
manual block requires that record as base64 in `TEAM18_OWNER_APPROVAL_BASE64`; the
lead may embed the verified bytes directly in the final paste block. Florin need
not construct JSON himself. Do not interpret the preparation request, prompt
approval or a task claim as this separate run-budget decision.

One ordinary Slurm command in `paste-in-pace.sh` then submits one A100 with eight
CPUs, 32 GiB, one hour, no requeue and a sanitized environment. It uses a fresh
exclusive course directory and `state/development-<run_id>/` for write-once intent
and allocation records. Existing initial/continuation records are untouched. An
uncertain or failed submission retains its intent and logs; reconcile that same
submission instead of repeating the command. The runtime holds the existing course
`evaluation.lock`, checks real scheduler ownership/resources, and arms its allocation
deadline before checkpoint hashing, GPU checks and tokenizer setup. Admission
rechecks source, input and owner-record bindings before model construction and each
new generation request.

Leave the terminal open for `sbatch --wait`. The same block prints the submitted job,
accounting, outcome and bounded stdout/stderr, followed by a checksum and base64
archive of retained raw artifacts as data. Keep the directory and return the output
to the lead. Generated suites are never parsed, repaired, imported or executed on
PACE. Later strict scoring and any generated-code collection still require the
existing verified isolation and separate reviewed execution scope.

## Prepared evaluation cache and batch startup

The [evaluation runtime](evaluation-runtime.md) can reuse the exact observed pinned
Llama snapshot through the existing complete read-only pilot checkpoint verifier,
without another flat export. Its explicit native format fixes the approved root,
revision and ten-file profile; unknown or native Mistral layouts remain refused.
Flat course exports remain supported under separately verified compatibility.

T047 also prepares an ordinary non-held Slurm option using a version-2 frozen
runtime template and a write-once actual-job binding. T013 authorization, actual
compatibility and a distinct inclusive evaluation budget must already be affirmative
and hash-bound. Expired queue starts and restarts fail closed; full startup/failure
charges and the course-wide one-GPU lock remain. Existing exact-ID held records are
still supported. This is engineering preparation only and supplies no activation,
new GPU evidence or scientific approval. The separately approved development run,
its frozen source/inputs/owner records, historical 412 GPU seconds and six original
format-invalid outputs remain unchanged.

## Assessing the exact amended development collection

The bounded adapter for retained job `7076654;ice-slurm` is
`scripts/pilot/assess_amended.py`. Follow the
[exact amended development handoff](artifact-scoring.md#exact-amended-development-handoff)
for the collection-review schema, preparation, separate execution decision and T042
snapshot commands. The original 58,952-byte collector archive and all six completed
generation receipts are independently byte-verified. A separately reviewed one-shot
assessment produced twelve complete reference/defect receipts: all six suites were
rejected by the frozen grammar before pytest collection. The
[actual summary](../../records/pilot/amended-7076654-review/actual-assessment.json)
retains all six forbidden-suite zeros and the complete read-only scoring/replay
handoff. No valid-suite sensitivity, designated-defect attribution or anchoring
inference is supplied by this one-task development result.

Preparation reads collector JSON and raw generation bytes without parsing or
executing Python, and publishes only pending execution records in an owned isolated
implementation worktree. It does not contact PACE, Docker or a model. A later
assessment needs a distinct affirmative lead-reviewed exact-head execution decision
and the existing verified sandbox path. Keep all six A/B seeds, partial attempts,
infrastructure failures and raw receipts; stop on unresolved infrastructure without
retrying or regenerating. Preserve the original amended source/input/owner records,
the historical logical run's evidence and 412 allocated GPU seconds unchanged:
2 seconds in job 6996949 and 410 in continuation 7003345. The amended job's
293 seconds are separate. Their 705-second sum covers two logical development runs
and three known allocations, not the whole project's usage or new launch authority.

The [restoration summary](../../records/pilot/amended-7076654-review/runtime-restoration.json)
records the separately reviewed unchanged-input runtime rebuild. The image has a
new identity; historical validation pointers do not prove its live boundary.
Fresh image/source, trusted-probe, actual-preparation and exact execution reviews
were separately completed for the retained attempt. Both live execution gate paths
are now absent; exact original gates remain in inactive custody. No repeat run or
new generation is authorized. The full raw closure and independent byte-identical
replay remain under primary `.agent-state/T050/final-evidence`, with separate
restoration/authority/probe/preservation metadata retained under T050.

## Prospective response-envelope admission

Florin approved `raw-or-single-fence-v1` on November 15, 2026 (local time), in
[Issue 160](https://github.com/florinbrunner/python-test-anchoring/issues/160#issuecomment-6906551262).
The approved proposal SHA256 is
`adf18198ef6a9828e264086c605631db988598899f739c37a8a6c3c9513865fb`.
This is engineering preparation for future frozen runs. No policy freeze, generation
or execution activation is published by this implementation. All twelve historical
and amended raw suites, receipts and zero scores retain their original protocol.

The host-only [response helper](../../src/test_anchoring/inference/response_envelope.py)
provides `extract`, `prepare`, `verify` and `execution_input`; it reads bytes/JSON
without parsing, compiling, importing, collecting or executing Python. `prepare`
accepts a root, context, logical request ID, original generation locator and new
destination. The context has exactly `manifest`, `policy` and `authorization` pinned
references; each reference has `path` and `sha256`. The generation locator has
`directory`, `receipt_sha256` and `attempt_sha256`. Reused secondary cells additionally
supply their original primary `source_context`.

Before affected generation, freeze a version-1 JSON policy with
`evidence_type: "response_policy_freeze"`, `policy_id: "raw-or-single-fence-v1"`,
`proposal_sha256` equal to the approved proposal, the exact pinned `manifest`
reference and `scope: "all_requests_conditions_seeds_models"`. Include that exact
policy reference in the original generation authorization evidence. Its full
manifest binding covers every request, condition, seed and model; use this same
rule in every primary and secondary freeze. A secondary reuse additionally needs
the original primary's prospective opt-in. A new secondary policy cannot convert
an old primary completion. Both original authorization and attempt evidence must
match; a marker added to an attempt or a later freeze is insufficient.

`verify` rechecks the complete original authorization, settings, model and evidence
hashes against the original attempt authority, and pins the original attempt,
receipt, backend output and raw suite. Keep original gate/configuration records
available under their original paths within the retained root. External lead review
must establish that those exact records were approved before the affected outputs;
hashes and timestamps do not establish human approval or temporal provenance.

The original 131,072-byte input limit applies before extraction. Only an opening
line exactly three backticks, optionally followed by `python`, then LF or CRLF,
and a closing line exactly three backticks at EOF or with one LF/CRLF terminator
can be removed. Interior bytes and line endings remain unchanged. A leading
candidate with BOM, whitespace, another label, malformed closing line, extra
blocks/delimiter lines or suffix is rejected. No block search occurs: nonleading
markers, including raw multiline docstrings and prose before a fence, pass through
as the complete raw response. Prose therefore still fails the unchanged Python
grammar; byte admission does not establish Python validity. Empty bodies remain
empty and follow existing invalid-suite rules in the isolated evaluator.

`prepare` reserves a new directory outside the original generation, writes
`executable-body.py` for accepted forms and writes `response-admission.json` with
explicit `DERIVED_response_admission` type. It never overwrites original artifacts
or an existing destination. Interrupted/partial publication requires review and
has no automatic retry or repair. Sidecars retain raw/body identities, byte offsets,
form, policy, both logical and original generation IDs and original authority.
Use `verify` before composing an inert v1 execution-input row through
`execution_input`; rejected envelopes have no body or execution row.

A future external lead review must pin the complete prepared admission index and
sidecars in the execution decision/evidence, then derive existing v1 inputs with
the body hash and derived sidecar in the legacy `generation_receipt` field. The
unchanged backend checks exact body bytes, schedule, implementation and isolation;
it does not independently establish extraction. The helper plus externally
reviewed evidence supply that chain. Existing scientific reviews, budgets and
separate execution gates remain required. Never pool historical and prospective
admission rates as one protocol.

## Next prospective-envelope development package

T056 adds `--response-envelope --run-id team18-pilot-<12 hex digits>` to the existing
follow-up preparation command. The explicit run ID allows byte-identical local
reproduction. Without that option, historical input, approval and replay behavior
remain unchanged. The new option includes the response helper in the committed
source inventory and binds the approved policy ID, proposal and all-request scope
into the inactive owner template. It does not require offline tokenization.

The [prepared package record](../../records/pilot/development-envelope-check/README.md)
identifies the exact source, public inputs, archive, manual command and custody.
On PACE, the existing tokenizer/rendered-manifest freeze runs first. The runner then
writes `response-policy.json` once, with that exact manifest reference, and includes
its exact reference in the original `generation-authorization.json` before calling
the generation driver. Every original attempt therefore retains the same authority.
No policy file is shipped in the local archive, and no historical output can opt
in through a later marker or edited approval.

The remaining owner decision must bind this exact source/input/policy scope and an
additional inclusive reservation of 3,600 GPU seconds. Known historical usage is
412 initial seconds plus 293 seconds for job 7076654, or 705 known seconds; this is
not a whole-project remaining balance. The prepared approval stays `false` until
the lead verifies an explicit human decision. Reference qualification and its human
reviews are independent of this six-request Mbpp/4 package. Keep all twelve old
zeros and original raw evidence unchanged. An uncertain submission requires
reconciliation of the same intent and job; it never permits automatic resubmission.

## Assessing the prospective six-suite collection

The fixed `scripts/pilot/assess_prospective.py` adapter admits the exact retained
59,071-byte archive from job `7122602;ice-slurm`. Its
[disabled plan](../../records/pilot/prospective-7122602-review/disabled-plan.json)
and [custody record](../../records/pilot/prospective-7122602-review/README.md)
cover six A/B development cells. Original source, owner, prospective policy,
manifest, attempts, backend outputs and raw suites retain their original paths.
Host preparation reads only bounded bytes and JSON. Version 2 preparation places
canonical private admission sidecars and BODY files within the existing `records/`
evidence scope and supplies a byte-identical prepared-record copy in that scope.
Park all such private files in hashed inactive custody before any quality or lint
process; generated bodies must never enter host Python parsing. Restore original
paths unchanged for byte verification or separately reviewed execution only.
Accepted execution inputs bind the extracted BODY and verified admission sidecar;
rejected envelopes have no
execution request and retain their zero disposition under version 2 scoring.

`prepare --archive PATH --inventory PATH --reviewed-inventory-sha256 SHA --reference PATH --defect PATH`
publishes private write-once records and disabled plans. It invokes neither Docker
nor generated-code collection. An independently reviewed exact head and private
prepared digest are required before the separate
`execute --prepared-sha256 SHA --decision PATH --reviewed-decision-sha256 SHA`
command. The existing backend freshly probes each serial BODY request; no probe is
shared or skipped. The fixed twelve-request schedule therefore has twelve probes
and at most twenty-four cleaned containers. No image build or generation is needed.
Stop on infrastructure or cleanup uncertainty; preserve partial receipts and do
not retry, repair or regenerate. A separately reviewed version 2 assessment index
feeds `snapshot --prepared-sha256 SHA --index PATH --reviewed-index-sha256 SHA`
only after independent actual outer-receipt and attribution review. Byte admission
supplies no Python validity or scientific inference. Historical protocols and their
twelve zeros remain separate and unchanged.

The prospective collection now has a separately reviewed completed assessment:
[the six-cell result](../../records/pilot/prospective-7122602-review/actual-assessment.json)
is A: 0/3 and B: 0/3, with five `reference_failed` cells and one restricted-grammar
`forbidden` cell at B, seed 11. All twelve outer requests completed without
infrastructure failure; all twenty-four probe/request containers had verified
boundaries and cleanup. Input/assertion attribution remains unresolved for the
five reference-failing suites. This result supplies no anchoring inference.
The original disabled plan remains a historical preparation record, not live run
authority. Canonical BODY and gate files are parked again; retained-artifact
scoring reads the durable root without restoration or Docker. See the
[custody and replay record](../../records/pilot/prospective-7122602-review/README.md)
for exact artifact identities and the existing read-only scoring command.
