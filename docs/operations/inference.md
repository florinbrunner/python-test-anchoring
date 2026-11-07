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
The initial adapter supports A/B/C/D only; secondary controls need their separately
reviewed manifests and cannot be silently mapped onto a primary condition.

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
