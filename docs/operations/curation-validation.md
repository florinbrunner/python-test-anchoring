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

T032 validated the four inactive reference-stage packets for Mbpp/555, Mbpp/77,
Mbpp/100 and Mbpp/567 from PR #98 commit
`da6188a610b828f838720f867c83dc12f20ad540`. The unchanged packet and upstream bytes
remain under [source evidence](../../records/curation/development-reference-validation/sources).
Aarnav retains T011 and its original candidate, exposure and approval records.

The [completed attempt](../../records/curation/development-reference-validation/attempt-01/summary.json)
retains all 438 original cases in base/plus order, including duplicates, and 27
separate controls. All 465 collected test cases passed their authored assertions;
this count is not a count of individual assertions. The original denominator
contains 434 proposed-domain cases and four upstream-only Boolean cases, reported
separately below.

| Reference | Proposed-domain originals | Upstream-only Booleans | Separate controls | Passed test cases |
| --- | ---: | ---: | ---: | ---: |
| Mbpp/555 | 104 | 2 | 5 | 111 |
| Mbpp/77 | 117 | 2 | 5 | 124 |
| Mbpp/100 | 105 | 0 | 10 | 115 |
| Mbpp/567 | 108 | 0 | 7 | 115 |
| Total | 434 | 4 | 27 | 465 |

The authored oracle sums individual cubes minus integers for Mbpp/555, with
original input at most 108. Divisibility uses a quotient/multiple calculation
without a search. Original palindrome cases use ascending search with a fixed
ceiling of 99,999, above the largest original input of 45,689. Separate literal
controls cover large digit counts and carry boundaries. The collection oracle
uses sorted-copy equality; its suite checks length, equality and each original
element's identity after a single call. Boolean results use identity assertions.

Integer suites preserve `assert type(actual) is int`. T033 admits only their
24 exact suite/reference pairs through `restricted-curation-int-v1`; the other
25 requests retain the ordinary grammar. All 49 suite/reference pairs remain
byte-identical to preparation commit `ae125f442c780bf46dbb0e5f789cab655dfdbfa5`.
No wrapper, source repair, suite repair or extra invocation was used. The active
registry adds exactly four pinned references to the retained
[prior registry](../../records/curation/development-reference-validation/registry-before.json).

The single authorized build completed on November 8, 2026 UTC. Its
[raw receipt](../../records/curation/development-reference-validation/build-01.json)
and [immutable image manifest](../../records/curation/development-reference-validation/image.json)
identify image `sha256:82728f51231a8635a7be5b3bfdcbe88c33e96a419a770fd6d87856cb1e373373`,
arm64, 165,683,625 bytes. The build reused cached dependencies, preserved the eight
shared services, left no course containers and removed its owned build context.
The fixed build target remains `development-references`; the default Mbpp/4
supplement target is unchanged. The prior operator remains available as
[inert history](../../records/curation/development-reference-validation/build-supplement-before.py.txt).

After separate image and execution-plan review, one invocation at commit
`703f1fdbb887d8ee4ea79ee13c4021e3f235a7fd` ran the isolation probe before all
collection and reference execution. The 49 requests ran serially with at most
10 cases each. The probe and requests have 50 distinct container identities;
every receipt confirms the verified boundary and cleanup. All 49 intents and
49 raw request receipts are retained. No request is unstarted or unretained, and
no automatic retry occurred. The eight shared services and preparation evidence
remained unchanged. The [reusable image manifest](../../config/sandbox/reusable-image.json)
now points to this exact image, source/profile mapping and retained runtime evidence;
its promotion grants no research-run authority.

The completed invocation was:

```sh
"/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python" \
  -m scripts.curation.validate_development_references --execute
```

Do not rerun it. The existing `attempt-01` is exclusive and immutable evidence.
The driver reserves each intent before calling the launcher and writes each raw
receipt before interpreting it or beginning the next request. An intent without a
receipt would leave execution and cleanup unresolved even if a hard interruption
prevented the summary. An existing or partial attempt must not be overwritten.

The [reviewed execution plan](../../records/curation/development-reference-validation/execution-plan.json)
has SHA256 `546fd91a6d410ff0f8924f8d30de2027bdd8241ac3cab4371846068375f4ba69`.
The [retained attempt plan](../../records/curation/development-reference-validation/attempt-01/plan.json)
has SHA256 `e420edb245722f08195533893252f111db6098a8d0bfafd6b84131b37a59d0d7`.
They parse to identical JSON values; only the order of keys in `host_inputs_sha256`
differs. Their raw bytes and hashes are therefore distinct, and both are preserved.
The attempt contains 107 files. Its summary SHA256 is
`36719acfa52e182d0b4211d81b132ed150bdbd340dfd39a0c68f3197994b8a58`.

The receipts establish these fixed reference/assertion outcomes under the retained
runtime. They do not establish correctness over every input in the proposed domains.
Generic same-call actual-value diagnostics are absent; the existing Mbpp/4 diagnostics
and historical evidence are unchanged. Synthetic driver tests establish retention
and refusal behavior only. No stored research Python ran on the host.

This is curation engineering evidence, not human scientific validation, a model
pilot, held-out evidence or a research freeze. The packets remain inactive. Two
distinct humans must still review each specification/reference with the evidence
before any defect preparation. Preserve Austin et al. MBPP and Liu et al. EvalPlus
attribution, underlying CC-BY-4.0 terms and the retained release Apache-2.0 notice.
Codex prepared the oracles, assertions, driver, tests and operational prose.

## Later development batch: preparation only

[T035 / Issue #111](https://github.com/florinbrunner/python-test-anchoring/issues/111)
prepares Mbpp/429, Mbpp/57, Mbpp/226 and Mbpp/308 from PR #98 commit
`16ba03a9a6b671cea72044cad8cb073b5606b8b2`. The eight unchanged proposal/upstream
files remain under [batch source evidence](../../records/curation/development-reference-batch-02/sources).
Only these four already exposed development packets were read on November 8, 2026;
Mbpp/554 and later candidate bodies were not inspected. Aarnav retains T011 and its
candidate custody, ordering, exposure records and human-review arrays.

The [inert plan](../../records/curation/development-reference-batch-02/plan.json)
retains 432 originals in base/plus order, including duplicates: 116 for Mbpp/429,
105 for Mbpp/57, 107 for Mbpp/226 and 104 for Mbpp/308. Of those, 430 are in the
proposed domains. Mbpp/429 positions 58 and 90 remain separately classified as
upstream-only Boolean cases, with Boolean result elements. The 27 added controls
have their own denominator. These 459 prepared cases are split into 49 requests of
at most 10 cases; none has been executed by T035.

Each case records its raw arguments, argument index, literal runtime mapping,
expected value and exact return/element types. Only the two top-level Mbpp/429
arrays become tuples; scalar elements retain their types. Its arithmetic identity
is an oracle proposal. The packet explicitly requires human review before that
oracle is used, and the requirement remains **pending**. Agent calculations and
AST admission do not supply that review. Empty tuple controls check type and value;
they do not demand a distinct object from Python's shared empty tuple.

Mbpp/57 uses digit counts and place values to calculate a literal expected integer
from the original data. The suite permits in-place sorting while checking the
length, digit multiset and exact integer element types. Mbpp/226 uses code-point
positions and parity, including separate Unicode and combining-character controls.
Mbpp/308 uses a bounded heap over positional products. Original pair order breaks
numeric ties, so equal integer and float products retain the expected element
types. Boolean factors and Boolean N remain unchanged. This oracle shares primitive
multiplication with the reference and does not independently verify Python's
multiplication or signed-zero identity. Input length, value and element-identity
assertions check non-mutation after one implementation call.

The existing default grammar and 24 historical integer pairs remain unchanged.
`restricted-curation-types-batch02-v1` admits only the 49 exact later source/suite
pairs and uses a distinct report identity. Its additional syntax is a standalone
`assert type(bound_local) is TYPE`, with the fixed types int, bool, tuple, str, list
and float. The suites bind result elements to locals before checking their types.
Unknown or altered pairs, aliases, shadowing and broader reflection are refused.
This static admission does not register the references or authorize execution.

The [pending build inputs](../../records/curation/development-reference-batch-02/pending-build-inputs.json)
record current source hashes separately from prospective inputs using the inactive
[registry proposal](../../records/curation/development-reference-batch-02/proposed-registry.json).
There is no image ID, build receipt or runtime verification. The active registry,
reusable-image manifest and historical receipts remain byte-identical. Because the
type and report modules are image inputs, that historical image now refuses
verification against current sources. The three prior modules remain as
[inert source history](../../records/curation/development-reference-batch-02/historical-sources.json);
historical test checks use those pinned bytes without weakening production checks.

The only preparation command verifies retained bytes and prints the plan:

```sh
python3 -m scripts.curation.prepare_reference_batch02 --plan
```

A separately registered future task must reconcile the Mbpp/429 oracle clause and
obtain fresh exact source, plan, build, image and schedule review plus verified
isolation before any collection or execution. Real two-human specification/reference
review is still required before defect preparation. This preparation grants no
scientific approval, domain adoption, model result or freeze. The readiness target
remains November 19, with November 26 as the recovery target before December 3.

Preserve Austin et al. MBPP and Liu et al. EvalPlus attribution, the underlying
CC-BY-4.0 terms and retained release Apache-2.0 notice. Codex prepared these oracle
proposals, assertions, parser changes, tests and operational prose. Humans must
verify the contributions and substantially revise coursework prose before submission.

## Three-reference subset: isolated validation (T036)

On November 8, 2026, [Issue #114](https://github.com/florinbrunner/python-test-anchoring/issues/114)
registered an execution subset before observing outcomes. It includes only Mbpp/57,
Mbpp/226 and Mbpp/308: master request indices 13–48, containing 316 originals and
23 separate controls in 36 unchanged requests. The [split record](../../records/curation/development-reference-batch-02-validation/split.json)
keeps all 13 Mbpp/429 requests deferred, including its 116 originals and four
controls. Its arithmetic oracle still needs the specified human review. Even a later
reply does not expand T036. The immutable master remains 49 requests, 432 originals
and 27 controls, and remains incomplete.

The [operator plan](../../records/curation/development-reference-batch-02-validation/execution-plan.json)
binds every original global index and suite/reference hash, current source and host
inputs, concrete build command and the fixed serial execution command. Three exact
reference entries are enrolled in the active registry; membership is eligibility
only. One reviewed image build and one isolated validation attempt completed. The
[result record](../../records/curation/development-reference-batch-02-validation/result.json)
reports 339 passed cases/tests: 316 originals and 23 controls. These are case counts,
not assertion counts; a case can contain several assertions. The reusable-image
manifest now names the exact built image whose runtime, isolation and cleanup were
verified by this attempt.

The unchanged T035 generator assumes its historical active registry and therefore
refuses the evolved registry. The new baseline verifier instead checks the exact
reviewed master SHA-256 and all retained source, suite, reference, proposed-registry,
pending-build and preparation-driver bytes. It neither regenerates the master nor
runs an oracle. Historical regression tests bind original registry/image/operator
inputs explicitly; production runtime identity checks remain strict. The secret
scanner's finite artifact checks use the same immutable master and exact fields,
not self-declared or arbitrary registry values.

```sh
python3 -m scripts.curation.validate_reference_batch02 --plan
```

The [initial source/oracle/operator review](https://github.com/florinbrunner/python-test-anchoring/pull/116#issuecomment-6719813803)
found no substantive blocker. The [build approval](https://github.com/florinbrunner/python-test-anchoring/pull/116#issuecomment-6719872480)
bound the exact operator and [build plan](../../records/curation/development-reference-batch-02-validation/build-plan.json).
The single [build receipt](../../records/curation/development-reference-batch-02-validation/build-01.json)
completed at 09:35:28 UTC on November 8. It retained the exact
[image manifest](../../records/curation/development-reference-batch-02-validation/image.json):
arm64, 165,691,430 bytes, non-root user 65532:65532. Sampled spare capacity was
8.67 GB RAM and 13.9925 CPUs, with 18.17 GB free host disk. These observations
are not a capacity reservation or a measure of Docker disk-image free space.
The receipt confirms unchanged shared services, zero remaining course containers
and removal of the owned build context. It does not establish runtime isolation.

The retained image, sampled capacity and preservation evidence received independent
review. After exact-head execution review and technical CI, the lead
[approved one attempt](https://github.com/florinbrunner/python-test-anchoring/pull/116#issuecomment-6719958389).
The [fresh probe](../../records/curation/development-reference-batch-02-validation/attempt-01/probe.json)
verified isolation before all 36 serial requests completed in distinct containers,
with at most ten cases per request. All 37 containers, including the probe, have
confirmed cleanup. There were no unstarted or unretained requests, no retries and
no changes to prepared bytes or the eight shared-service snapshots.
The [summary](../../records/curation/development-reference-batch-02-validation/attempt-01/summary.json)
and raw request receipts retain the original global indices and denominators.

| Reference | Passed original cases | Passed separate controls |
| --- | ---: | ---: |
| Mbpp/57 | 105 | 6 |
| Mbpp/226 | 107 | 7 |
| Mbpp/308 | 104 | 10 |
| Total | 316 | 23 |

The exact [executed driver](../../records/curation/development-reference-batch-02-validation/executed-driver.py.txt)
and both plan versions remain unchanged. The reviewed plan has SHA-256
`e23de1ec3226a0cc6c48f1a1252156f46555fb4edb16df58041b97e0124107a0`;
the [executed intent](../../records/curation/development-reference-batch-02-validation/attempt-01/plan.json)
has SHA-256 `2b784733f5485f3d7ac43857cad8a736325b6b09cb81ee98fc11c78877c688cb`.
Their parsed key/value pairs and all ordered lists are identical. Only ordering of
the 19 host-input hash object keys differs: the driver reconstructs that mapping
from a set before serializing the executed intent. Neither byte version was
normalized afterward. Their activation flags and next-action text are historical
intent; the exclusive attempt directory prevents reuse. No further execution is
authorized by this result.

The scanner permits output checksum fields only for the finite probe/request paths
and recomputes them from retained raw bytes. The two input hashes in each request
outcome must match that request's immutable master entry and independently hashed
suite/reference bytes at their exact structured fields. Other paths, altered
material, misplaced fields and unrelated entropy still fail.

These are engineering checks of references. Mbpp/57 and Mbpp/308 domain approval
remains pending, and all candidates retain the separate two-human specification and
reference review before defects. The Mbpp/308 oracle shares primitive multiplication;
it checks stable tie element types but does not independently establish signed-zero
identity. No domain adoption, model pilot, held-out result or research freeze is
claimed. November 19 readiness and November 26 recovery remain the targets.

Codex authored the subset operator, regression checks and operational prose. The
original MBPP/EvalPlus attribution and source licenses remain unchanged. Humans must
verify these contributions and substantially revise any coursework prose before
submission.

## Third batch: inert preparation for Mbpp/554 and Mbpp/11

T037 retains the four exact proposal/upstream files from T011 PR #98 at
`91c283be7ef6f1fadecd63954add78234d9d5182` in the
[batch03 source archive](../../records/curation/development-reference-batch-03/sources).
The [preparation plan](../../records/curation/development-reference-batch-03/plan.json)
contains 213 originals in their existing base-then-plus order, including duplicates,
and the eleven controls already present in those packets. Original and control
batches stay separate, giving 24 fixed requests of at most ten cases each.

| Reference | Proposed-domain originals | Upstream-only originals | Separate controls | Requests |
| --- | ---: | ---: | ---: | ---: |
| Mbpp/554 | 106 | 1 | 5 | 12 |
| Mbpp/11 | 106 | 0 | 6 | 12 |
| Total | 212 | 1 | 11 | 24 |

The Mbpp/554 upstream-only case remains at combined index 32 / plus index 29 with
three exact `False` values. Its proposed result is an empty list; it does not enter
the exact-integer domain denominator. The low-bit oracle filters each position in
order, retaining negative odd integers and duplicates. Each prepared test requires
an exact list result and exact integer elements, a new output list, and preservation
of the input's length, values and element identities. The existing empty-list control
remains an explicitly proposed extension of the upstream nonempty contract. Human
domain review is still pending.

For Mbpp/11, the oracle enumerates matching Unicode code-point indices and omits the
set containing the first and last matches. A single occurrence therefore disappears
once. All other positions stay in order, and the result must have exact type `str`.
The runtime argument records preserve exact list, integer, Boolean and string values
without coercion. These calculations and literal assertions are proposals; no stored
candidate or suite was imported, collected or executed.

The finite `restricted-curation-types-batch03-v1` route uses the existing bound-local
type assertion syntax for only the 24 exact source/suite pairs. Its report identity,
`restricted_pytest_curation_types_batch03_v1`, is distinct from the default route and
both historical curation routes. The original 24 and batch02's 49 admission pairs
and identities are unchanged. Altering either source or suite returns to ordinary
admission, which refuses the curation type assertions.

The [pending build inputs](../../records/curation/development-reference-batch-03/pending-build-inputs.json)
separate current source hashes from prospective inputs containing the two additions
in the [inactive registry proposal](../../records/curation/development-reference-batch-03/proposed-registry.json).
At the T037 preparation freeze, the active registry and reusable-image manifest
remained byte-identical to T036. Because the admission source changed, that image
describes historical inputs;
it cannot verify this checkout. The exact prior admission source is retained in the
[historical source archive](../../records/curation/development-reference-batch-03/historical-sources.json).
Historical tests reconstruct the complete original source maps and retain strict
production rejection of changed inputs. The T036 plan command above likewise
refuses the changed checkout; its completed receipts remain unchanged.

```sh
python3 -m scripts.curation.prepare_reference_batch03 --plan
```

This historical command verifies inert preparation against its original registry.
After T038 enrollment it refuses the changed checkout, so use the current command
below to verify the immutable T037 bytes and proposed execution schedule. T037
grants no domain adoption, human scientific verdict, designated defect, model
result or freeze. Deferred Mbpp/429 remains outside this work.

Aarnav and T011 retain candidate custody, original ordering, exposure records and
human-review arrays. Two distinct human specification/reference reviews still
precede defect preparation. Only the pinned Mbpp/554 and Mbpp/11 bodies were read
for this increment; no Mbpp/608 or later body was inspected. November 19 readiness
and November 26 recovery remain the targets.

Codex authored the preparation driver, finite admission table, tests and operational
prose. Austin et al. MBPP and Liu et al. EvalPlus attribution, underlying CC-BY-4.0
terms and the retained release Apache-2.0 notice remain in the copied records.
Humans must verify these contributions and substantially revise coursework prose
before submission.

## Third batch: completed isolated reference validation

T038 enrolls exactly the two prepared references, `Split` and `remove_Occ`, by copying
T037's complete registry proposal. Every earlier registry entry stays unchanged.
The [baseline verifier](../../scripts/curation/reference_batch03_baseline.py) anchors
the preparation plan to SHA-256
`baaa66863a256c70920a436d2e38a2c6c08a5b95955b62387beed188d00c514f` and checks every
retained source, suite, reference and preparation artifact against that plan. It
reads these files as bytes and data; it does not import or execute their Python.
The [new execution plan](../../records/curation/development-reference-batch-03-validation/execution-plan.json)
preserves all 24 request indices, including original order and duplicates.

One approved build completed on November 8 at 20:18:03 UTC. The
[build receipt](../../records/curation/development-reference-batch-03-validation/build-01.json)
retains all 37 events and fourteen successful command captures. Its exact input
[build plan](../../records/curation/development-reference-batch-03-validation/build-plan.json)
has SHA-256 `758ab0c39ef283c9c95f79fd0358b213f35a34b1a2d90972796a04159abeeb1f`.
The [candidate image manifest](../../records/curation/development-reference-batch-03-validation/image.json)
is derived directly from the receipt's `image_verified` event. It identifies the
built arm64 image
`sha256:4a776e801952e692ac7091f1d2fdf734e8ee5f8d35423216d58356ea2b8f4cc2`;
it does not establish isolation or reference behavior.

The capacity sample recorded 11,840,941,424.64 spare memory bytes, 13.9921 spare
CPUs and 26,842,730,496 host free disk bytes. These are observations, not resource
reservations or a measurement of Docker disk-image free space. All eight shared
service snapshots are byte-identical before and after the build. No course
container remained, and the owned build context was removed. Do not rebuild.

After separate
[execution approval](https://github.com/florinbrunner/python-test-anchoring/pull/122#issuecomment-6726683203),
the sole attempt completed on November 8 from 20:26:53 to 20:27:01 UTC. The fresh
isolation probe passed before 24 serial reference requests. All 25 distinct
containers had verified configurations and boundaries and confirmed cleanup. No
request was partial, unstarted or unretained; all eight shared services remained
byte-identical through build and execution. The
[run summary](../../records/curation/development-reference-batch-03-validation/attempt-01/summary.json)
and [aggregate result](../../records/curation/development-reference-batch-03-validation/result.json)
retain the full denominators.

| Reference | Proposed-domain originals | Upstream-only originals | Separate controls | Requests | Passed cases |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mbpp/554 | 106 | 1 | 5 | 12 | 112 |
| Mbpp/11 | 106 | 0 | 6 | 12 | 112 |
| Total | 212 | 1 | 11 | 24 | 224 |

All 672 setup/call/teardown reports passed. The exact prepared suites contain 2,447
assertions. The reusable-image manifest now points to the actual image above,
backed by the build, isolation and reference receipts. Its
[previous manifest](../../records/curation/development-reference-batch-03-validation/reusable-image-before.json)
is retained byte-for-byte for historical checks. No admission or runtime grammar
changed, and production identity verification remains strict.
Tests reconstruct the exact older registry and build operator from the new
[registry archive](../../records/curation/development-reference-batch-03-validation/registry-before.json)
and [operator archive](../../records/curation/development-reference-batch-03-validation/build-supplement-before.py.txt),
so prior evidence and its original identity checks remain intact.

```sh
python3 -m scripts.curation.validate_reference_batch03 --plan
```

This command only verifies and prints the current plan. It binds the complete
schedule, source and host hashes, profile, baseline verifier, execution driver and
fixed build operator. Source and host hash maps are sorted, and verification checks
the exact serialized plan bytes. The initial
[disabled plan at `71aaddd`](https://github.com/florinbrunner/python-test-anchoring/blob/71aaddd397436ec6e5a9a6e9fbc0bf07615363d5/records/curation/development-reference-batch-03-validation/execution-plan.json)
remains unchanged in Git, with SHA-256
`0e41fd0933dd943eda5e2e859d88470a26bdd8233e663f15ed14849e5aa83d3a`.
Disabled-phase tests still patch both flags to false and verify refusal before
process, image or attempt access.

The command below was executed once at commit
`c64b66ffc46c6c3a27bbe98300d30d6b819f5422`; it is retained for provenance and must not
be rerun. The reviewed and executed plans are byte-identical, with SHA-256
`0e22a5f3774f9e73024234df5e8618dd182f87036fb8f06e88084dc4efa241a3`.
The plan binds the candidate image manifest at SHA-256
`7c46ed38a7bb96f922d2e856a68e3b9628b07d69952185c8b4e26487adceb156`.
All 58 attempt files, the reviewed build plan, all three raw build files and the
executed driver remain unchanged. The plan's pending-action prose is preserved as
pre-execution intent; the receipts and results above record the completed outcome.

```sh
"/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python" \
  -m scripts.curation.validate_reference_batch03 --execute
```

The operator reserved one exclusive attempt and retained launch intent and raw
receipts before interpreting each outcome. Its existing reservation prevents an
automatic repeat. Receipt regressions check exact plan order, input and output
identities, raw report hashes, serial timestamps, all case totals and cleanup.
There was no host execution fallback or retry. Finite scanner bindings recompute
raw output hashes and bind outcome identities to the original prepared indices;
altered or misplaced material remains rejected.

The 212 proposed-domain originals, one upstream-only three-False original and eleven
separate controls stay distinct. The empty-list Mbpp/554 control remains a proposed
domain extension observed only as an engineering control. It supplies no human
adoption or scientific verdict. T011 custody, its human-review arrays and the two
human specification/reference reviews before defect preparation remain unchanged.

Independent engineering review accepted the source/oracle proposals, finite
admission pairs, registry delta, operator, exact build and execution activations,
and [actual run evidence](https://github.com/florinbrunner/python-test-anchoring/pull/122#issuecomment-6726720264).
Final integration still requires exact-head review and required CI. These results
do not approve a domain, designate a defect, complete T011 or authorize model
work. Deferred Mbpp/429 remains separate. November 19 readiness and November 26
recovery remain the targets.

Codex authored this operator, inert and synthetic tests, historical test overlays
and operational prose. These are engineering artifacts, not model or held-out
results. The source attribution retained by T037 remains unchanged; humans must
verify contributions and substantially revise coursework prose before submission.

## Fourth batch: nine inactive reference plans

T054 prepares [nine inactive plans](../../records/curation/development-reference-batch-04/plan.json)
from the eighteen exact packet/upstream blobs at
[PR #154 head](https://github.com/florinbrunner/python-test-anchoring/tree/c8067b72ae285448147adc51d9fe99b177bce045).
The retained copies preserve their original bytes and Git blob identities, so fresh
checkouts and CI need neither an unmerged object nor network access. T011 and Aarnav
retain source, proposal, exposure and human-review custody. No other candidate body
was inspected for this increment.

| Reference | Proposed-domain originals | Upstream-only originals | Separate controls | Requests |
| --- | ---: | ---: | ---: | ---: |
| Mbpp/608 | 106 | 2 | 8 | 12 |
| Mbpp/282 | 107 | 0 | 7 | 12 |
| Mbpp/389 | 37 | 2 | 7 | 46 |
| Mbpp/239 | 107 | 0 | 8 | 12 |
| Mbpp/797 | 102 | 3 | 8 | 12 |
| Mbpp/732 | 115 | 0 | 6 | 13 |
| Mbpp/284 | 106 | 0 | 9 | 12 |
| Mbpp/751 | 108 | 0 | 9 | 12 |
| Mbpp/807 | 108 | 0 | 7 | 12 |
| Total | 896 | 7 | 69 | 143 |

Each plan pins its source, public proposal, entry point, domain and complete upstream
case identity. Original base then plus order, duplicates and Boolean types are
preserved. Controls follow in separate requests. Lucas uses one case per request;
other requests contain at most ten cases and 131,072 suite bytes. The proposed
suite strings assert exact output and nested element types and values, signed float
zeros, list order and length, unchanged arguments and nested list identities.
Subtraction additionally requires a new list distinct from both arguments.

The [preparation driver](../../scripts/curation/prepare_reference_batch04.py) computes
proposed expected values only from inert data using independent mathematical
characterizations: Stirling second-kind Bell counts, the iterative Fibonacci Lucas
identity, endpoint-count doubling-sequence DP with prefix sums, direct odd-interval
enumeration, literal character translation, an equality counterexample scan, a flat
child-to-parent heap check and a low-bit first-odd scan. Small set partitions and
short doubling sequences are independently enumerated in tests. These finite
controls do not prove reference correctness.

Subtraction uses exact integer arithmetic for integer pairs. Mixed pairs first
convert integers to binary64 exactly, justified by the magnitude bound of 1,000,000,
which is below 2^53. The oracle forms exact rational binary64 operands, subtracts
rationals and rounds once. Exact zero is negative only when its zero left operand
is negative and its zero right operand is positive; nonzero exact cancellation
produces positive zero. Separate controls cover all zero-sign combinations,
mixed integer/float zeros, cancellation, output types, order and unchanged inputs.
This proposal relies on trusted Python Fraction/binary64 conversion semantics,
which remain a stated oracle limitation and a pre-execution review obligation.

Mbpp/284 uses `bounded_builtin_equality_v1`: both argument roots start at depth zero,
the argument vector is excluded, and all node occurrences across both arguments
count toward 1,000, including repeated acyclic aliases. Maximum depth is eight.
Each selector item has the target's exact built-in type. Original Boolean and float
values retain their types; numeric equality preserves ordinary built-in semantics.
Pure domain membership reads data only; no retained source is loaded as a DataTask.

```sh
python3 -m scripts.curation.prepare_reference_batch04 --plan
```

This command only recomputes and verifies the retained deterministic plans and
artifacts. It never parses, compiles, imports, collects or executes retained Python.
The retained T054 preparation keeps its build, execution and research approval
flags false. T057 separately reviewed finite admission, registry enrollment, exact
build inputs and image, then verified isolation for the single engineering
qualification recorded below. The full validation remains unexecuted.

The proposed limits retain ten seconds including collection, 256 MiB memory, one
CPU, 32 processes, 16 MiB writable space and 65,536 output bytes per serial request.
Lucas n = 33 entails 11,405,773 unchanged recursive source calls and a conservative
depth bound of 34. T057 qualified this one separate control under those unchanged
limits; resource safety for every other suite remains unmeasured. No host benchmark, memoization,
repair, costly-input removal, automatic retry or budget increase is authorized.

Real two-human specification/reference verdicts, domain adoption, defect/witness
approval and final freeze remain separate and pending. Agent checks are engineering
preparation, not human scientific validation or research results. The historical
12 zeros, source/protocol invariants and approved Mbpp/4 syntax-only fixtures remain
unchanged. November 19 readiness and November 26 recovery remain the targets.

Codex authored the proposed oracles, inert suites, driver, tests and operational
prose under Florin. Austin et al. MBPP and Liu et al. EvalPlus attribution, underlying
CC-BY-4.0 terms and the retained release Apache-2.0 notice remain preserved. Humans
must verify contributions and substantially revise AI prose before coursework
submission.

## Batch04 finite admission and one Lucas qualification

T057 continues the disabled T055 implementation and binds the nine unchanged
T054 reference plans to a separate
[finite admission plan](../../records/curation/development-reference-batch-04-admission/plan.json).
Its 143 exact suite/reference pairs preserve all 903 original cases, including
seven Boolean diagnostics outside the proposed domains, and 69 separate controls.
The new grammar admits exact builtin type assertions on bound values and fixed
nonnegative literal-index paths. A no-argument `float.hex()` assertion requires a
preceding exact float type assertion on the same path. The ordinary grammar and
batch01/02/03 authorization tables retain their existing meanings.

The [qualification plan](../../records/curation/development-reference-batch-04-qualification/execution-plan.json)
was initially disabled, then separately activated for the one completed build and
qualification. It enrolls only the nine reference identities and binds one
unchanged Mbpp/389 control: local request 45, concatenated
global request 69, `n = 33`. Its source-derived cost is 11,405,773 recursive calls
and depth bound 34. One fresh boundary probe and this one control are the complete
qualification schedule. The original 143 validation requests remain unexecuted;
a later activation must disclose the repeated exposure to this control.

We retain the prior module, registry, image manifest and builder as
[hash-bound inert archives](../../scripts/curation/reference_batch04_admission.py).
Historical tests reconstruct their original source manifests from those bytes.
Production image verification remains strict, so the old image cannot authorize
the changed admission source or registry. Preparation and tests treat stored
batch04 Python as bytes. Actual admission and collection occur only inside the
verified container.

The first review covers the exact source, enrollment, oracle and suite identities,
build command and fixed schedule. After affirmative lead activation, the existing
builder may make one cached build using the approved recipe in
[sandbox operations](sandbox.md#candidate-fixed-restricted-launcher-and-image-recipe). The existing pinned
base and dependency cache must be available; absent image-store tags alone do not
establish a cache miss. Keep the approved default build-stage network recipe,
`--pull=false`, and unchanged dependency layers, with no download fallback or
shared builder mutation. The separate image, capacity and boundary-command review
must precede execution activation.

The plan supplies the exact operator command and hashes. Check it without Docker:

```sh
"/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python" \
  -m scripts.curation.qualify_reference_batch04 --plan
```

Once separately activated, the driver uses the existing exclusive sandbox lock,
credential-free Docker control, one probe and one unique request container. The
limits remain ten seconds including collection, 256 MiB, one CPU, 32 processes,
16 MiB writable space and 65,536 output bytes. Raw and partial receipts precede
interpretation; failure, timeout, identity mismatch or uncertain cleanup stops the
attempt with no retry, repair, removed input or larger limit. Shared services must
match before and after. A passing control establishes only this engineering
qualification, not resource safety for every suite. Human reference/domain and
defect/witness reviews remain pending, and Mbpp/429 retains its human
oracle-before-use gate.

On November 16, T057 completed the single approved cached image build, one fresh
boundary probe and the unchanged Mbpp/389 control. The control passed its one
collected case with no failures in 0.512 seconds; the probe took 0.114 seconds.
The reviewed outer receipts confirm two distinct serial containers, complete
442-byte request delivery, verified cleanup and eight unchanged shared services.
The [archived result](../../records/curation/development-reference-batch-04-qualification/result.json)
reconciles the four public outer receipts through inert JSON verification. The
full twelve-file raw attempt remains in the task's private evidence directory.
The reusable image manifest now identifies this qualified image; prior image,
registry and module bytes remain preserved in the admission archive.

This is one engineering qualification. All 143 original validation requests remain
unexecuted, with 903 originals (896 proposed-domain inputs and seven Boolean
diagnostics) and 69 separate controls unchanged. A later full validation needs its
own reviewed activation and must disclose the prior execution of this control.
One passing control does not establish resource safety for every suite, research
approval or a human scientific verdict. Two-person scientific reviews and final
freezes remain pending, and Mbpp/429 remains excluded behind its oracle gate.

## Prospective timing after November 16, 2026

Historical entries above describe the gates in force at those attempts and remain
unchanged. For future preparation, the owner-approved
[review-timing contract](../research/protocol.md#prospective-human-review-timing)
permits reference/defect/witness preparation before final human material verdicts.
Technical validation, complete immutable materials and the pre-output freeze remain
required. Mbpp/429's separate human oracle-before-use requirement still applies.
The amendment supplies no actual 143-reference validation or missing defect evidence.

The existing `DataTask` default still requires two approvals for a generation bundle.
The explicit `prospective_freeze` route validates the complete 20/100 material map and
binds the selected task; `preparation=True` remains preparation only. Actual generation
must also pass the existing reviewed authorization. Its optional `review_timing_freeze`
evidence binds the complete manifest, exact approved proposal, eight frozen evidence
references and the existing review-state custody path. No active record is shipped.
The evidence groups are `materials`, `technical_validation`, `generation_bundles`,
`prompts_response_policy`, `model_tokenizer_environment`, `schedule_seeds`,
`scoring_eligibility` and `exposure_amendment`. Lead review must verify their complete
contents, successful technical evidence, pre-output provenance, material-exposure
exclusions and Mbpp/429's separate oracle decision; hashes alone prove none of these.

Use existing immutable task records and their `reviews` arrays for actual human
attestations. A small disposition snapshot links each expected task record and its
material digest, critical reason, dispute resolution and outcome-exposed humans.
It supplies no new review form or human verdict. Retain successive snapshots and
reasons in the existing curation records; preserve each prior version. The fixed
live disposition path is a current view of an independently retained immutable
snapshot. A scoring snapshot must match that current view, so an older approval
cannot conceal a later critical finding or reopened dispute. Keep model
outputs/scores outside reviewer access procedurally until the whole batch resolves.
Update the live disposition before any further affected call after a finding;
authorization rechecks it for every new call and a critical finding stops the active shard.
A critical reason invalidates every paired cell for the material version, across
all model manifests; operators must stop affected jobs and update every affected
run's record. The code cannot revoke an already executing remote call.

Scoring plan version 3 adds `review_timing: {freeze, state}` to the existing version 2
response-envelope plan. Both references are pinned; the original generation attempt
must already carry the same prospective freeze. Version 1/2 plans cannot promote
such attempts, and version 3 cannot promote historical attempts. Pending or invalidated
batch cells retain raw artifacts, expected/attempted counts and no released scores.
Only unchanged materials with two unexposed humans and resolved disputes release the
original outputs. A disposition snapshot may include development reviews alongside
its evaluation batch; batch scoring depends on its own task verdicts. A final held-out
primary estimate additionally requires current content-bound release of every one of
the 20 development and 100 evaluation materials, every expected cell and all 100
held-out tasks. Missing development verdicts, stale snapshots, exposure, disagreements
and critical findings block that estimate; invalidations are unresolved eligibility,
never zero-scored removals.
Scoring snapshots are for authorized analysts in existing output custody and must
not be served to pending material reviewers.

## Completed fourth-batch reference validation

The sole T060 reference batch completed on November 17, 2026 (UTC). Independent
raw replay accepted all 143 requests and 972 cases: 903 original inputs, comprising
896 proposed-domain inputs and seven upstream-only Boolean diagnostics, plus
69 separate controls. All 2,916 phase reports passed, with no failed, skipped or
missing cases. The [aggregate result](../../records/curation/development-reference-batch-04-validation/result.json)
retains the nine task counts, timing and planned/attempted denominators; its
[custody bindings](../../records/curation/development-reference-batch-04-validation/custody.json)
identify the executed source, frozen master, exact activated plan, private raw
summary and independent review. The raw case bodies and service inspections remain
in private custody.

One fresh probe and 143 serial request containers were cleaned, and the eight
shared service records were byte-identical before and after. A later global
inventory at 04:30:49 UTC found the same ten containers: eight running services,
two foreign stopped containers and no course containers. The command took
48.319 seconds for this cached-image batch. Its timing does not estimate project
hours or future runtime. The prior T057 Lucas control exposure was declared before the full batch.
No source, suite, oracle, expected value, order or limit changed, and no retry ran.

These are engineering reference results. Human material adoption and reviews,
Mbpp/429's oracle-before-use gate, and the remaining reference, designated defect,
witness and exposure closure for all 20 development tasks remain separate. This
increment does not complete T060 or supply held-out or model evidence. Codex authored
the operator and this record; humans must verify the contribution and substantially
revise AI prose before coursework submission.

## Fixed three-task engineering qualification

T063 retains the first three candidates in the original development selection
order: Mbpp/555, Mbpp/77, and Mbpp/100. Their
[selection freeze](../../records/curation/development-small-batch-01/selection-freeze.json)
precedes defect authoring, and the
[material manifest](../../records/curation/development-small-batch-01/materials.json)
binds the unchanged references, designated defects, and independently derived
witnesses. Authentic human review arrays remain empty; engineering review supplies
none of those verdicts.

The [completed qualification](../../records/curation/development-small-batch-01-validation/README.md)
retains three reference witness passes and three expected designated bug assertion
failures, independently replayed from all six strict reports. One probe and six
serial request containers were cleaned; current service records were unchanged.
The immutable DataTask validation guard completed inside the verified image. This
closes these three engineering packets; including the separate legacy Mbpp/4 packet
gives four of 20 development tasks with technical materials, while authentic human
adoption and the remaining broader closure are still pending.

The [inactive PACE package](../../records/pilot/development-small-batch-01/README.md)
binds 18 canonical A/B requests with seeds 11, 22, and 33, using the existing
generation tooling. Its archive excludes evaluator and local qualification data.
Human material verdicts, exact owner run/budget approval, and actual manual PACE
environment/tokenizer/rendered-token preflight remain required. Preparation does
not authorize a GPU launch or complete the broader 20-task material closure.

## Mbpp/429 typed witness preparation

T069 preserves the exact prospective Mbpp/429 material, handoff and pair
projection from T060. The preparation helper returns a disabled COPY-only image
context. It derives two registry entries and one image-only schema record from
the pinned projection. The tracked registry and historical 49-pair Batch02 table
stay unchanged.

The dedicated image entrypoint validates the readonly material inside the image
and admits only the exact reference and designated-defect frames. Its scoped host
report verifier checks the same registry digest and pair identity with the existing
Batch02 report kind. The scanner verifies the original public provenance hash and
the two exact derived registry fields.

This preparation contains no paired witness observations. T060 retains custody of
the eventual paired run and accepted T068 reference evidence. Separate exact-image,
platform and launch review are required before any probe or isolated request.
