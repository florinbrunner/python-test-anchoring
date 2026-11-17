# Prospective six-suite development assessment

The reviewed version 2 scores for job `7122602;ice-slurm` are **A: 0/3 and B: 0/3**.
All six Mbpp/4 development cells and seeds 11, 22 and 33 remain in the denominator.
Five suites fail on the reference; B at seed 11 is rejected by the restricted
Python grammar. These outcomes give six ordinary zero scores, with no infrastructure
failure. The [bounded assessment](actual-assessment.json) retains the per-cell
reasons and reference/defect counts.

All six original responses passed the prospectively frozen
`raw-or-single-fence-v1` byte rule. That allowed the extracted BODY bytes to reach
the unchanged restricted evaluator, but it did not establish suite validity.
None of the five grammar-permitted suites passes on the reference, so we cannot
use their defect failures as valid-suite sensitivity. Valid-input/assertion
attribution remains unresolved for those five suites. This one-task engineering
pilot supplies no anchoring inference or human scientific verdict.

## Original authority and one actual attempt

The run is `team18-pilot-82dce4c991b8`, prepared by T056 from the exact
[source package](../development-envelope-check/package.json). The original owner
decision bound six fresh A/B requests, the model, prompt, environment, prospective
response policy and an additional inclusive ceiling of 3,600 GPU seconds.
The actual generation allocation consumed 298 seconds. Initial usage of 412 seconds
and job 7076654's 293 seconds remain separate: 1,003 known generation-allocation
seconds across these three logical development runs, not a whole-project balance.
All twelve historical zero scores retain their original raw policies unchanged.

The [disabled plan](disabled-plan.json) is the reviewed pre-execution artifact.
After independent source, authority, BODY and runtime review, the lead activated
one fixed attempt at the retained execution source head. Twelve serial reference
and designated-defect requests each received a fresh trusted probe. All twenty-four
containers were distinct, verified and removed. Eight existing running services
and two already-stopped foreign containers were unchanged; no course container
remained. No image build, new generation, automatic retry or suite repair occurred.
Generated Python was parsed and collected only within verified isolation.

An independent agent reviewer then checked all twelve raw outer receipts and
six assessment chains before the lead authorized the inert snapshot and scoring
join. The fixed adapter used the existing version 2 collector against the durable
root. Source and policy bytes, the BODY/sidecar chain, all attempted cells and raw
receipts remain retained. Engineering review is separate from human scientific
approval, and these outcomes do not activate the 100-task study or unrelated
reference-validation work.

## Custody and read-only reproduction

The [custody manifest](custody.json) publishes explicit snapshot, score, reviewed
index, raw review and source identities. Full raw outputs, container/runtime
identifiers and activation records remain private. Florin owns the original
transfer under primary `.agent-state/development-followup/T056/` and the verified
durable copy under primary `.agent-state/T058/durable-worker-root`.

The durable tree retains both disabled preparation versions, original source and
generation artifacts, canonical admissions, the raw outer index, reviewed
assessments, snapshot and score artifact. Exact reviewed execution/scoring source
is retained under `executed-source-ed55/`. The source worktree's twenty-six private
canonical files, including BODY files and execution gates, are parked in hashed
inactive custody. They must stay parked during quality checks. A verified durable
transfer precedes any eventual worktree cleanup; no retained evidence is solely
held in a disposable worktree.

Use the existing read-only scoring command with `DURABLE_ROOT` set to that retained
root. Read `PLAN_SHA` from the retained preparation's `plan.sha256`; read
`SNAPSHOT_SHA` from the public custody manifest, removing the `sha256:` prefix.
This command reads bytes and JSON only and cannot launch Docker or a model:

```sh
python -m scripts.scoring --root "$DURABLE_ROOT" \
  --plan .agent-state/T058/prospective-7122602-v2/scoring-plan.json \
  --reviewed-plan-sha256 "$PLAN_SHA" \
  --snapshot .agent-state/T058/prospective-7122602-v2/snapshot-01.json \
  --reviewed-snapshot-sha256 "$SNAPSHOT_SHA"
```

Expect six scored cells, with five `reference_failed` zeros and one `forbidden`
zero. The exact score artifact from the executed source is retained separately;
newer readers may add metadata without changing these legacy version 2 decisions.
The fixed source, record generation and prose are AI-assisted contributions.
Humans must still verify and understand their contributions and substantially
revise AI prose before coursework submission.

## Post-run explanation of the reference failures

The separate [text/JSON diagnostic](diagnostic.json) accounts for fifteen failed
reference tests: twelve invent exception behavior outside the declared domain,
and three use wrong expected outputs on valid inputs. The domain requires a list
of integers excluding Boolean values and an integer n with `0 < n < len(nums)`.
The invalid exception tests use zero, negative or oversized n values, or a string
input. Two valid negative-number cases expect the wrong descending order, and a
third invents repeated output values. Correct outputs in the diagnostic come from
the specification and reference source; the runtime did not print return values.
These counts concern failed cases only, not every out-of-domain call in the suites.

Each executable suite also contains one valid duplicate-value assertion that passes
on the reference and fails on the defect. We still retain the whole-suite zeros
because other tests fail. B at seed 11 has a separate restricted-grammar rejection.
This explains the observed failures without evidence of a reference/harness fault;
it does not prove universal correctness, resolve formal scientific attribution or
establish anchoring. No generated test, policy or score changed.

The simplest next step is to finish integration and proceed with the already-planned
technical material batch and 143-request driver throughput work under their existing
gates. A nonzero pilot result is not a pipeline readiness requirement. A future
prompt clarification is optional and needs a new dated prospective tuning version
and owner decision; these failures do not require a parser expansion, reference
change, suite repair or repeated GPU run.
