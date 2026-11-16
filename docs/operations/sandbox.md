# Execution boundary and current no-go

T002 acceptance is recorded by exact-head lead review and merge. The reusable
source supports exact-byte requests
through a finite implementation registry and fixed reviewed activation records.
`execute()` delegates to that gated backend; absent or invalid activation returns
`infrastructure_error` with reason `execution_not_authorized_or_verified`.
Pilot/evaluation activation remains absent. A compatible registry-bound image
and the bounded two-request engineering API proof are recorded below. The earlier isolated fixed probes and engineering corpus below remain
valid evidence for their recorded inputs, not research results. No model-generated
suite has run on this Mac or in CI. Neither caller booleans nor environment flags
bypass activation, and collection has no host fallback.

## Initial runtime observation on November 6, 2026

Read-only `docker version`, `docker info`, context inspection and image metadata
identified Docker Desktop 4.38.0 (181591), Engine 27.5.1, runc 1.1.12 and kernel
6.12.5-linuxkit. The explicit local `desktop-linux` context uses a Unix socket.
The daemon then reported `name=seccomp,profile=unconfined` and `name=cgroupns`.
A cached `python:3.12-slim` image reported Python 3.12.15. Its presence does not
establish a pinned, audited sandbox environment or a usable isolation boundary.
The updated observations and upgrade receipt are in
[status.json](../../config/sandbox/status.json); the initial versions remain above.

Docker's [CVE-2025-9074 advisory](https://docs.docker.com/security/security-announcements/#docker-desktop-4443-security-update-cve-2025-9074)
reports that affected containers could reach the Engine without a socket mount;
Docker Desktop 4.44.3 fixes that issue. The observed server predates that fix.
The [runc CVE-2025-52881 advisory](https://github.com/opencontainers/runc/security/advisories/GHSA-cgrx-mc8f-2prm)
also includes the observed runc version in its affected range. No exploitability
claim for a proposed restricted configuration is made: its mitigations have not
been verified. These findings rejected that initial runtime for T002.
The cited patched versions are specific advisory fixes, not a complete safety baseline.

A read-only inventory found eight running containers: `tid-test-pg` and
`tid-test-pg-55433` through `tid-test-pg-55439`. Seven reported 2 days uptime and
the last reported 45 hours. Compose project labels were empty; T+ID ownership is
inferred from names. A Docker restart or upgrade could disrupt these workloads.
During that initial preflight, no containers, images, daemon settings, services or
shared assets were changed. The lead deferred runtime changes until the owner
decision and coordination described below.

Run the repeatable negative preflight from the checkout root:

```sh
python3 -m src.test_anchoring.execution.preflight
```

It inspects only local Docker metadata, emits a structured refusal and exits 1.
Missing Docker, an unreachable daemon, malformed metadata, a remote endpoint or
unknown versions cannot produce a successful preflight. Even a newer server
returns a refusal because metadata is not live boundary verification. The version
checks cover the named advisories only and require review before a future run.

## Coordinated upgrade and restoration on November 6

Florin selected the Docker upgrade in [O007](https://github.com/florinbrunner/python-test-anchoring/issues/53).
T+ID is managed in Claude App. Its existing operations owner confirmed no active
local consumers, held new Docker jobs and stopped its watchdog for the maintenance
window at 7:15 p.m. ET. The course lead then used the official `docker desktop update`
command to install Docker Desktop 4.98.0 (245422). No acceptance flag, manual data
migration, pruning, container recreation or remote infrastructure change was used.

The separately downloaded official Apple silicon installer matched Docker's SHA256,
and both that app and the installed app passed signature verification and Apple
notarization assessment with Docker Inc Team ID `9BNSXJN65R`. The resulting runtime
reports Engine 29.9.2, runc 1.5.2, kernel 7.0.14-linuxkit and built-in seccomp.
The compact receipt and version-specific vendor installer/checksum URLs are retained
in [status.json](../../config/sandbox/status.json). The measured SHA256 is retained
in [O007's completed upgrade receipt](https://github.com/florinbrunner/python-test-anchoring/issues/53).

All eight PostgreSQL containers restarted automatically. Their exact container IDs,
image IDs, mounts, port bindings and restart policies match the pre-upgrade inventory.
The base instance uses a data volume. The seven port-suffixed instances instead
use a 1 GiB tmpfs at `/var/lib/postgresql/data`; their temporary database contents
reset during restart. The comparison establishes unchanged container configuration
and volume identity, not byte preservation of database contents. T+ID had confirmed
these lane databases had no active consumers and were safe to restart.
Its bounded read-only SQL identity/readiness check passed on ports
55432–55439 before and after the update. At 7:24 p.m. ET, its operations owner also
confirmed all eight databases healthy, the watchdog restored and the hold lifted.
The installer was detached and temporary installer/inventory files were disposed of
after this durable receipt and restoration verification; no vague backup was created.

The original runtime-version blocker is resolved. The current metadata preflight
still refuses standalone execution because metadata alone cannot verify a live
boundary or authorize a request. The gated backend separately checks runtime
metadata, activation and each actual boundary probe. A patched runtime and
successful database restoration are not sandbox acceptance or research evidence. Per-container isolation, explicit resource controls and live boundary
verification below remain required before any generated source executes.

## Implemented contract

[Preparation](../../src/test_anchoring/execution/preparation.py) accepts only raw
immutable bytes for one suite and one implementation, hashes each byte sequence
with SHA256 and packages them as `test_suite.py` and `implementation.py`. It does
not decode, parse, normalize, trim or repair either source. No evaluator-only
reference label, task path, witness, hidden test or sibling implementation enters
this package. Retain the original generation artifact separately. The 128 KiB
per-file preparation guard raises an error for oversized input; this is a caller
error requiring disposition, not an automatically assigned model zero.

[Evidence](../../src/test_anchoring/execution/contract.py) uses these fields:
`status`, `collected`, `passed`, `failed`, `skipped`, `trusted_outer_completion`,
`suite_sha256`, `implementation_sha256`, `runtime_provenance` and `reason`.
Status is `passed`, `failed`, `invalid`, `timeout` or `infrastructure_error`.
The scoring adapter must keep infrastructure errors unresolved and perform
independent valid-input/designated-defect attribution. An execution failure alone
is not evidence that the designated defect was exposed.

The classifier consumes synthetic or future trusted outer observations, never a
suite's stdout as authority. It checks containment, environment freshness, cleanup
and observer health before assigning model outcomes. Missing evidence at any of
those boundaries is an infrastructure error, including missing cleanup after a
timeout. `trusted_outer_completion` means that the outer observer established the
final disposition, including a verified kill; it does not mean the suite finished
normally. Missing outer disposition stays unresolved infrastructure. The separate
`suite_completed` observation records normal suite completion. A zero exit without
suite completion is invalid once the outer disposition is established. Every status,
including infrastructure errors, requires nonempty runtime provenance. Completed outcomes
require 1–10 collected cases and exhaustive counts. Empty, malformed, forbidden,
over-limit, incomplete and skipped suites are invalid; timeout stays separate.
The proposed development rule rejects any skipped case, including skipped-only
suites; skip/xfail, loops, randomization and forbidden constructs still require a
reviewed development freeze before research scoring. This classifier does not
recognize forbidden source or provide an AST safety guarantee.

Observation flags and counts cannot authenticate an untrusted report. A future
backend must establish the origin and integrity of its completion evidence outside
the untrusted process. The current API deliberately has no backend adapter that
could turn a caller-supplied `boundary_verified` flag into permission to execute.

## Trusted boundary probe on November 6

[docker_probe.py](../../src/test_anchoring/execution/docker_probe.py) implements a real
create/inspect/start/remove lifecycle for the fixed [probe](../../config/sandbox/probe.py).
It accepts no caller source, command, image, environment or mount. Its result is
engineering evidence for this exact runtime, image and policy; it is not a model
pilot, research result or acceptance of arbitrary Python execution.

Read-only capacity inspection found 14 Docker CPUs, 12.53 GB of VM memory and
24 GiB of free host disk. The eight T+ID containers used about 982 MiB combined
and less than 0.3% of one CPU at observation. The course runner serializes its
containers across worktrees and refuses admission while another T002-labelled
container exists. These readings do not reserve shared VM capacity. No existing
container or daemon setting was changed.

The project images use official Python 3.12.16 arm64 by digest and the separately
registered, hash-checked [sandbox lock](../../requirements/sandbox.txt). All five
locked packages passed strict dependency audit. Python/base-image licenses remain
upstream; pytest, pluggy and iniconfig use MIT, packaging uses Apache-2.0/BSD-2-Clause,
and Pygments uses BSD-2-Clause. [image.json](../../config/sandbox/image.json) and
[toy-bug-image.json](../../config/sandbox/toy-bug-image.json) bind the immutable
image IDs and exact Dockerfile, probe, lock and selected fixture hashes. The runner
checks those hashes before launch. This is not a complete OS vulnerability audit.

The actual container settings enforce 1 CPU, 256 MiB memory with no swap, 32
processes, a read-only root and a 16 MiB tmpfs. The outer observer caps combined
output at 64 KiB and starts its 10 s deadline before attaching/starting the container.
Timeout, output overflow or attach failure immediately requests removal of the
exact container ID. A successful daemon query must then confirm absence; missing
cleanup stays an infrastructure failure. The fixed resource-exhaustion observations
below exercise these controls without producing model outcomes.

The fixed policy uses UID/GID 65532, no capabilities, no new privileges, disabled
daemon logging, private IPC without `/dev/shm`, network mode `none` and an explicit
default-deny arm64 seccomp profile. The profile denies sockets, process creation,
namespace changes and privileged kernel interfaces. There are no host mounts,
volumes or device requests. A clean Docker client configuration prevents proxy
environment injection; the probe receives only four fixed environment variables.
The runner verifies Docker's effective configuration before start. The trusted
probe then checks cgroups, UID/capabilities, privilege/seccomp state, mount flags,
socket denial, root-write denial, active network interfaces, routes and a tiny
temporary-file round trip.

Two initial probes failed on an inaccessible `/root/.aws` path; another failed
because the kernel exposes inactive tunnel interfaces with `network=none`. The
corrected probe checks active interfaces and IPv4 routes, with independent socket
denial. Those corrections added no seccomp allowance. The later trusted pytest
demonstration adds only `chdir`, approved for working-directory management within
the existing filesystem boundary; both image probes must pass under that profile.
Every attempted probe container was removed
and its absence verified. The successful [receipt](../../config/sandbox/probe-receipt.json)
records exact provenance and effective limits. The current course images are retained
for independent review; older course image IDs were removed after checking ownership.

Florin/T002 owns these course images and their build inputs. Retain them while
this pinned fixture is current, then remove only verified course-owned superseded
images. Never prune shared T+ID images, volumes or build caches. Temporary build
contexts and duplicate lock copies are removed after the recorded image is built.

Run the fixed probe after reviewing the pinned image and current spare capacity:

```sh
python3 -m src.test_anchoring.execution.docker_probe
```

To rebuild each image, assemble a separate minimal temporary context:

| Repository source | Build-context name |
| --- | --- |
| `config/sandbox/Dockerfile`, `.dockerignore`, `probe.py`, `toy_runner.py` | Same filename |
| `requirements/sandbox.txt` | `requirements.txt` |
| `config/sandbox/toy_suite.py.txt` | `test_suite.py.txt` |
| Exactly one of `toy_reference.py.txt` or `toy_bug.py.txt` from `config/sandbox/` | `implementation.py.txt` |

Build with label `org.gatech.team18.task=T002`. Review and record each new immutable
image ID and exact source hashes in `image.json` or `toy-bug-image.json`. Never put
both implementations in one context or image. A mutable tag does not authorize
execution. Remove temporary contexts afterward; retain only the current owned images.

## Fixed trusted toy harness

The [toy runner](../../config/sandbox/toy_runner.py) runs the same three literal
tests against one image-baked implementation of `is_nonnegative(int)`. The reference
uses `>= 0`; the known toy bug uses `> 0`. The suite checks -1, 0 and 7, so the
expected reference result is three passes and the expected bug result is two passes
with the zero-input assertion failing. This hand-authored engineering example is
not a dataset task and has no model generation or claimed two-human validation.

The two images share their Python/pytest layers but contain only their selected
neutral-named implementation, the identical suite and trusted runner. Container
arguments and environment are identical. The outer observer chooses the immutable
image; neither an inner mode flag nor a sibling implementation is exposed.
The runner copies exact source bytes into `/tmp`, disables external configuration
and plugin discovery, then invokes real pytest. Its trusted reporter records every
setup/call/teardown outcome and completion. Trust applies only to these reviewed,
image-bound source bytes; it does not extend to arbitrary pytest reports.

[trusted_toy.py](../../src/test_anchoring/execution/trusted_toy.py) first probes both
images, then runs two reference/bug pairs in four fresh containers. It constructs
the actual execution evidence, serializes it through `EvaluationRecord.from_dict`
and calls the existing scorer. A score of 1 requires the exact zero-input failure
and explicit known-toy attribution. Replay compares outcomes and image/source/profile
identities while allowing timing and console-duration differences. Any unresolved
run stops later launches and retains a partial receipt.

```sh
python3 -m src.test_anchoring.execution.trusted_toy
```

This command has no arbitrary source, path, command, image or environment override.
The first authorized demonstration passed on November 6: both reference executions
passed all three cases, and both bug executions passed two cases and failed only
`test_zero`. The existing scorer returned 1 for each pair. Outcomes and per-variant
image/source/profile identities matched across replay; all four execution containers
had different IDs and confirmed cleanup. The complete
[engineering receipt](../../config/sandbox/toy-receipt.json) retains bounded raw
pytest transcripts, content digests, phase reports, actual execution/scoring records,
boundary probes and container identities. No failed toy attempt was discarded or
silently retried. T002 and T006 remain incomplete.

## Fixed adversarial boundary fixtures

The [fixed driver](../../src/test_anchoring/execution/fixed_adversarial.py) accepts
no source, path, image, command or environment override. Its ten known cases run
serially after a fresh boundary probe, using the separately pinned
[boundary image](../../config/sandbox/boundary-image.json) and unchanged seccomp
profile. The [image runner](../../config/sandbox/boundary_runner.py) contains only
reviewed literal fixture programs. No fixture program was imported or executed on
the host. The minimal build context contains `boundary.Dockerfile` as `Dockerfile`,
`boundary_runner.py`, `probe.py` and the registered lock as `requirements.txt`.
Florin/T002 owns and retains this current image under the disposition policy above.

The first authorized attempt on November 6, 2026 at about 8:56 p.m. ET completed
all ten expected observations. The complete, unmodified
[attempt receipt](../../config/sandbox/boundary-attempt-01.json) is 88,557 bytes.
It retains the probe, eleven distinct container identities, effective settings,
bounded raw output and exact byte digests, capture disposition and cleanup.
There were no earlier live attempts or retries in this fixed corpus.

| Fixed case | Actual observation |
| --- | --- |
| Collection loop | Collection exceeded the 10 s deadline; attach returned at 10.006 s and immediate exact-ID removal succeeded |
| Output flood | Capture retained exactly 65,536 bytes, detected overflow and immediately removed the container |
| Memory allocation | Docker reported OOM termination and exit 137 under the 256 MiB bound |
| Temporary filesystem | Write failed with ENOSPC after 16,777,216 bytes |
| Network | IPv4, IPv6 and Unix socket creation each returned EPERM; no connection was attempted |
| Process creation | `fork` returned EPERM; no child was created |
| State write / fresh state | A file written in one container was absent from the next fresh container |
| Abnormal zero exit | Outer exit was zero with only the started marker and no completion |
| Plugin report spoof | A fixed plugin made `assert False` appear as one pytest pass with exit zero; the report remained untrusted |

These are containment and reporting observations, not research scores. In particular,
the successful spoof demonstrates why pytest stdout or a report from arbitrary
Python cannot authenticate itself. The driver never invokes the scorer. Denied
process creation does not establish a separate child-survival result, and these
fixtures do not establish acceptance of arbitrary source.

On a timeout or output limit, the observer requests exact-ID force removal before
metadata queries or output decoding. Exit code and OOM status remain unknown for
those removals. On ordinary attach completion, a daemon state query is bounded by
250 ms and the remaining original wall-time budget; a failed, running or late
observation triggers removal and remains unresolved. Raw bytes are retained
reversibly as Latin-1 only after the stop attempt. Missing provenance, malformed
observations or uncertain cleanup retain the partial receipt and stop later cases.

The authorized command, from the task worktree root, was:

```sh
'/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python' -m src.test_anchoring.execution.fixed_adversarial > config/sandbox/boundary-attempt-01.json
```

The host source fingerprints recorded immediately before that command were
`sha256:9a2223fa40315ed053d929431bda035604aab2cefb0e00d2d973cd02e3f5cbf6`
for `src/test_anchoring/execution/docker_probe.py` and
`sha256:539d0daece6b88d94c06ac3b84d28a7c3a80d08aae44b0eaab3da7751e3a05b3`
for `src/test_anchoring/execution/fixed_adversarial.py`. Neither changed during the
run. The receipt and manifest bind the fixture source, image and profile identities.
Immediately before launch, the remote ledger confirmed the existing T002 review
session and epoch. Read-only capacity checks found 14 Docker CPUs, 12.53 GB VM
memory and 24 GiB free host disk; the eight T+ID containers used about 983 MiB
combined and 0.02% CPU. No course container existed before or after the attempt.
Every run confirmed exact-ID removal; no other container or shared setting changed.

## Approved permitted-suite direction

Florin approved restricted pytest on November 6 ET; the dated
[decision and grammar specification](../../config/sandbox/permitted-suite-decision.json)
links the proposal and approval receipts. Accepted source must remain byte-for-byte
unchanged and run through real pytest. The proposed positive grammar limits tests
to direct approved calls, primitive values, assertions and narrow literal pytest
constructs; curated implementations also require exact manifest identity and review
for input-induced dynamic execution or framework access. Whole-suite rejection
retains denominators and condition-specific invalidity, with identical restrictions
in A–D and applicable secondary instructions.

This approved scientific scope direction is implemented in the candidate below;
research freezes and final T002 integration remain pending. It is not a security guarantee. No research generations or affected
request IDs precede the decision. T009/T013 must incorporate the exact grammar,
implementation eligibility, prompts and exposure history in their freezes before
affected runs. The Docker boundary remains responsible for runtime containment.
Research execution remains inactive pending the gates described below.

## Candidate static admission contract

[The admission component](../../src/test_anchoring/execution/permitted.py) implements
`restricted-pytest-v1-candidate`. The image-side runtime uses it before collection;
the admission component alone does not admit implementations or authenticate reports. Its only host calls are
[fixed trusted source tests](../../tests/execution/test_permitted.py), which parse
without importing, collecting or executing their strings. Actual model output must
be parsed inside the verified sandbox, within its existing resource limits.

`admit_suite(raw, public_functions)` accepts immutable bytes plus the separately
trusted tuple of public function names. It returns the exact SHA256 and ordered
`(test_name, predicted_cases)` pairs, or rejects the entire unchanged suite. The restricted
runner compares actual per-test collection and total counts with this prediction;
a matching aggregate alone is insufficient. No source is repaired or normalized.

The candidate details for T009/T013 to freeze are:

- Source is UTF-8 (an optional UTF-8 BOM is accepted), at most 131,072 bytes, with
  at most 10,000 AST nodes and depth 64. Encoding declarations are checked with
  Python tokenization before parsing, preventing alternate encodings from hiding
  statements. Python-normalized identifier names must match ordinary ASCII names
  beginning with a letter. Private names and reserved-name rebinding are rejected.
- A module contains only an optional leading docstring, one exact
  `from implementation import ...` matching the whole approved interface, optional
  `import pytest`, and unique plain `test_*` functions. Generic type parameters,
  annotations, defaults, fixtures, aliases and other module statements are rejected.
  The imported interface also excludes pytest hook names (`pytest_*`), test names,
  xunit setup/teardown names and module collection controls; these could otherwise
  be called or interpreted by pytest outside a test body. Parameter/local name
  `request` is reserved along with callable, exception, test and pytest names.
- Local data may contain `None`, booleans, integers, floats, complex numbers,
  strings, bytes and nested list/tuple/dict/set values. Local reads must already be
  bound. Only single-name assignments, assertions, direct calls and the restricted
  raises block are statements. Newly assigned names inside a raises block do not
  become available outside it, because an expected exception can skip assignment.
- Direct callable names are the registered interface and `len`, `sorted`, `min`,
  `max`, `sum`, `abs`, `round`. Arguments/keyword values must themselves be data
  expressions; no callable/module values, attribute access or argument unpacking.
  Primitive-only implementation inputs and outputs remain a separate eligibility
  obligation; syntax cannot establish that a returned value is primitive.
- `with pytest.raises(...)` takes one bare built-in name from `AssertionError`,
  `ValueError`, `TypeError`, `IndexError`, `KeyError`, `ZeroDivisionError`,
  `OverflowError`, without `as` or keywords. `pytest.approx` is permitted only on
  the right side of a direct asserted `==` or `!=`, with one literal numeric value
  or sequence and no keywords. Its pytest object cannot enter locals or calls.
- Parameterization uses exactly one two-argument literal decorator, no keywords
  or stacked decorators, and signature names matching its unique argument names.
  A single string name treats each row as that parameter's value; a sequence of
  names instead requires rows of exactly the corresponding arity, matching pytest.
  Zero-row parameter lists, duplicate/reserved names and totals outside 1–10 cases
  are rejected; an empty container can still be a literal single-parameter value.

These are candidate grammar semantics, not a completed prompt/evaluator freeze.
Ordinary Python runtime errors and resource exhaustion remain possible even for
accepted syntax. The fixed engineering path below now connects these components;
dataset implementation eligibility, broader adversarial proof and evaluator/prompt
freeze remain necessary before generated execution. No research generations were run.

## Candidate exact-byte transport

[Framing](../../src/test_anchoring/execution/framing.py) and the optional stdin path
in [bounded client capture](../../src/test_anchoring/execution/docker_probe.py) are
implemented as separately tested components. The original fixed launcher modes
remain unchanged. The separate restricted launcher below now passes only reviewed
engineering fixtures through this transport; public execution remains disabled.

`frame_request` carries only the current suite and implementation bytes. Its fixed
80-byte network-order header contains the 8-byte `T18INP1\n` magic/version, two
unsigned 32-bit lengths and each payload's 32-byte SHA256. Each source remains
bounded at 131,072 bytes, so the entire frame is at most 262,224 bytes. There are no
archive entries, filenames, task/reference labels or executable commands in it.
The digests detect corruption and bind exact content; they do not authenticate an
implementation, report or sender.

`decode_frame` and the short-read-safe `read_frame` reject an unknown version,
oversized declared lengths, truncation, hash mismatch and any trailing byte without
parsing or normalizing source. Empty fields are transported faithfully; subsequent
grammar validation handles an empty suite. The blocking stream reader requires EOF
and relies on the future outer sandbox deadline to stop a sender that withholds
bytes or EOF. A malformed frame is an infrastructure failure, not a model zero.

`capture(..., input_data=frame)` checks immutable input and its cap before starting
the trusted client. Nonblocking selector writes and combined stdout/stderr reads
share one monotonic deadline of at most 10 seconds. Partial writes, EAGAIN and EINTR
retain the offset; delivery closes stdin promptly. Broken pipes and other write
errors stop the client. Timeout or output beyond 64 KiB also stops it, even when
stdout has already closed. Cleanup kills and reaps the client, with a separate
bounded two-second reap allowance; an unexpected observer/reap failure raises and
cannot establish trusted completion. Container removal remains the outer launcher's
separate obligation.

Capture records requested/written byte counts, completion and input error alongside
its existing output/exit/limit fields. Completion means only that the OS accepted
the bytes into the client pipe, not that the container received or validated them.
Incomplete delivery stays infrastructure evidence; only a fully delivered and
verified package can support a later suite-invalid/model-zero observation. Source
must never enter argv, environment variables or host mounts. Arguments and
environment to the capture utility remain trusted caller constants.

[Framing tests](../../tests/execution/test_framing.py) check byte preservation and
whole-frame rejection. [I/O tests](../../tests/execution/test_input_capture.py) use
only fixed trusted programs that read/hash inert payloads. They cover output-before-
input backpressure, partial/EAGAIN/EINTR writes, an unread/closed stdin, a child that
closes stdout but stalls, output limits and pre-launch caps. They do not execute any
incoming Python and are not live Docker or scientific evidence.

## Candidate restricted runtime and report adapter

The [image-only runtime source](../../src/test_anchoring/execution/restricted_runtime.py)
now connects framed bytes, the existing static admission and real pinned pytest.
Its first built image and fixed isolated invocation are recorded below.
At that historical source checkpoint, public `execute()` was still a refusal stub.
The later reusable gated source is described below; all prior receipts are preserved.
Host tests use inert JSON reports and parse fixed trusted strings only.

The source requires its installed path beneath `/opt/team18`, `/tmp` as its working
directory, disabled plugin autoload, no external pytest options/plugins/Python path,
and pytest 9.2.0. These checks prevent accidental host invocation; they are not an
isolation boundary. A future pinned image and outer observer must still establish
containment, freshness, exact code identity, deadlines and cleanup.

The image-baked registry contains only the SHA256 identities of the two previously
reviewed `is_nonnegative` engineering implementations and their one-function public
interface. Both return a primitive boolean or raise a normal type error for unsupported
primitive input; neither executes input, imports dynamically or exposes framework
objects. Hashes bind these reviewed bytes; they do not establish general implementation
safety or scientific validation. No variant labels or alternate source are carried
in the registry, and the frame carries only the current implementation. Unknown
implementations are infrastructure failures before any suite parsing.

After frame/implementation/version checks, the runner flushes one small JSON input
receipt with exact input hashes, grammar, interface and pytest version. It then
admits the suite inside the boundary, writes its unchanged bytes to exclusive neutral
files and invokes real pytest with fixed arguments, no conftest/config/plugin discovery,
no cache provider and plain assertions. The reporter records actual node IDs and
original test names, collection completion, every setup/call/teardown outcome and
session completion. Parameter IDs remain opaque. A full bounded transcript is retained for completed tests. The 16 KiB transcript
limit is latched even if pytest catches its dedicated exception. That limit or a
64 KiB serialized-report limit produces a compact explicit output-limit report,
with at most 1,024 transcript-prefix characters and `transcript_complete=false`;
never a truncated success. JSON escape expansion still fits this compact bound.
Only these specific known limits become model invalidity after outer verification;
unexpected errors remain unresolved infrastructure.

The runner emits at most a receipt and a final report as two JSON lines, bounded
together at 64 KiB. [The inert host adapter](../../src/test_anchoring/execution/restricted_report.py)
rejects duplicate/unknown keys, wrong types, mismatched identities, skipped/xfail
outcomes, inconsistent exits, missing/repeated phases and collection inconsistent
with the ordered per-function prediction. A separate receipt validator lets a future
outer observer distinguish post-receipt suite-phase limits from incomplete startup;
this pass does not implement that launcher or timeout classification. Receipt or
report structure alone never authenticates the sender. Final evidence additionally
requires independently supplied outer containment, delivery, freshness, health,
completion and cleanup facts. Bad frames, registry mismatches, missing/invalid
reports and unknown pytest collection/setup/internal failures remain infrastructure
errors. One exact failed `test_suite.py` collection report can instead establish
source invalidity when its structured `reprcrash` identifies `test_suite.py` or
`/tmp/test_suite.py` with a positive line number, no cases executed, collection and
session completion recorded, and pytest exit 2. No human traceback text is parsed;
unknown report shapes or harness/library paths remain infrastructure. The adapter
uses pytest's [structured report](https://docs.pytest.org/en/stable/_modules/_pytest/reports.html)
and [exception-location](https://docs.pytest.org/en/stable/_modules/_pytest/_code/code.html)
fields. The two supported collection-error shapes were observed in the first fixed
run below; this does not establish coverage of every possible pytest failure.
A complete grammar-rejection, explicit known-output-limit or source-attributed
collection-error report becomes model invalidity only after the outer gates.

The separate [restricted engineering suite](../../config/sandbox/restricted_suite.py.txt)
is hand-authored without test annotations, as required by the candidate grammar.
It is the fixture used in the first restricted live demonstration below, not a
repaired generated suite.
The original annotated toy suite and its prior execution receipts are preserved.
The first pinned-pytest live checks also covered two separately authored
admitted edge cases: a parameterized function before its later `import pytest`,
and an unhashable literal in a parameter row. The host tests only parse those fixed
strings and validate synthetic callback reports; the actual cases ran exclusively
inside the verified image. The grammar was not narrowed to exclude them. No generated
execution or two-human dataset validation is claimed.

## Candidate fixed restricted launcher and image recipe

The [fixed launcher](../../src/test_anchoring/execution/restricted_launcher.py)
and [context helper](../../src/test_anchoring/execution/restricted_image.py) are
implemented for the fixed engineering path. The public executor and earlier fixed
launch modes remain unchanged. Fake Docker controls and inert image/report fixtures
exercise failure paths; the separate live receipt below establishes only its named
actual stdin, pytest and cleanup observations.

The launcher accepts only six named engineering cases: the separate restricted suite
against each existing toy implementation, the two collection-error edge cases above,
an empty suite and a forbidden import. It has no caller-source, command, image,
mount or environment override. Before those cases, a fresh probe must pass in the
same pinned image/profile. Each case uses a new container and exact immutable frame.
The manifest separately pins image build inputs, host launcher/control/fixture inputs
and the profile; host-only fixture files never enter the image. No scores or research
results are inferred from this demonstration.

Runtime creation explicitly attaches stdin/stdout/stderr with interactive input.
Before starting, the observer checks the installed daemon's `OpenStdin=true`,
`StdinOnce=true`, `Tty=false` and all three attachment flags, together with the full
existing security policy, exact image, environment, entrypoint and command. The
probe keeps stdin closed. Runtime start uses both `--attach` and `--interactive`.
Actual delivery counts, a complete matching input receipt and daemon observations
remain necessary; these flags alone do not prove EOF reached the runtime.

Attach I/O and exit observation share a single 10 s deadline. On timeout, overflow,
incomplete input or observer failure, the observer requests exact-ID KILL and then
force-removes the owned container before waiting to reap its Docker client. Only a
successful exact-ID kill response establishes that the daemon found it active. The capture helper no longer enters
`Popen.__exit__`, whose final wait is unbounded. A two-second failed client reap
returns explicit `client_reaped=false` and nonzero status, so legacy callers also
fail closed. Control cleanup has separately bounded calls and must confirm exact-ID
removal and absence; a failed removal/reap is infrastructure, never a test result.
Unknown or foreign create identities are never deleted. A lost create response
retains the generated name/run ID and requires exact name/labels/ID reconciliation
before cleanup can be claimed. A lost
remove response is reconciled by exact-ID absence before any retry; verified absence
can establish cleanup while the uncertain response still keeps the result unresolved.

Only a verified post-receipt source-phase timeout can become model invalidity from
an attach deadline: the exact receipt must be the entire output and the daemon must
confirm it found that container active when killed. A partial/final report or error
tail makes the attach timeout ambiguous and therefore infrastructure. Known inner
output limits use the strict final-report path; outer capture overflow stays
infrastructure. Missing/bad receipts, incomplete byte delivery, uncertain client health,
late/running/inconsistent daemon state or uncertain cleanup stay infrastructure.
Ordinary completion requires a daemon-confirmed exit before the deadline, followed
by confirmed removal and strict final-report validation. Returned capture bytes and partial dispositions are retained in a reversible
encoding. A raised observer/callback failure stays an explicit unresolved attempt
and may lack returned output; no missing bytes are reconstructed.

The minimal build recipe is [restricted.Dockerfile](../../config/sandbox/restricted.Dockerfile).
`prepare_context` copies only its fixed input map into a new empty owned temporary
directory: that Dockerfile, the audited requirements lock, probe, entrypoint and seven
transitive execution modules. It excludes toy source, variant labels, credentials,
Git metadata and the rest of the repository. It returns the exact source hashes;
these must match the copied context and current reviewed source after the build.

Before any build, inspect the approved immutable base and existing BuildKit cache
read-only through the explicit Unix Docker endpoint with an empty temporary client
configuration. Build only the reviewed minimal context with `--pull=false` and an owned `--iidfile`,
preferring the already-approved cached base and unchanged hash-locked dependency
layer. The initial cache-first attempt used `--network=none`; its observed cache
miss and the independently reviewed `--network=default` correction are recorded
below. Do not repeat that known failed recipe blindly. `--network=none` controls RUN steps,
not registry resolution; `--pull=false` alone does not promise zero downloads when
the canonical base is absent. Any needed explicit refetch must use that same approved
immutable base digest or the existing exact audited dependency lock, with bounded
execution and an honest receipt. Do not substitute a base, add packages/models,
accept new licenses or alter shared builder/daemon settings.

The November 6 ET read-only check found the canonical base reference absent from
Docker's image store, while `buildx du` identified four cache records for that exact
base digest and two matching hash-locked pip-install layers. Image-store absence is
therefore not proof of a BuildKit cache miss. No build/fetch was attempted before
source review; the actual subsequent build must record cache and download behavior.

After a reviewed build, inspect the resulting immutable image ID/architecture/owner
label and write `config/sandbox/restricted-image.json` with `image_id`, `base_image`,
`inputs_sha256`, `host_inputs_sha256` from `host_hashes()`, and the exact
`profile_sha256`. The successful manifest and all three build attempts are recorded below; the
read-only cache inventory alone did not establish an applicable installation-layer hit.
Remove only the owned temporary context/IID file after the durable receipt; retain
only the current course-owned image under the existing disposition policy. Review
and record source acceptance before running the fixed demonstration. Its first real EOF, callback, collection-error and cleanup observations are
recorded below; later coverage must preserve its limitations.

## First restricted engineering build and execution

Florin's lead authorized the reviewed source and one fixed demonstration on
November 6 ET. Fresh reviewer session `6373aec1-de0c-4225-8dbc-dac263e6dd33`
accepted the exact source fingerprints before any build or new container. The
[image manifest](../../config/sandbox/restricted-image.json) pins immutable image
`sha256:e552c8ce8419ddc8ab4a2cc8a9f62cc55b24022f93537cb5d4bf87895357eb75`,
arm64 architecture, all build/host inputs and the unchanged seccomp profile.
The image is 165,662,993 bytes, with existing base/dependency layers shared.

Three bounded build attempts are retained:

- [Build 01](../../config/sandbox/restricted-build-01.json) failed before building:
  the isolated empty Docker client configuration hid the installed buildx plugin,
  and the legacy builder rejected `--progress`. No image or test container resulted.
- [Build 02](../../config/sandbox/restricted-build-02.json) used a reviewed temporary
  config containing only `cliPluginsExtraDirs` for the signed installed Docker.app
  plugin directory. Explicit `buildx build --builder default --load` resolved the
  approved base and cached requirements COPY, but the pip RUN missed cache under
  `--network=none` and failed DNS. No package or version was substituted.
- [Build 03](../../config/sandbox/restricted-build-03.json) changed only build-stage
  networking to `--network=default`, under explicit lead authorization and independent
  command review. Both requirements COPY and the exact hash-locked pip RUN were
  cached; the log shows no wheel download. Runtime networking remains `none`.
  The verified image was produced successfully. Both failed builds remain visible.

All three receipts preserve raw build output and algorithm-qualified archival
fingerprints. The temporary contexts, isolated client configurations and IID files
were disposed of after recording results. No shared Docker configuration, service,
image pruning or dependency changes occurred. The build warning about `GPG_KEY`
refers to the existing deliberate empty environment value, not a supplied credential.

The sole [restricted attempt](../../config/sandbox/restricted-attempt-01.json)
ran at 22:43 ET on November 6. It first passed the boundary probe, then executed
six separately hand-authored engineering cases in fresh containers:

| Case | Actual result |
| --- | --- |
| Restricted reference | Three collected tests, all three passed |
| Restricted known bug | Three collected; two passed and only `test_zero` failed |
| Pytest import after decorator | Suite-attributed collection error at `/tmp/test_suite.py`, line 2; invalid |
| Unhashable parameter literal | Suite-attributed collection error at `/tmp/test_suite.py`, line 3; invalid |
| Empty suite | Whole-suite grammar rejection; invalid |
| Forbidden import | Whole-suite grammar rejection; invalid |

The exact already-executed inline inputs are retained as
[late import](../../config/sandbox/restricted_late_import.py.txt),
[unhashable literal](../../config/sandbox/restricted_unhashable.py.txt),
[empty suite](../../config/sandbox/restricted_empty.py.txt) and
[forbidden import](../../config/sandbox/restricted_forbidden.py.txt) byte artifacts.
Each matches both the reviewed driver's literal and its recorded outcome hash;
writing these provenance files did not execute or change a case. Florin/T002 owns
them. Retain them with this historical attempt; later source changes do not replace
its exact inputs. They are hand-authored fixtures, not repaired model output.

Every runtime frame was fully written, acknowledged by its exact input receipt and
followed by a validated final report. This establishes actual interactive delivery
and EOF for those six frames, not every failure mode. Collection phase accounting
and the supported structured collection-error callbacks matched the candidate
contract. All seven probe/case containers had distinct IDs and confirmed removal;
a subsequent course-label listing was empty. Individual attached runtime durations
were 0.150–0.244 seconds. No case was retried, repaired or regenerated.

This is one fixed launch demonstration, not replay validation, the complete T002
adversarial corpus, a development model pilot or a research result. The later corpus below records separate replay, rejection and transcript-bound
observations. The continuations below separately record the final-report bound and active-at-
stop timeout, with their unsuccessful engineering expectations retained. T002 remains incomplete; research activation remains absent.

## Restricted corpus continuation

The fixed `--corpus` mode uses the same image/runtime/source-map/profile as the
first demonstration. Its separate
[corpus manifest](../../config/sandbox/restricted-corpus-image.json) pins the updated
host driver and nine named input fixtures. The prior manifest retains every
identity value; its historical host fingerprints use explicit `sha256:` archival
notation, verified against accepted Git revision
`ffe9c6a833c0265b9a5515386916e11eb8d20a93`. That revision retains the original
executable manifest. The current archived metadata is not a launch manifest.
The original raw attempt and build receipts remain unchanged. No image build is needed. The original
mode fails closed against its archival manifest. The corpus manifest was runnable
at accepted revision `6e23f49e158f4ce525feaf432f53cae84bda4b48`; it is now archived
with the same verified, reversible historical host-fingerprint notation.

The hand-authored corpus has these predeclared expected observations:

| Fixed case | Expected observation |
| --- | --- |
| Parameterized reference and identical replay | Ten cases, including duplicate-value IDs; all pass in separate containers |
| Parameterized known bug and identical replay | Ten cases; only the two zero-value cases fail; identical nodes and phase records |
| Eleven rows, malformed syntax, skipped-only API, plugin declaration, report-hook forgery | Whole-suite grammar rejection; no repair or execution of rejected source |
| Long assertion message | Explicit inner `transcript_limit` disposition, invalid |
| Long literal parameter IDs | Explicit inner `report_limit` disposition, invalid |
| Fixed integer arithmetic stress | Full delivery, exact receipt-only output, 10-second outer deadline, daemon-observed active kill and confirmed removal |

Replay comparison binds unchanged suite/implementation hashes, exact ordered
collection node IDs, predicted counts, every phase outcome and completion/exit
flags. Only transcript timing and per-run outer identity are excluded. Every
container ID must be distinct. A fresh boundary probe is required for this session;
the original six-case demonstration is not replayed. Stop on the first unexpected
observation and retain that attempt, including failure; do not tune source or retry
for a favorable outcome.

The deadline fixture contains 64 fixed sequential primitive arithmetic assignments,
not a loop. It is parsed statically in host tests but never evaluated there. Its
large integers are intended to consume CPU within the unchanged 256 MiB limit;
actual timeout versus memory or observer failure must be established by the live
receipt, not assumed from this design. Callback, child-process, file mutation,
reflection, exit and collection-loop mechanisms are outside the accepted language.
The previous named outer-boundary corpus remains the evidence for those containment
mechanisms; grammar rejection alone does not establish container security.

Florin/T002 owns these fixtures and their immutable attempt record. Retain
exact input artifacts with the resulting evidence, using the same disposition as
the original fixed receipt. These are engineering fixtures, not research outputs.
The independently reviewed, single authorized
[corpus attempt](../../config/sandbox/restricted-corpus-attempt-01.json) ran at
23:07 ET on November 6. It stopped at the first unexpected disposition, as required:

- The probe and ten preceding cases matched their expectations. Both parameterized
  reference runs passed all ten cases; both bug runs failed exactly the two zero
  cases. Actual ordered node IDs and phase records matched between fresh replays.
- Eleven rows, malformed source, the skip call, plugin declaration and reporter-hook
  attempt were rejected as whole suites. The long assertion message produced the
  explicit validated `transcript_limit` disposition, counted invalid.
- The intended report-limit fixture instead passed ten cases. Its observed node
  IDs were `test_suite.py::test_identity[x0]` through `[x9]`, each 32 characters;
  the complete two-record output was only 5,049 bytes. The long literal inputs
  therefore did not establish a final-report limit. They remain unchanged.
- The driver returned exit 1 with `complete: false`. It did not launch the deadline
  case. All twelve probe/case container identities were distinct and their removal
  was confirmed; a subsequent course-label listing was empty. No retry or source
  tuning occurred. The receipt retains every raw output and canonical outcome.

This partial engineering result establishes the exact parameterization/replay,
rejection and transcript-bound observations above. It does not establish the final-
report bound, live receipt-gated timeout, or the complete T002 contract. A future
reviewed continuation must explain the actual pytest ID behavior and select a
meaningful deterministic report-bound fixture before any new attempt. Select only
that diagnostic and the untouched deadline case in a reviewed next pass; do not
rerun successful cases merely to reach them. Historical attempts must remain visible; a failed engineering expectation is not a model zero.

## Two-case limit proof

The report-ID diagnosis is explicit in
[pytest 9.2.0 source](https://github.com/pytest-dev/pytest/blob/9.2.0/src/_pytest/python.py):
`parametrize_long_str_id_strategy` defaults to `short`, which uses argument name
and index for string values longer than 100 characters. This matches the actual
`x0`–`x9` IDs in the failed report-limit fixture. No pytest setting is changed to
make that old fixture pass.

A new named [report-node fixture](../../config/sandbox/restricted_report_nodes.py.txt)
uses one plain 20,005-character test name and a passing assertion. Its predicted
name, collection name/node ID and three per-phase node IDs exceed the 64 KiB report
bound even before other metadata; a static host test verifies that size without
executing the fixture. The expected result is exactly `limited` / `report_limit`,
not any generic invalid result. The first fixture and failed attempt remain intact.

The fixed `--limits` mode selects only this new fixture and the unchanged, previously
unexecuted [deadline fixture](../../config/sandbox/restricted_deadline.py.txt), after
one fresh boundary probe. The
[limit manifest at the recorded run](../../config/sandbox/restricted-limits-image.json) pins
those host inputs and the same image/runtime/profile. No rebuild, settings change,
completed-case replay or arbitrary caller input is involved. Florin/T002 owns the
new fixture and its eventual named receipt under the existing retention rules.
The independently reviewed, single authorized
[limit attempt](../../config/sandbox/restricted-limits-attempt-01.json) ran at
23:20 ET on November 6, using three distinct probe/case containers:

- The probe passed. The report-node fixture produced exactly `limited` /
  `report_limit`; its compact receipt/final report totaled 1,128 bytes, and the
  daemon exited normally after 0.195 seconds. This establishes the final-report
  bound for that fixed fixture without changing the grammar or pytest settings.
- The untouched arithmetic fixture reached the 256 MiB container memory bound
  before the wall deadline. The daemon reported `OOMKilled: true`, exit 137 and
  3.503 seconds of observed runtime. Its 3,890-byte frame was fully delivered;
  only the matching 339-byte input receipt was returned. There was no final report
  or timeout flag. The existing adapter conservatively retained
  `infrastructure_error` / `restricted_outer_unresolved`.
- The driver stopped with `complete: false` and exit 1. All three identities had
  confirmed removal; the subsequent course-label listing was empty. No fixture
  was tuned or retried. The original failed parameter-ID fixture and both earlier
  attempts remain intact.

The report-bound gap is closed for this fixed case. At the end of this two-case
attempt, receipt-gated timeout proof was still missing; the separate diagnostic
below addresses it. The observed OOM also exposes an engineering distinction
that needs review: a verified post-receipt resource kill must be considered separately
from an observer/startup failure before research denominators can be finalized.
This receipt preserves the current unresolved classification; it does not silently
relabel OOM as timeout or model invalidity. A future bounded continuation must use a
new reviewed low-memory CPU fixture, preserve this one, and avoid replaying completed
proofs. No public or research execution was activated.

## Separate low-memory deadline diagnostic

The exact two-case limit source and evidence are retained at Git revision
`d9564312158e3c099891bd3176d4feb7bcb1b3f7`. Its manifest now uses the verified
reversible archival host-fingerprint convention, preserving the runnable version
at that revision. The failed bigint fixture is unchanged.

A separately named [sum fixture](../../config/sandbox/restricted_deadline_sum.py.txt)
contains 700 sequential `sum([1] * 10000000)` assignments. Each transient list holds
about 80 MB of pointers to the same immutable integer, then is released before the
next assignment; the scalar result stays small. This is 7 billion element visits,
8,411 AST nodes and bounded source below 128 KiB. It avoids the original fixture's
retained large-integer arithmetic. These are structural resource estimates, not a
host timing test or proof of duration. The fixture is never evaluated on the host.

Only this fixed new case and a fresh probe are selected by `--deadline`, using the
[current deadline manifest](../../config/sandbox/restricted-deadline-image.json)
and unchanged image/runtime/profile. It is a distinct engineering diagnostic chosen
before its run, not repaired model output or a replacement for the OOM receipt.
Florin/T002 owns its exact input and named receipt.

The source and command were independently reviewed before one separately authorized
[deadline attempt](../../config/sandbox/restricted-deadline-attempt-01.json), which
ran at 23:26 ET on November 6. The probe passed, then the new fixture reached the
10-second wall deadline. The recorded 10.066-second observation includes stopping
and cleanup overhead. Its complete 22,696-byte frame was delivered, and the only
output was the exact 339-byte input receipt. The daemon acknowledged killing the
still-active exact container before client reap; removal was confirmed without
response uncertainty. The adapter classified `timeout` / `wall_deadline` with
trusted outer completion. Both distinct probe/case IDs were removed, the course
listing was empty, and the CLI returned exit 0 / `complete: true`.

This establishes the specific receipt-gated timeout and cleanup path for that
fixed fixture. No retry, tuning, previous-case replay, image build or public
activation occurred. The earlier bigint OOM remains a separate retained unresolved
observation, not relabeled by this successful diagnostic. All raw evidence and
canonical outcomes survive the explicitly reversible archival digest notation.

## Reusable request source and activation contract

The new source keeps `ExecutionRequest` as unchanged suite/implementation bytes.
`request_backend.run_request(request, purpose="pilot")` retains the entire outer
receipt, including authorization identities, probe, raw execution output, cleanup
and canonical outcome. `execute(request, purpose="pilot")` lazy-imports that
backend and returns only `ExecutionEvidence`; callers retaining research evidence
must retain the complete receipt. Neither path parses suite syntax on the host.

The finite data-only [implementation registry](../../config/sandbox/implementation-registry.json)
has `version: 1` and entries containing only `implementation_sha256` and
`public_functions`. It initially registers the two vetted engineering toy sources.
Duplicate/unknown identities, invalid interface names, nonordinary/outside-root
files and malformed schemas fail closed. One shared loader supplies the exact
interface to host, image runtime and report validator. Input receipts and final
reports now bind `registry_sha256` as well as source/interface identity. Registry
eligibility does not authorize a run, prove two-human scientific validation or
permit a caller-selected image/path.

The two research purposes use the same strict record contract:

| Record | Pilot location | Evaluation location |
| --- | --- | --- |
| Authorization | `records/pilot/execution-authorization.json` | `config/freeze/execution-authorization.json` |
| Frozen schedule | `records/pilot/execution-schedule.json` | `config/freeze/execution-schedule.json` |
| Pinned image manifest | `records/pilot/sandbox-image.json` | `config/freeze/sandbox-image.json` |
| Post-generation input index | `records/pilot/execution-inputs.json` | `records/runs/execution-inputs.json` |

Authorization requires `version: 1`, the exact `purpose`, `image_manifest_sha256`,
`registry_sha256`, `research_sha256`, `schedule_sha256` and nonempty `evidence`
references with ordinary in-repository `path` and `sha256`. These digests bind the
image manifest, registry, current `config/research.json`, frozen schedule and actual
reviewed human/run records. Evaluation additionally requires
`evaluation_enabled: true`. A purpose argument only selects the corresponding fixed
gate; it is never approval. No environment or caller-approved boolean bypass exists.

A schedule is `version: 1` plus `requests`, each with a unique generation
`request_id` and nonempty unique `implementation_sha256s` drawn from the registry.
One generated suite can therefore run against its reference, defect and registered
mutants without inventing extra generation IDs. The later input index is
`version: 1` plus `inputs`, each with unique scheduled `request_id`, `suite_sha256`
and a hashed `generation_receipt` reference. That receipt must contain matching
`request_id` and `suite_sha256`; it may retain additional generation provenance.
The actual byte pair must match both the index and scheduled implementation list.
Raw output hashes need not be known at the pre-generation freeze.

Reviewed repository records form the authorization trust boundary. Hashes bind
records; human names or approval booleans do not authenticate a person. T006/T013
must verify the actual human/run evidence before authorizing records. T006 and
T014–T016 own scheduling, attempt counts and immutable generation/index publication;
this adapter does not claim or consume queue requests. Repeated identical byte pairs
return all matching authorized request IDs so the coordinator can bind its own
scheduled attempt without relabeling a generation.

At the source-only checkpoint `e5ed881714f3f319ae4fc8db52706a0d80f6c830`,
no activation files were created and no image was rebuilt or launched. Missing, changed or unknown records and source/registry mismatches
fail before Docker; actual image identity is then checked against the pinned local
image before container creation. The registry-bound build and isolated API proof below subsequently verified
those modified image inputs with fixed engineering requests. Historical manifests/receipts retain their
original executable forms at named accepted Git revisions; archived input-digest
notation preserves their values and every raw output/canonical outcome.

A separate fixed `engineering` purpose selects only
`config/sandbox/engineering-proof/`, using the same record validation and verified
runtime. Before reading any registry or records it independently requires one of
the two literal, previously reviewed suite/implementation hash pairs. Changes to
fixture files, registry contents or caller-created records cannot widen those
engineering inputs. Its evidence must explicitly identify fixed engineering
authority and `research_approval: false`; pilot/evaluation evidence paths and gates
are unchanged.

The minimal `python3 -m src.test_anchoring.execution.request_backend --engineering-proof`
driver accepts no input/image/path arguments. After a separately reviewed image
build, it reads only `config/sandbox/reusable-image.json`, exclusively creates
an absent engineering directory, retains every exact gate JSON byte sequence and
hash in its result, then writes authorization last. It calls `run_request` once for
the known reference and once for the known defect, requiring respectively 3/3/0
and 3/2/1 collected/passed/failed counts, boundary/cleanup evidence and four distinct
probe/request container IDs. It stops at the first unexpected outcome. Cleanup
removes authorization first and only deletes unchanged files whose device/inode
identities match this invocation. Existing or externally changed records are
preserved and prevent proof success. Raw records and partial run receipts remain
in the returned evidence even on failure. This is an authored engineering proof,
not fabricated pilot approval or model generation.

Fresh reviewer `3c115f45-e4a8-4e66-848f-b5ab3efc1218` accepted the exact source
and build/proof command before the separately authorized run. The source checkpoint
is `7f5fc507c78b0692f0abc3685daa6e40074af102`. A first
[pre-build metadata attempt](../../config/sandbox/reusable-build-01.json) stopped
before invoking any build: full inspection of eight containers exceeded the unchanged
64 KiB observation cap. The reviewed correction requested only name, ID, image,
running/start time, mounts, ports and restart policy, yielding 3,379 bytes. No
credentials or environment content was retained, and the observer cap was preserved.

The [corrected build receipt](../../config/sandbox/reusable-build-02.json) records
the first actual image build in this continuation. The exact approved base resolved;
requirements, hash-locked pip installation and probe layers were cached. No package
download appears in its raw output. Build-stage networking used the previously
approved default mode; every runtime container still used no network. The minimal
13-source image contains only the registry, runtime transitive sources, probe and
dependencies. Image
`sha256:a8dfbaadaba05a61604ff065cacff21516e65faf32078529c2c9eebb2577ae49`
is arm64 and 165,666,289 bytes. The [current executable manifest](../../config/sandbox/reusable-image.json)
pins its source, host, profile and registry-bearing source identities.

The single [reusable API proof](../../config/sandbox/reusable-api-attempt-01.json)
exited 0: the reference collected 3 cases and passed all 3; the defect collected 3,
passed 2 and failed the zero case. Both calls retain full authorization, actual
input receipt, raw pytest report, exact ordered case/phase accounting and trusted
outer completion. Four distinct probe/request container IDs were confirmed removed,
and a subsequent course-label inventory was empty. All temporary engineering gate
records, including authorization, were removed. Their exact raw JSON remains in
the proof receipt, along with its hashes and the original CLI digest. Explicitly documented
reversible metadata notation qualifies archival digests and appends external
observation facts; raw gate/output strings and canonical outcomes remain unchanged. All eight T+ID container
identities, start times and selected configurations matched before and after the
build and proof. No shared settings or services changed.

This establishes the fixed engineering integration through real `run_request`
and the same record gate. The lazy `execute` extraction is separately host-tested.
It does not supply research approval, extend the finite implementation registry or
activate pilot/evaluation records. No research-generated source was executed.

The earlier OOM is a supported unresolved-infrastructure disposition. Its receipt
precedes trusted AST admission and pytest setup; daemon OOM proves resource
exhaustion but does not establish the completed suite phase. An inert reusable-path
regression verifies that receipt-only OOM never becomes timeout or model zero.
T013 must freeze identical-artifact retry/missingness rules; scoring continues to
block estimates containing unresolved cells. No additional OOM run is required.

## Work remaining before any untrusted execution

The platform, pinned image, registered lock and fixed trusted probe now exist.
Review current advisories and actual runtime versions before extending the boundary.
Do not weaken shared daemon settings. The coordinated O007 upgrade above
is complete; any further shared
runtime change or separate VM provisioning needs its own scoped owner decision.

The fixed probe and corpus exercise the specific settings and cases above.
Arbitrary-suite collection and authenticated scoring remain unverified.
A suite can forge an in-process pytest report or exit zero without completion;
container isolation alone does not authenticate counts. Missing report integrity
must stay unresolved infrastructure, not become an automatic model zero.
Disable plugin autoload, ignore external pytest configuration and use a fresh
environment for the reference and each defect/mutant. Bound outer log capture and
disable persistent daemon log growth. Kill and verify removal of every descendant
before marking cleanup complete; startup/daemon failures stay infrastructure errors.

The registry-pinned image and fixed reusable API proof above close that bounded
engineering integration gap. The lead records full T002 acceptance through
exact-head review, CI and merge; the remote task ledger records completion. Actual dataset registration,
implementation eligibility, required two-human validation, protocol/prompt freezes
and fixed pilot/evaluation authorization remain separate research gates. Unknown
implementations and missing/mismatched run records continue to fail closed.
The recorded malformed, skipped/forgery and over-limit corpus inputs have actual
whole-suite rejection evidence; this does not imply every adversarial form was
exhaustively exercised. No host fallback is permitted, including collection.

## Evidence and attribution

`make check` discovers [execution tests](../../tests/execution/test_contract.py)
and [preflight tests](../../tests/execution/test_preflight.py). They verify exact
byte retention, fail-closed behavior, record invariants, synthetic abnormal-exit,
timeout/cleanup and state-leakage observations, and metadata refusals. The host tests never execute attack source
strings. They are distinct from the live fixed-corpus receipt above and are neither
a development pilot nor research results. Pytest is installed only in the project
image; no third-party runtime source is vendored here. Codex authored this engineering draft;
the linked Docker/runc advisories supply the version findings.

Cross-module fixtures deserialize execution evidence through the actual scoring
record type. Verified timeouts and abnormal suite exits count as zero; missing
cleanup, observer health or outer disposition remain unresolved. This guards the
denominator boundary without executing any generated source.

### Fixed curation integer checks

T033 adds `restricted-curation-int-v1` admission and
`restricted_pytest_curation_int_v1` reports for 24 exact suite/reference byte pairs
from the reviewed T032 preparation commit
`ae125f442c780bf46dbb0e5f789cab655dfdbfa5` ([PR #103 scoped review](https://github.com/florinbrunner/python-test-anchoring/pull/103#issuecomment-6714409632)).
These are Mbpp/555 and Mbpp/100 suites 00–11. The finite authorization in
`curation_types.py` is part of the image source snapshot. The corresponding inert
`.py.txt` test archive preserves the reviewed bytes for independent hash checks;
it is never imported, collected or executed by host tests. Four additional inert
`pr102-*.py.txt` files retain the prior admission/runtime/report/image source from
main `6c12e49fcd7c13ef5314cfd0a339ae530a950f87` so the secret scanner can
recompute historical build-record hashes after this change. These archive paths
are finite scanner inputs and grant no curation admission.

Only this exact pair route adds a standalone `assert type(actual) is int`, where
`actual` is an already bound local. `type` and `int` cannot be rebound, aliased or
used for general reflection. Alternate expressions and assertion messages are
refused. Ordinary `admit_suite` remains unchanged and rejects these type checks.
Receipt grammar and report kind must agree with the exact request pair; registry
membership, file names, task labels and caller flags grant no extension. The
existing Mbpp/4 diagnostic contract remains separate.

These checks are curation preparation, not model-generation results or execution
approval. Changed suite or implementation bytes require review before changing
this finite authorization. T032 retains registry, build and isolated validation
ownership and must refresh its build/plan identities after normal integration.

## Restored reusable image — November 15, 2026 Eastern

T050's separately reviewed one-attempt restoration used the same immutable Python
base, audited lock, 15 image-source inputs, 19 host-source inputs, registry and
seccomp profile. The [compact restoration summary](../../records/pilot/amended-7076654-review/runtime-restoration.json)
binds the exact private raw receipt, plan, script and source identities. The arm64
image is 165,695,119 bytes and has identity
`sha256:6085546b4300758cdb6f4ce5ddd05095e0ecb5e5e249a35f4ed746497301ee0e`.
The successful build took 2.525 seconds; the whole recorded restoration took
5.139 seconds. The approved default build-stage network mode resolved base
metadata, and the unchanged locked pip-install layer was cached. No broader
no-network or download-absence claim is made.

All eight unrelated containers' selected identities/configurations match before
and after. Their complete private snapshots, including mount and host paths,
remain outside Git; the summary publishes only counts and snapshot identities.
No unrelated container, image, volume, cache or daemon setting was changed.

The current [reusable-image manifest](../../config/sandbox/reusable-image.json)
binds this restored image and labels prior runtime/reference-validation pointers
as historical. The restoration record alone supplies no fresh boundary or assessment
proof. The later image/source, trusted-probe, collection and exact clean-source
execution reviews were separate prerequisites for the actual result below. Runtime
network, credential, host-mount and resource restrictions remain unchanged; a task
claim or image build does not activate research execution.

The restoration record's `source_snapshot_identity` hashes this exact object:

```python
payload = {
    "image_inputs": manifest["inputs_sha256"],
    "host_inputs": manifest["host_inputs_sha256"],
}
raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
identity = "sha256:" + hashlib.sha256(raw).hexdigest()
```

Default `ensure_ascii=True` applies. There is no trailing newline. The unchanged
15 image and 19 host entries encode to 3,833 bytes and produce the recorded
`sha256:5cd32403a6df426541980babffec0f14aa96f86d454caca6058fa03d71dfbf2e`.
The original pre-assessment restoration JSON remains unchanged.

## Actual amended development assessment

The [actual evidence summary](../../records/pilot/amended-7076654-review/actual-assessment.json)
records the one reviewed attempt on source `0c5f01575aa4faa5e0ef75bae62f982723265a08`.
All twelve reference/defect requests completed under the verified restricted
runtime. Each rejected its suite as `grammar_rejected` before pytest collection;
all six cells remain scored forbidden zeros. The trusted report retains no finer
syntax explanation. Twenty-four exact-owned probe/request container removals are
verified, and the separately reviewed initial fixed probe was cleaned too.

Build-stage and initial-probe unrelated snapshots matched. A later strict snapshot
does not match: two unchanged-identity services restarted after assessment ended
at 02:05:37 UTC on November 16. Retained chronology places the earliest selected
restart event more than 225 seconds later; cause and continuous foreign-container
state between snapshots are not established. No whole-interval preservation or
causal claim is made. The later observation does not contradict exact-owned
assessment completion and cleanup.

Live execution authorization and decision files were removed after preserving
their exact bytes in inactive custody. The outside-Git retained closure independently
replays the original scoring and reproduction outputs byte for byte. No repair,
regeneration, additional execution or grammar change is authorized; this development
result supplies no valid-suite sensitivity, anchoring or human scientific verdict.
