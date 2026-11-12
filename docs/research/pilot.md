# One-task development pilot

## Scope and current evidence

T006 prepares one approved development task, Mbpp/4, using the primary pinned
Llama model. Conditions A and B each retain seeds 11, 22 and 33: **six requests**,
at most 24,576 output tokens. Settings and prompt text come from the existing
[research configuration](../../config/research.json) and
[prompt contract](../../config/inference/prompt-contract.json). This pilot cannot
establish hypothesis support or substitute for held-out evaluation.

The course environment was installed by CPU job 6973085. Its exact package
inventory is setup evidence; GPU/model compatibility and genuine pilot generation
remain unverified until the actual run returns evidence. November 19 readiness
and November 26 recovery remain the project targets.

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
