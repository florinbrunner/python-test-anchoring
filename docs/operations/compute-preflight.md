# Course compute preflight

## Current CPU setup — November 11, 2026

Florin directed “Undo all of the self-imposed bottlenecks” after CPU job
`6969528;ice-slurm` failed at our downloader's artificial per-wheel allocation
check. This is not evidence of a native PACE quota rejection. PR127 and T030 are
retained and replaced by T043; every previous source checkout, partial staging
file, attempt, environment and observation remains unchanged.

**CPU installation completed.** Florin supplied the actual terminal output for
`6973085;ice-slurm`: parent, batch and extern all report `COMPLETED` / `0:0`.
It queued for 27 seconds and ran for 4 minutes 3 seconds, ending
**November 11 at 22:21:07 EST** (`2026-11-12T03:21:07Z`). The job reports two
CPUs, 8 GiB, Python 3.11.9, Linux x86-64 and glibc 2.34; its outcome is
`installed_inventory_recorded`. The displayed inference inventory matches all
198 current lock pins exactly and contains no pip bootstrap extras.

The [installation observation](../../records/compute/2026-11-12-standard-cpu-install/observation.json)
links the unchanged owner-supplied transcript and extracted environment metadata.
This is owner-reported PACE evidence checked against repository pins, not an
independent remote attestation. Pip reports, quota and filesystem files remain
on PACE; only their hashes were printed, so no measured storage headroom is
claimed here. CUDA imports, checkpoint integrity, allocated GPU compatibility,
model loading and the scientific pilot remain separate next work.

The active setup is [`install.sbatch`](../../scripts/slurm/install.sbatch): one
ordinary **2 CPU / 8 GiB / 30-minute CPU job** in a fresh `setup-<UUID>` directory
under `/home/hice1/fbrunner3/python-test-anchoring`. It uses the observed system
Python 3.11.9, standard `venv`, a separately pinned pip tools environment, and
standard pip `--python` installation into a pip-free inference environment.
The existing inference lock and package selections are unchanged. Installation
requires hashes and binary wheels, disables dependency resolution, cache and
bytecode compilation, and has no model download or import.

The T029 plan's **20 GB ceiling, internal reserves and fixed directory layout are
superseded for setup**. There is no replacement artificial byte ceiling, entry
limit, per-wheel allocation prediction, expiry token, authority callback or custom
transport. The job saves native quota output and its exit status plus filesystem
availability; actual PACE quotas and allocation policy still apply. A failed quota
query is visible evidence, not a guessed capacity result. No unknown files are
removed or reused and no T+ID environment or cache is modified.

The source bundle contains the batch script, the
[metadata freeze helper](../../scripts/slurm/freeze_environment.py), the
[pinned installer lock](../../requirements/installer.txt), the unchanged
[inference lock](../../requirements/inference.txt) and `SHA256SUMS`. The lead's
concrete handoff supplies its source directory, a fresh prefix and course log paths:

```sh
/opt/slurm/current/bin/sbatch --parsable --output="$log/stdout" --error="$log/stderr" \
  "$source/scripts/slurm/install.sbatch" "$source" "$fresh_prefix"
```

The working PACE scheduler paths are `/opt/slurm/current/bin/sbatch` and
`/opt/slurm/current/bin/sacct`. The first wrapper used an unavailable
`/usr/bin/sbatch` and failed before submission; its local failure is retained.
The completed prefix must not be resubmitted. Keep the returned job ID/cluster
and all output. Successful setup requires actual
accounting `COMPLETED`, exit `0:0`, `outcome.json` status
`installed_inventory_recorded` and `environment.json` matching every inference
lock pin. The prefix also retains both pip reports, raw quota/filesystem readings,
interpreter identity and failure status. On failure, preserve that prefix and its
logs; do not silently retry. Missing installation evidence remains incomplete
setup, and installed metadata is not GPU or model-runtime proof.

The offline real-pip fixture rehearsal remains engineering test evidence; the
actual installation evidence is now retained separately above. Remaining human
reviews do not block independent engineering or the already approved single-task
pilot. Its installed environment is available; the pilot still needs checkpoint and
allocated GPU compatibility, its reviewed run manifest, verified generated-code
isolation and the existing inclusive one-GPU-hour budget. November 19 readiness
and November 26 recovery remain the targets.

The standard pip-free-target mechanism follows
[pip's documented `--python` option](https://pip.pypa.io/en/stable/topics/python-option/).
The working local T+ID record documents CPU preparation in 6 minutes 19 seconds;
it does not establish this course environment or authorize reuse of T+ID assets.
Official PACE documentation was consulted, but direct fetches failed during this
revision; no undocumented platform behavior is claimed.

## Historical decision — November 7, 2026, after authenticated inventory

**No-go for a model pilot.** Florin completed the manually authenticated PACE
inventory at **08:52:28 UTC**. Authentication and metadata collection are now
established for that session; the exact GPU, course environment, checkpoint
integrity, two-human data reviews and reviewed run manifest remain unresolved.
The [new observation](../../records/compute/2026-11-07-authenticated/observation.json)
retains `launch_authorized: false` and `runtime_verified_for_this_project: false`.
T028 completion does not authorize T006, a GPU reservation, a model load or a download.

Christopher remains the accountable compute owner, with temporary Florin-agent
coverage recorded in [Issue #83](https://github.com/florinbrunner/python-test-anchoring/issues/83).
The [raw report](../../records/compute/2026-11-07-authenticated/pace-inventory.json)
and [reviewed helper](../../records/compute/2026-11-07-authenticated/pace-inventory.py.txt)
are archived byte for byte, with [SHA-256 checksums](../../records/compute/2026-11-07-authenticated/SHA256SUMS).
The helper is inert archival evidence and was not executed by T028. The earlier
[T004 no-go record](../../records/compute/2026-11-07-preflight.json) remains unchanged.

Successful report production by this exact helper supports success of its preceding
protected policy check, live VPN PID check and tunnel-route checks for both PACE
endpoints in the authenticated session. This is an inference from the helper and
[owner-reported completion](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6704741567);
the report does not separately retain those outputs or authentication output.
It does not establish fresh forbidden-destination, IPv6/DNS or tunnel-loss tests.
No repeated authentication request is needed for this completed inventory.

| Current observation | Meaning and limit |
| --- | --- |
| Login `login-ice-gnr-1.pace.gatech.edu`, principal `fbrunner3` | Authenticated PACE access succeeded for the observed session |
| Association `ice-slurm`, account `coc`, QoS `coc-ice` | The account association was observed; it does not reserve capacity |
| `coc-gpu` is UP; 1-hour default, 16-hour maximum | The existing course pilot remains capped at one GPU-hour despite the larger partition maximum |
| Configured GPU types include `rtx_6000`, `a40`, `a100`, `mi210`, `v100` and `l40s` | `sinfo` used `%N\|%t\|%G\|%m`; `%m` reports node RAM, not GPU VRAM. Mixed or idle nodes and configured GRES counts do not establish a free, suitable GPU |
| No `fbrunner3` jobs listed | Point-in-time queue observation, not scheduling or completion-time evidence |
| Scratch usage 232.0/300.0 GB; 126,083/1,000,000 files | Approximately 68 GB remained across the user's existing work, not reserved for this project. Raw quota formatting and statuses are preserved; `df` capacity belongs to the shared filesystem |
| Home usage 7.1/30.0 GB | Observed user quota, not a course storage allocation |
| Proposed course root absent; parent reported writable | An `os.access` check, not a write test, namespace approval or provisioned environment |
| Both pinned model snapshot directories exist; all listed files are readable symlinks with successful `stat()` | Metadata does not prove content hashes, exact targets, completeness or compatible model loading |
| Llama has four weight files totaling 16,060,556,376 bytes, plus listed config/index/tokenizer files | The primary revision remains pinned; checkpoint contents and actual course runtime are unverified |
| Mistral has native `consolidated.safetensors`, `params.json` and `tokenizer.model.v3` | Native-format metadata is known; no loader/tokenizer compatibility proof or `tokenizer.json` was observed |

Florin explicitly confirmed that the applicable Meta Llama license was already
accepted for the account used by T+ID. The [lead's provenance comment](https://github.com/florinbrunner/python-test-anchoring/issues/29#issuecomment-6704741567)
records that chat attestation. This covers Florin's existing account; it does not
record a new acceptance or establish another teammate's entitlement. Existing
course model-use approval supports read-only cache use. No cache or environment
modification, download or new license acceptance occurred in this follow-up.

## Historical owners and actions — November 7

| Owner | Required action before launch |
| --- | --- |
| Christopher, with temporary Florin-agent coverage coordinated by the lead | Verify the exact GPU type and at least 40 GB of VRAM, current schedulability, GRES/constraint names, account/QoS and CPU/RAM request. The inventory cannot supply these proofs |
| Florin lead, with Christopher accountable for compute | Approve the course namespace, explicit capacity allowance within the shared user quota and retention plan before separate provisioning |
| Christopher, with lead review of the concrete preparation plan | Prepare a separately owned, pinned and audited inference environment; verify checkpoint/tokenizer content hashes, exact target provenance, completeness and loader compatibility under the approved run plan. Confirm entitlement for any additional executing account |
| Aarnav, the T001 dataset owner, and two distinct human reviewers | Record both actual human reviews of the specification, reference and defect witness using the retained isolated validation evidence |
| Florin lead and Christopher | Review the exact manifest, generation-only requests, approved data, model/tokenizer/environment revisions, commands, request schedule, scoring bindings and inclusive cost accounting; authorize launch only after all gates are satisfied |

[T003/T027](inference.md) now provide the reviewed generation adapter and separate
secondary preparation path. [T025](curation-validation.md) completed all 109
reference cases and the designated-defect witness in verified isolation. Those
engineering prerequisites are complete; **the two actual human data reviews are
still pending**. Neither agent review nor this inventory supplies them.

The proposed root remains
`/storage/ice1/6/2/fbrunner3/python-test-anchoring`, with course-owned environment,
logs and output directories beneath it. It was not created. Preserve T+ID's
existing environment and cache contents. Readable cache symlinks do not constitute
a self-contained snapshot; copying links alone is not an integrity check.

The original local helper/report remain lead-owned until reviewed integration
verifies these archived bytes and checksums, then the lead deletes the temporary
originals. Disposition review is due November 8. The observation records the exact
source paths, owner, consumer, retention and early-supersession condition. Retain
the committed historical evidence through submission and grading.

## Bounded pilot preparation

The existing [O003 authorization](https://github.com/florinbrunner/python-test-anchoring/issues/26#issuecomment-6696926353)
already permits the first development pilot within **one GPU-hour on one GPU**;
do not ask for that budget again. Before its first job, retain a reviewed manifest
that binds the actual data approvals, generation requests, model/tokenizer and
environment revisions, exact commands and complete cost accounting. The first
model remains the pinned Llama revision below. A no-go record never substitutes for
those positive checks.

The intended Slurm allocation is one node, one verified GPU of at least 40 GB and
at most 60 minutes. Exact GRES/constraint names, CPU/RAM request and job command
must use the refreshed policy and reviewed adapter; none is assumed runnable here.
Every allocation, startup, failed attempt and replay consumes the same one-GPU-hour
ceiling; a retry receives only its remaining budget. Use course-owned logs, atomic
per-request outputs and cancellation of only the recorded course job. Do not hold
an idle interactive allocation or launch another job to hide a failure.

For one task with all three registered seeds, A/B has six generations and at most
24,576 output tokens; A–D has twelve and at most 49,152. Runtime throughput, prefill,
model startup and queue delay are still unmeasured for this course environment, so
these token counts do not establish a completion-time forecast. Choose the smallest
manifest that the measured setup can fit; retain failed attempts and stop within
the inclusive ceiling rather than silently extending it. No Slurm script was
submitted or presented as ready by T028.

Scoring can use the verified Mac Docker boundary from [T002](sandbox.md), including
its restricted pytest format and real reusable API proof. PACE's missing Apptainer
observation is therefore not itself a scoring blocker. The exact reviewed registry
and run gates still apply to candidate or generated Python. T006 remains gated
until all required evidence and the run manifest are positively reviewed.

## Historical T029 provisioning plan

[T029's concrete plan](../../records/compute/pilot-runtime-plan.json) and
[environment record](../../records/compute/inference-environment-plan.json)
specified the separate course namespace, a 20 GB provisioning ceiling, the fully
pinned Python 3.11 inference environment, primary Llama driver and one held A100
job. These remain historical preparation artifacts, not evidence of installation or a model run.
The current CPU setup above supersedes their storage ceiling and directory layout.
The ceiling includes 12 GB for the environment, 6 GB for writable caches and 2 GB
for checkout/logs/results; copying model weights is excluded. Refresh user quota
and check actual package sizes before provisioning; abort rather than spill into
T+ID's allocation or remove its files.

Florin's lead owns review of the concrete provisioning/run plan; Christopher remains
accountable for compute. The next effects require the existing scoped authority
and actual compatibility checks, followed by the two human dataset approvals and
frozen manifest. [The runtime instructions](inference.md#prepared-pace-pilot-runtime)
describe the one-job binding, retained budget record, exact-byte model verification
and failure handling. Historical no-go observations stay unchanged. No new human
budget approval is needed within the already approved inclusive one-GPU-hour cap.

## Historical gateway check — November 7, 2026, before authentication

The [T004 observation](../../records/compute/2026-11-07-preflight.json) recorded
working Mac-to-gateway access but stopped at `sudo: a password is required` before
PACE login. Namespace and process presence alone did not verify current confinement.
That no-go correctly described the earlier session. The later authenticated metadata
observation above advances that evidence without rewriting it or authorizing launch.

## Historical direct-VPN inventory — November 6, 2026

Performed from the Mac through the user's authenticated GT VPN and `pace-ice`
control session. Commands were metadata/listing only: hostname, sinfo, squeue,
sacctmgr, selected cache directory listings/stat and installed distribution metadata.
No Slurm submission, model load, download, inference, package install, shared-file
write, environment activation or service change occurred.

| Observation | Evidence / limitation |
| --- | --- |
| Login | login-ice-gnr-2.pace.gatech.edu; account fbrunner3 |
| Slurm association | account coc; QoS coc-ice |
| GPU partition | coc-gpu up; 16 h limit; L40S, A100 40/80 GB, A40 and other types listed |
| Queue | No fbrunner3 jobs shown at observation; this is not a future capacity guarantee |
| Primary cached revision | meta-llama/Llama-3.1-8B-Instruct at 0e9e39f249a16976918f6564b8830bc894c89659 |
| Llama files | config and tokenizer.json; 4 safetensor files 16,060,556,376 bytes; no broken observed weight links |
| Secondary cached revision | mistralai/Mistral-7B-Instruct-v0.3 at c170c708c41dac9275d15a8fff4eca08d52bab71 |
| Mistral files | config/params, native tokenizer.model.v3, consolidated.safetensors 14,496,078,512 bytes; no tokenizer.json |
| Historical inference environment | vLLM 0.31.0, Torch 2.13.0, transformers 5.17.0 distribution metadata; no import/load test |
| Sandbox | No matching command/module surfaced by bounded check; safety still unresolved |

Observed T+ID root: `/storage/ice1/6/2/fbrunner3/tid-lab`; environment
`venvs/vllm-0.31.0`; models under `cache/huggingface/hub`. These are existing assets
owned by another project, not writable destinations for course work.

Native Mistral weights/tokenizer require matching loader settings; do not assume the
HF tokenizer.json path. Hash files and lock the actual environment before evaluation.
Cache presence and prior serving evidence do not prove present runtime feasibility.
A documented no-go is an acceptable preflight result and does not authorize a job.
