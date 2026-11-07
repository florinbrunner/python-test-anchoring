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
