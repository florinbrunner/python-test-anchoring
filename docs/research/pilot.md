# One-task development pilot

## Scope and current evidence

T006 prepares one approved development task, Mbpp/4, using the primary pinned
Llama model. Conditions A and B each retain seeds 11, 22 and 33: **six requests**,
at most 24,576 output tokens. Settings and prompt text come from the existing
[research configuration](../../config/research.json) and
[prompt contract](../../config/inference/prompt-contract.json). This pilot cannot
establish hypothesis support or substitute for held-out evaluation.

The course environment was installed by CPU job 6973085. Pilot job 6996949 failed
on November 13 UTC after two allocated GPU seconds, before checkpoint content
verification, CUDA/BF16 checks, tokenizer freeze or generation. Zero of six requests
were attempted. This is an infrastructure failure, not a scientific result.
GPU/model compatibility and genuine pilot generation remain unverified.
November 19 readiness and November 26 recovery remain the project targets.

## One local preparation, one GPU job

The trusted [assembler](../../scripts/pilot/one_task.py) validates Mbpp/4 with the
default two-human approval gate locally, then exports only its A/B generation
bundles and approval/material identities. References, witness values, hidden tests
and evaluator payloads are not transferred to the model-generation checkout.

```sh
python -m scripts.pilot.one_task prepare --root "$root" \
  --upstream "$upstream_metadata" --environment "$installed_environment" \
  --output "$fresh_inputs"
```

The lead reviews the exact source and prepared input package. Immediately before
`sbatch`, the same block runs the stdlib-only `intent --root "$source" --inputs
"$inputs"` action with the known base Python. This writes one immutable course
launch/budget intent containing the source commit, input digest, run ID and full
3,600-second reservation. A failed or uncertain submission keeps this intent for
accounting reconciliation; it does not permit another automatic submission.

The source package includes its exact `SOURCE_COMMIT` identity. This is routine
approval of the deterministic development freeze, not a new human scope question.
Independent upstream file identities are obtained from the pinned repository
metadata, then compared with complete bytes in the existing read-only cache.
No model download or T+ID environment/cache write is permitted.

The [batch job](../../scripts/pilot/one_task.sbatch) requests one A100, eight CPUs,
32 GiB RAM and at most one hour. Submit once using the prepared `run_id` as the
job name, clean Slurm option environment, the known `/opt/slurm/current/bin/sbatch`,
`--clusters=ice-slurm --parsable --wait`, and separate retained stdout/stderr. The
lead supplies one concrete source/input transfer and submission block; no held-job
release, callback or extra approval stage is needed.

Inside the allocation, the assembler verifies actual scheduler resources, current
installed inventory, full checkpoint/Git-LFS object hashes and one BF16 CUDA kernel.
It freezes the actual tokenizer/template, all six prompts/token IDs, environment,
job identity, human/data evidence and inclusive budget before the first model output.
It then calls the existing reviewed pilot driver, which reserves the immutable
allocation and preserves every raw output and receipt. All startup, checks, model
load and failures consume the same one-GPU-hour budget. An infrastructure failure
stops the run; missing or failed cells remain in the denominator. No automatic
retry, resampling, output repair or generated-Python execution occurs on PACE.

## Prepared continuation after the checkpoint failure

The [prior-attempt record](../../records/pilot/prior-attempt-6996949.json) retains
the failed job, final accounting identity, original source/input/environment
identities, outcome and returned-evidence identities. The original course
`state/pilot-launch-intent.json`, source directory and artifacts remain unchanged.
Two seconds remain charged against the original 3,600-second total, leaving
3,598 seconds unallocated.

The assembler supports one explicit `--continuation` mode for this failure.
It requires the original intent's exact digest, unchanged public inputs and run ID,
unchanged terminal accounting and outcome, no prior generation evidence, and an
actual CPU report verifying all ten checkpoint files against upstream identities.
The first CPU diagnostic verified six Git files; it did not hash the four weight
shards because their observed links use the same hub's shared blob store.
[CPU content check 7002048](../../records/pilot/checkpoint-content-7002048.json)
then verified all six Git files and four LFS shards, including complete byte counts,
upstream content identities and stable opened files. It used two CPUs, 8 GiB and no
GPU. The original returned output was partial: the full report was reconstructed
from its ten complete rows and the reviewed inspector's deterministic fields, then
matched exactly to the report checksum printed on PACE. The inspector completion
marker and epilog were retained; final Slurm state and exit code were not observed.
The prior-attempt record now binds this exact positive report. Inert test reports
remain fixtures and never substitute for that actual evidence.

After exact source and operational-package review, continuation intent uses the separate
write-once `state/pilot-continuation-intent.json`. It carries two prior GPU seconds
and reserves 3,540 seconds, within the remaining budget. The runtime and allocation
retain the same accounting. A repeated or uncertain submission consumes this intent;
it does not permit another submission. An unexpected existing allocation still
requires reconciliation and must never be deleted to make a continuation work.

Continuation uses a fresh source/output directory and the original `inputs.json`
bytes, preserving all six request IDs, seeds, prompts and settings. The batch script
accepts `continuation` as its fourth argument. Its initial one-hour Slurm header
remains unchanged: any future reviewed continuation submission must explicitly set
`--time=00:59:00`, matching the 3,540-second reservation. No executable continuation
submission block has been prepared or launched. Prepared source and fixture checks
are not actual pilot completion or T006 acceptance.

## Completion and independent replay

Return the actual scheduler accounting, `pilot-outcome.json`, manifests and raw
artifact inventory. Preserve the job logs and every request artifact, including
partial or failed attempts. A successful generation is not a valid or passing test
suite. The lead later performs collection and scoring only in verified Mac Docker
isolation, then independently replays the retained evidence without model calls.
T006 remains incomplete until those genuine outcomes and limitations are reconciled.

The offline checks are trusted fixtures only:

```sh
python -m unittest scripts.pilot.test_one_task -v
```
