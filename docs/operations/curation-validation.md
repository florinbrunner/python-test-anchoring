# First-candidate curation validation

T025 records one validation of the development candidate from [PR #65](https://github.com/florinbrunner/python-test-anchoring/pull/65),
under [Issue #71](https://github.com/florinbrunner/python-test-anchoring/issues/71).
The [fixed plan](../../records/curation/validation-mbpp4/plan.json) pins the candidate
commit, its material digest excluding reviews, the complete upstream JSON digest,
MBPP+ release identity, source indices, literal assertions and implementation bytes.
It also pins the driver, image inputs, host runtime inputs, profile and commands.
The [current image manifest](../../records/curation/validation-mbpp4/current-image.json)
pins the observed arm64 image from the reviewed rebuild on November 7, 2026.

## Observed result

The [retained attempt](../../records/curation/validation-mbpp4/attempt-01/summary.json)
completed the isolation probe and all 13 planned requests. The reference passed
all 109 retained input cases and the separate witness. The bug failed the witness
at `assert actual == [5, 5]`; its preceding non-mutation and new-object assertions
passed. The raw report does not display the returned value, so `[5, 1]` remains
source-derived rather than an observed value. No cases were dropped or regenerated.
All 14 distinct containers were removed. The eight T+ID service records were
unchanged before and after both the build and execution.

The [successful build receipt](../../records/curation/validation-mbpp4/build-03.json)
retains the exact operator, commands and raw outputs. Two earlier preflights are
also retained: the first encountered an absent optional Docker health field; the
second incorrectly looked for a separately tagged base image instead of BuildKit's
cache. Neither launched a build. After read-only diagnosis and independent review,
the single actual build completed in 1.014 seconds using cached dependency and
runtime layers. Each failed preflight's temporary context was removed. This
evidence supplies the technical reference/witness checks for T001; its two human
reviews remain pending and research eligibility is unchanged.

The archived request receipts qualify the outer output digest with `sha256:`.
Build receipts 2 and 3 store their exact Docker inspection output in adjacent
JSONL files, avoiding ambiguous nested escaping of public volume identifiers.
Each archival record includes its original metadata digest and exact reconstruction
instructions. All original outer receipts were reconstructed byte for byte before
disposing of redundant local copies; raw outputs, failures and output hashes remain
unchanged. No secret-scanner exception was added.

## What the fixed run establishes

The independent oracle follows the written contract: sort the integer positions
in descending order and take the first n positions. Repeated values retain their
positions. This uses data only; it never imports or executes either implementation
to calculate expected values. All 3 base inputs and 106 plus inputs remain in their
original order, including every repeated value. The 11 reference batches contain
10 cases each, except the final batch of 9. Each case checks that the original list
is unchanged, that the returned object is new, and that its value equals the oracle.

The final two requests apply the same supplied witness, `[5, 5, 1], 2`, to the
reference and designated bug. Both suites assert the correct result `[5, 5]`.
The expected outcomes are one passing reference case and one failing bug case.
The candidate's `[5, 1]` buggy result remains a source-derived expectation; a failed
case alone does not establish that particular observed return value. Inspect the
retained raw witness report when recording scientific validation, including whether
the intended value assertion failed. There is no all-input defect-detection estimate.

One existing isolation probe precedes the 13 serial request containers. The driver
holds the existing sandbox lock through the probe and every request, uses
`verified_runtime`, `_run_one` and `ExecutionRequest`, and retains the existing
profile, collection bounds, trusted report validation and exact-container cleanup.
The image keeps the existing T002 labels because those are ownership identifiers
checked by the runtime. A failed probe, unresolved outcome, incorrect count,
identity mismatch, repeated container ID or unconfirmed cleanup stops the run.
There are no automatic retries or additional cases after a failure.

These are curation-validation records. They are neither model-pilot outputs nor
held-out results, research findings or human approval. The new registry entries
give the two exact sources their public function name; they do not enable the
pilot or evaluation gates. T001 keeps its existing author, and its two actual human
reviews remain required. On November 7, 2026, T025 preparation read the exact
Mbpp/4 candidate and all retained upstream inputs as inert JSON. This is development
exposure; the candidate's existing exposure exclusions still apply. No model output
or held-out task was inspected, and no candidate Python was executed in preparation.

## Prepare and review the image

The driver reads the pinned candidate directly from Git as JSON. A shallow checkout
may need this explicit fetch before the inert plan check; it does not download the
dataset or run candidate code:

```sh
git fetch origin 96a93ee0f8c9448e2419ad20d2ac763eabba7ca4
"/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python" \
  -m scripts.curation.validate_mbpp4 --plan
```

The retained pull ref `refs/pull/65/head` is an alternative acquisition path; the
driver still requires the exact commit and material above. A missing object is a
failed prerequisite. There is no alternate candidate or execution fallback.

Before building, the lead reviews the exact implementation head, literal suites,
registry delta and plan. Only the two `heap_queue_largest` source hashes are added;
the two existing toy entries remain. The registry is baked into the image, so the
old reusable image cannot validate the changed registry. Do not modify historical
image or execution receipts to make them match.

The reviewed rebuild uses the unchanged pinned `restricted.Dockerfile`, Python
3.12.16 arm64 base digest and hash-locked sandbox dependencies. Create one owned
temporary directory beneath this worktree's `.agent-state/` with empty `client`
and `context` directories. The task-owned client configuration contains only
`cliPluginsExtraDirs` pointing to the existing Docker Desktop plugin directory;
it contains no credentials, helper or shared configuration. Verify the existing
plugin and the exact pinned base's immutable BuildKit cache records. A cached base
need not have a separately tagged entry in Docker's image store. Set the
task-specific shell variable `BUILD` to that
directory. Run `restricted_image.prepare_context` on the empty context and compare
its returned hashes with `plan.json`. Its fixed source map excludes candidate code,
credentials, unrelated repository files and host mounts. The exact normalized
command is recorded in the plan:

```sh
/usr/local/bin/docker --config "$BUILD/client" \
  --host unix:///Users/florinbrunner/.docker/run/docker.sock \
  buildx build --builder default --load --pull=false --network=default \
  --progress=plain --iidfile "$BUILD/image-id" "$BUILD/context"
```

`$BUILD` is the sole normalized path placeholder. Build networking is limited to
the unchanged pinned base/dependency recipe; request containers retain network
isolation. Prefer the already cached layers. Use the existing bounded `capture`
helper to retain raw build output, command, elapsed time and output digest. Stop
after the first failed or unresolved build; a new attempt needs lead disposition.
Before and after the build and run, record measured Docker capacity and the same
noncredential T+ID service identity, start-time, mounts, ports and restart-policy
fields used by the retained T002 build receipt. Existing services must be unchanged.
No shared service, Docker context, model environment or GPU resource is modified.

After an authorized successful build, retain its immutable receipt here and record
the observed image ID, architecture, size and receipt path in `current-image.json`.
Keep every input/profile hash equal to the reviewed plan. The lead may then pin the
same reviewed image in `config/sandbox/reusable-image.json`; this is the only
permitted change to that existing manifest. The old image cannot be relabeled as a
new build. An absent image ID must fail verification before Docker access.

## Execute once and retain the evidence

After the lead authorizes the concrete image and command, run the exact command
from the worktree root:

```sh
"/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python" \
  -m scripts.curation.validate_mbpp4 --execute
```

The command exclusively creates `records/curation/validation-mbpp4/attempt-01/`.
It writes the exact plan and image manifest before activation, runtime metadata
before the probe, and each complete outer receipt before interpreting it or
starting the next container. Receipts retain raw output and all observed failures.
Files use exclusive creation and are flushed to disk. The summary includes the
fixed denominator of 109 inputs, 13 planned requests and the number actually
retained; incomplete requests never become completed validation.

A repeated command refuses to overwrite an existing attempt. Preserve partial
files after interruption, including an incomplete final write; a missing summary
is unresolved evidence. Do not delete a failed attempt or retry automatically.
Reconcile owned containers and retain the evidence before deciding whether a
separately reviewed new attempt is needed. Candidate bytes are never imported,
compiled, collected or executed on the host. There is no host fallback.

The inert regression tests check source-position coverage, oracle values, literal
suite admission, exact hashes and synthetic receipt failure boundaries. They do
not establish actual sandbox or reference/witness behavior. The original MBPP and
MBPP+ attribution remains in the pinned T001 candidate; Codex authored this driver,
its assertion literals and operational documentation. Humans must verify the
scientific evidence and understand these contributions before submission.

## Supplementary same-call diagnostics

On November 7, 2026, Florin authorized [T031 / Issue #93](https://github.com/florinbrunner/python-test-anchoring/issues/93)
to retain the missing return values in one supplementary reference/bug witness
validation. This is a dated diagnostic amendment for the already exposed development
candidate. It does not change candidate material, the oracle, the original witness
suite, model generation, scoring, or human review requirements. All 109 original
inputs and the original validation records remain unchanged.

The [completed supplement](../../records/curation/validation-mbpp4/supplement-01/attempt-01/summary.json)
directly observed the reference returning `[5, 5]` and the designated bug returning
`[5, 1]` for `nums = [5, 5, 1]` and `n = 2`. Each implementation was called exactly
once. Both preserved the input and returned a new object; only the bug's value
check failed. The raw [reference receipt](../../records/curation/validation-mbpp4/supplement-01/attempt-01/request-00.json)
and [bug receipt](../../records/curation/validation-mbpp4/supplement-01/attempt-01/request-01.json)
retain these structured observations. The probe and two request containers had
distinct identities and confirmed cleanup. All 29 original evidence files and the
shared-service baseline remained unchanged. The historical run's absent return
value remains absent in its original record; this observation belongs to the new run.

The [supplementary plan](../../records/curation/validation-mbpp4/supplement-01/plan.json)
pins the current reporter, driver, build operator, unchanged witness/implementation
bytes, image and host inputs, command, and a fixed schedule of one isolation probe
followed by two witness requests. It also inventories every original evidence file
by digest. No additional input cases or automatic retries are included.

The image-owned observer activates only for the exact authored Mbpp/4 witness paired
with either approved implementation digest. It observes the test's existing local
values and counts the implementation call; it neither changes the suite nor invokes
the function again. It captures the expected value separately from the observed
actual value, input preservation, object identity, reached checks, and the failed
check. Later checks after a failure are explicitly recorded as not reached. Values
must be small exact built-in integer lists. Unsupported values, missing/repeated
calls, unexpected exceptions, or inconsistent diagnostics remain unresolved.

These reports use `restricted_pytest_curation_diagnostic_v1`. Ordinary restricted
reports keep their existing schema, and the reader continues to accept the original
v1 curation reports as evidence without return-value diagnostics. The observer
refuses an existing tracer and restores tracing in all exit paths. It runs only
inside the existing verified, resource-limited isolation. Diagnostic evidence stays
in evaluator records and is never supplied to generation.

The new [build operator](../../scripts/curation/build_supplement.py) requires the
independently reviewed operator and plan digests on its command line. It retains
the original pinned base and dependency recipe, a private credential-free client
configuration, measured capacity checks, the shared sandbox lock, exact build output,
and before/after service snapshots. A started but incomplete build retains its owned
context for reconciliation; it is never retried automatically. New manifests are
written only after reviewing the actual image identity. No historical image manifest
is changed to match the new source.

After exact-head review and image verification, run the pinned command once:

```sh
"/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python" \
  -m scripts.curation.supplement_mbpp4 --execute
```

The [supplementary driver](../../scripts/curation/supplement_mbpp4.py) exclusively
creates `supplement-01/attempt-01/`, retaining each raw receipt before interpreting
it or starting the next request. It stops on unresolved boundary, outcome, identity,
diagnostic, or cleanup evidence. It verifies original-file preservation and the
unchanged shared-service baseline. Partial and unexpected records remain available;
the driver refuses to overwrite or repeat this attempt.

Original replay still uses its pinned historical checkout and image. The new
[historical source archive](../../records/curation/validation-mbpp4/supplement-01/historical-sources.json)
retains the three source files changed by this reporting amendment as inert text.
Their exact archive identity is independently checked before the scanner recomputes
historical source digests. This preserves the existing evidence without weakening
secret scanning or trusting arbitrary manifest values.

Codex authored this reporting amendment and its code. The supplemental evidence is
curation validation, not a model result, held-out finding, or additional human review.

## Four development reference packets

T032 prepares Mbpp/555, Mbpp/77, Mbpp/100 and Mbpp/567 from the inactive
reference-stage packets at PR #98 commit
`da6188a610b828f838720f867c83dc12f20ad540`. The exact packet and upstream bytes
are retained under [separate source evidence](../../records/curation/development-reference-validation/sources).
Aarnav retains T011 and the original candidate, exposure and approval records.

The [preparation plan](../../records/curation/development-reference-validation/plan.json)
pins 49 serial requests: 45 requests retain all 438 original cases in original
base/plus order, including duplicates; four requests contain 27 separate controls.
Of the original cases, 434 satisfy the proposed curated domains and four are
retained upstream-only Boolean inputs. These denominators remain distinct.

The authored oracle sums individual cubes minus integers for Mbpp/555, with
original input at most 108. Divisibility uses a quotient/multiple calculation
without a search. The original palindrome cases use ascending search with a fixed
ceiling of 99,999, above the largest original input of 45,689. Separate literal
controls cover large digit counts and carry boundaries. The collection oracle
uses sorted-copy equality, and its suite checks length, equality and each original
element's identity after a single call. Boolean return checks use identity.
All of these are prepared expectations, not observed reference results.

The integer suites preserve `assert type(actual) is int`. T033 admits only their
24 exact suite/reference pairs through `restricted-curation-int-v1`; the 25 Boolean
requests keep the ordinary grammar. All 49 source/suite pairs are byte-identical
to preparation commit `ae125f442c780bf46dbb0e5f789cab655dfdbfa5`. Static admission
is not execution evidence. The active registry contains exactly the four additions
from the [proposal](../../records/curation/development-reference-validation/proposed-registry.json);
the [prior registry](../../records/curation/development-reference-validation/registry-before.json)
retains its exact earlier bytes. No source wrapper or modified reference is substituted.

The [execution plan](../../records/curation/development-reference-validation/execution-plan.json)
pins the driver and build operator, transitive image inputs, host controls, profile,
base image, commands and 49-request schedule. The single authorized build completed
on November 8, 2026 UTC. Its [raw receipt](../../records/curation/development-reference-validation/build-01.json)
and [image manifest](../../records/curation/development-reference-validation/image.json)
record image `sha256:82728f51231a8635a7be5b3bfdcbe88c33e96a419a770fd6d87856cb1e373373`,
arm64, 165,683,625 bytes. The eight shared services were unchanged, no course
containers remained, and the owned build context was removed. This establishes the
built image identity, not a verified runtime or a reference result. The global
reusable image manifest has not been advanced.

The execution activation flag is enabled in this candidate revision for independent
review. The exact command still requires explicit lead authorization before the
single attempt. No runtime probe, collection or reference execution has occurred.
The earlier preparation plan retains its non-executable preparation status.

```sh
python3 -m scripts.curation.prepare_development_references --plan
python3 -m scripts.curation.validate_development_references --plan
```

The completed build used the plan's fixed operator command and reviewed hashes.
Its `--target development-references` selects only this record directory. The default Mbpp/4 supplement target is unchanged.
`$PLAN_SHA256` denotes the SHA256 of the exact execution-plan bytes; the operator hash
is literal in that command. Both must match before the existing operator acquires its
shared sandbox lock or runs the reviewed Buildx command. It retains capacity checks,
private credential-free configuration, raw build output and service-preservation
checks. The prior operator bytes are retained as [inert history](../../records/curation/development-reference-validation/build-supplement-before.py.txt).

The build does not authorize execution or write an image manifest automatically.
The actual image and build evidence have been independently reviewed; `image.json`
is now retained, with its exact byte hash bound into the execution plan. The next
step is independent review and explicit lead authorization of this fixed command:

```sh
"/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python" \
  -m scripts.curation.validate_development_references --execute
```

That command uses the existing verified runtime, one isolation probe and 49 serial
requests of at most 10 cases. It exclusively creates `attempt-01`, reserves each
request in an exclusive intent file before calling the launcher, writes each raw
receipt before interpreting it or starting the next request, and stops on any
unexpected outcome, identity, boundary or cleanup evidence. The summary retains
438 original inputs (434 proposed-domain and four upstream-only), 27 separate
controls, and distinct started, retained, unstarted and unretained request counts.
An intent without a receipt leaves execution and cleanup unresolved even if a hard
interruption prevents the final summary. It does not prove the container started.
Before/after shared-service snapshots and preparation identity checks must agree.
An existing or partial attempt is never overwritten or retried automatically.

No stored research source was imported, collected or executed during the build or
preparation. Synthetic driver tests establish retention and refusal behavior only. Future ordinary assertion reports will lack generic same-call actual-value
diagnostics; the Mbpp/4 diagnostic extension and historical evidence are unchanged.
Two distinct humans must still review each specification/reference with actual
evidence before any defect is introduced. This is engineering preparation, not
human approval, model output, held-out evidence or authorization of a research run.
Preserve Austin et al. MBPP and Liu et al. EvalPlus attribution, underlying CC-BY-4.0
terms and the retained release Apache-2.0 notice. Codex prepared the new oracles,
fixtures, driver and operational prose.
